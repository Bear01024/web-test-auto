"""LangChain 驱动的测试用例生成：调用大模型（DeepSeek 等）根据 OpenAPI 操作生成用例。"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from .cases import generate_operation_cases
from .models import Expected, Operation, RequestSpec, TestCase

try:
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_openai import ChatOpenAI

    LANGCHAIN_AVAILABLE = True
    # 直连模式会注入自定义 http_client，屏蔽 langchain 因检测到系统代理而打印的无害 WARNING
    logging.getLogger("langchain_openai.chat_models._client_utils").setLevel(logging.ERROR)
except Exception:  # pragma: no cover - 依赖缺失时给出可读错误
    LANGCHAIN_AVAILABLE = False

DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-v4-flash"
AI_PROMPT_VERSION = "hybrid-v1"

MODEL_ALIASES = {
    "DeepSeek-V4-Flash": "deepseek-v4-flash",
    "DeepSeek-V4-Pro": "deepseek-v4-pro",
    "DeepSeek-V4-Flash-Vision-Exp": "deepseek-v4-flash-vision-exp",
}

SCENARIO_NORMAL = "正常"
CATEGORIES = {"正常", "参数校验异常", "业务资源异常"}


class LLMGenerationError(RuntimeError):
    """大模型用例生成失败。"""


def _sanitize(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")


def operation_to_json(op: Operation) -> dict[str, Any]:
    """把解析后的操作序列化为适合送入大模型的 JSON 片段（schema 已解引用）。"""
    payload: dict[str, Any] = {
        "method": op.method,
        "path": op.path,
        "operationId": op.operation_id,
        "tags": [op.tag],
        "summary": op.summary,
        "description": op.description,
        "parameters": [
            {
                "name": p.name,
                "in": p.location,
                "required": p.required,
                "description": p.description,
                "schema": p.schema,
            }
            for p in op.parameters
        ],
        "responses": {code: {"description": resp.get("description", "")} for code, resp in op.responses.items()},
    }
    if op.request_body_schema is not None or op.request_body_example is not None:
        body: dict[str, Any] = {"required": op.request_body_required, "content": {"application/json": {}}}
        media = body["content"]["application/json"]
        if op.request_body_schema is not None:
            media["schema"] = op.request_body_schema
        if op.request_body_example is not None:
            media["example"] = op.request_body_example
        payload["requestBody"] = body
    return payload


_OP_HEADING = re.compile(r"^##\s+(GET|POST|PUT|PATCH|DELETE)\s+(\S+)\s*$", re.M)


def slice_supplement(text: str, method: str, path: str) -> str:
    """从接口补充说明中取出「全局段 + 当前 method/path 章节」，避免整篇塞进提示词。"""
    if not text or not str(text).strip():
        return ""
    raw = str(text).strip()
    matches = list(_OP_HEADING.finditer(raw))
    if not matches:
        return raw
    parts: list[str] = []
    global_part = raw[: matches[0].start()].strip()
    if global_part:
        parts.append(global_part)
    method_u = method.upper()
    for index, match in enumerate(matches):
        if match.group(1).upper() == method_u and match.group(2) == path:
            end = matches[index + 1].start() if index + 1 < len(matches) else len(raw)
            parts.append(raw[match.start() : end].strip())
            break
    return "\n\n".join(parts).strip()


def doc_rules_text(doc: dict[str, Any] | None, extra: str = "", max_chars: int = 8000) -> str:
    """拼接 OpenAPI info/description 与接口补充说明，作为大模型上下文。"""
    parts: list[str] = []
    info = (doc or {}).get("info") or {}
    if info.get("title"):
        parts.append(f"文档：{info.get('title')}（{info.get('version', '')}）")
    desc = info.get("description") or (doc or {}).get("description") or ""
    if desc:
        parts.append(str(desc).strip())
    if extra and str(extra).strip():
        parts.append("接口补充说明：")
        parts.append(str(extra).strip())
    text = "\n\n".join(parts).strip()
    return text[:max_chars]


def _build_direct_http_client() -> Any:
    """构建不走系统代理的 HTTP 客户端（直连 DeepSeek）。"""
    try:
        import httpx2 as httpx_module
    except Exception:  # pragma: no cover - 兼容旧版 openai SDK
        try:
            import httpx as httpx_module
        except Exception as exc:  # pragma: no cover
            raise LLMGenerationError("未安装 httpx2/httpx，无法直连 DeepSeek") from exc
    return httpx_module.Client(trust_env=False, proxy=None)


def build_chat_model(
    api_key: str,
    model: str = DEFAULT_MODEL,
    base_url: str = DEFAULT_BASE_URL,
    temperature: float = 0.2,
    direct: bool = True,
) -> Any:
    """构建 LangChain ChatOpenAI 客户端（DeepSeek 兼容 OpenAI 协议）。direct=True 时直连，不走系统代理。"""
    if not LANGCHAIN_AVAILABLE:
        raise LLMGenerationError(
            "未安装 LangChain 依赖，请先执行：pip install -r requirements.txt"
            "（需要 langchain-core 与 langchain-openai）"
        )
    if not api_key:
        raise LLMGenerationError("未配置 DeepSeek API Key")
    model = MODEL_ALIASES.get(model.strip(), model.strip())
    kwargs: dict[str, Any] = dict(
        model=model,
        api_key=api_key,
        base_url=base_url,
        temperature=temperature,
        max_tokens=3000,
        timeout=90,
    )
    if direct:
        kwargs["http_client"] = _build_direct_http_client()
    return ChatOpenAI(**kwargs)


SYSTEM_PROMPT = """你是一名资深接口测试工程师。根据给定的 OpenAPI 接口定义和已有本地用例，为该接口补充高价值测试用例。

要求：
1. 只补充已有本地用例未覆盖的 2~4 条复杂场景，不要重复已有场景。候选异常场景：
   {abnormal_scenarios}
2. 只能使用接口定义中声明的参数与字段，不得编造 schema 之外的字段。
3. 期望状态码规则：
   - 正常用例：取响应定义中第一个 2xx 状态码；没有则用 "2xx"。
   - 参数校验异常（缺失/为空/格式/类型/边界/枚举非法）：400。
   - 资源不存在：404。
   - 业务冲突（如空车下单 409）：以「接口补充说明」为准，不要改写成 400。
   - 鉴权异常：401。
4. request 中 method 必须与接口一致；path 用替换后的具体路径（把 {param} 换成合法值）；
   query 参数放入 query 对象；请求体按 schema 生成合法 JSON 放入 body（无请求体则 body 为 null）。
5. caseType 只能是 "正常" 或 "异常"；category 只能是 "正常"、"参数校验异常"、"业务资源异常"；
   scenario 用简短中文，如 "正常"、"参数缺失"、"参数为空"、"格式错误"、"类型错误"、"边界值"、"枚举非法"、"资源不存在"、"鉴权缺失"。
6. expected.description 用一句话说明期望；expected.checkPoints 是 2~4 条可执行验证点。
7. 每条用例补充：priority 用 P1/P2/P3（正常 P1、业务资源异常 P2、参数校验异常 P3）；
   precondition 写前置条件（没有则 "无"）；steps 是 3~5 条操作步骤，如 "1 发送请求"、"2 查看响应状态码"、"3 校验响应体与业务断言"。
8. 只输出 2~4 个元素的 JSON 数组，不要输出 markdown 代码块、不要输出任何解释文字。"""


def _build_user_prompt(
    op_json: dict[str, Any],
    rules: str,
    include_auth: bool = True,
    existing_cases: list[TestCase] | None = None,
) -> str:
    lines = [
        "接口定义（JSON）：",
        json.dumps(op_json, ensure_ascii=False, separators=(",", ":")),
    ]
    if rules:
        lines.extend(["", "文档业务规则：", rules])
    if existing_cases:
        summaries = [
            {
                "scenario": case.scenario,
                "category": case.category,
                "status": case.expected.status,
                "title": case.title,
            }
            for case in existing_cases
        ]
        lines.extend(
            [
                "",
                "已有本地用例（禁止生成等价重复项）：",
                json.dumps(summaries, ensure_ascii=False, separators=(",", ":")),
            ]
        )
    lines.extend(
        [
            "",
            "请输出该接口的测试用例 JSON 数组，每个元素结构如下：",
            "{",
            '  "title": "用例标题",',
            '  "caseType": "正常",',
            '  "category": "正常",',
            '  "scenario": "正常",',
            '  "description": "用例说明",',
            '  "priority": "P1",',
            '  "precondition": "无",',
            '  "steps": ["1 发送请求", "2 查看响应状态码", "3 校验响应体与业务断言"],',
            '  "request": {"method": "GET", "path": "/products/1", "query": {}, "headers": {}, "body": null},',
            '  "expected": {"status": "200", "description": "期望说明", "checkPoints": ["响应 200", "验证点"]}',
            "}",
        ]
    )
    if not include_auth:
        lines.append("注意：本批次不生成鉴权类用例。")
    return "\n".join(lines)


def extract_json_array(text: str) -> list[Any]:
    """从模型输出中稳健地提取 JSON 数组。"""
    cleaned = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.S)
    if fenced:
        cleaned = fenced.group(1).strip()
    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start == -1 or end == -1 or end <= start:
        raise LLMGenerationError("模型输出中未找到 JSON 数组")
    payload = json.loads(cleaned[start : end + 1])
    if isinstance(payload, dict) and "cases" in payload:
        payload = payload["cases"]
    if not isinstance(payload, list):
        raise LLMGenerationError("模型输出不是 JSON 数组")
    return payload


def _first_success_status(op: Operation) -> str:
    codes = [c for c in op.responses if c.startswith("2")]
    if not codes:
        return "2xx"
    if "200" in codes:
        return "200"
    return min(codes, key=lambda c: int(c))


def _derive_category(expected_status: str) -> str:
    if expected_status.startswith("2"):
        return "正常"
    if expected_status.startswith("400"):
        return "参数校验异常"
    return "业务资源异常"


def _normalize_case(item: Any, op: Operation, index: int) -> TestCase | None:
    """把模型返回的单个用例对象规范化成 TestCase；非法条目返回 None。"""
    if not isinstance(item, dict):
        return None
    request_raw = item.get("request")
    if not isinstance(request_raw, dict):
        request_raw = {}
    expected_raw = item.get("expected")
    if not isinstance(expected_raw, dict):
        expected_raw = {}

    case_type = "正常" if str(item.get("caseType", "异常")) == "正常" else "异常"
    expected_status = str(expected_raw.get("status") or "")
    if not expected_status:
        expected_status = _first_success_status(op) if case_type == "正常" else "400"
    category = str(item.get("category") or _derive_category(expected_status))
    if category not in CATEGORIES:
        category = _derive_category(expected_status)
    scenario = str(item.get("scenario") or ("正常" if case_type == "正常" else "异常"))
    priority = str(item.get("priority") or "")
    if priority not in ("P1", "P2", "P3"):
        priority = "P1" if case_type == "正常" else ("P2" if category == "业务资源异常" else "P3")
    precondition = str(item.get("precondition") or "无").strip() or "无"
    steps_raw = item.get("steps")
    if isinstance(steps_raw, str):
        steps = [s.strip() for s in re.split(r"[\n;；]", steps_raw) if s.strip()]
    elif isinstance(steps_raw, list):
        steps = [str(s).strip() for s in steps_raw if str(s).strip()]
    else:
        steps = []

    method = str(request_raw.get("method") or op.method).upper()
    request_path = str(request_raw.get("path") or op.path)
    body = request_raw.get("body")
    headers = request_raw.get("headers")
    headers = {str(k): str(v) for k, v in headers.items()} if isinstance(headers, dict) else {}
    if body is not None and "Content-Type" not in headers:
        headers["Content-Type"] = "application/json"

    query = request_raw.get("query")
    request = RequestSpec(
        method=method,
        path=request_path,
        query=query if isinstance(query, dict) else {},
        headers=headers,
        body=body,
    )
    if not steps:
        steps = [f"1 发送请求 {request.method} {request.path}", "2 查看响应状态码", "3 校验响应体与业务断言"]
    check_points = expected_raw.get("checkPoints") or expected_raw.get("check_points") or []
    check_points = [str(p) for p in check_points if p][:8]
    if not check_points:
        check_points = [f"响应 {expected_status}"]
    expected = Expected(
        status=expected_status,
        description=str(expected_raw.get("description") or item.get("description") or ""),
        check_points=check_points,
    )
    title = str(item.get("title") or f"{'正常' if case_type == '正常' else '异常'}：{op.summary or op.operation_id}")
    return TestCase(
        id=f"{op.method}_{_sanitize(op.path)}_{_sanitize(scenario)}_{index:02d}",
        operation_id=op.operation_id,
        method=op.method,
        path=op.path,
        tag=op.tag,
        title=title,
        case_type=case_type,
        category=category,
        scenario=scenario,
        description=str(item.get("description") or ""),
        priority=priority,
        precondition=precondition,
        steps=steps,
        request=request,
        expected=expected,
    )


def normalize_cases(payload: list[Any], op: Operation, ensure_normal: bool = True) -> list[TestCase]:
    """规范化并去重模型生成的用例；独立生成模式可确保至少包含 1 条正常用例。"""
    cases: list[TestCase] = []
    seen: set[tuple[Any, ...]] = set()
    for index, item in enumerate(payload, start=1):
        case = _normalize_case(item, op, index)
        if case is None:
            continue
        key = (
            case.case_type,
            case.scenario,
            case.request.path,
            json.dumps(case.request.query, sort_keys=True),
            json.dumps(case.request.body, sort_keys=True, default=str),
            case.expected.status,
        )
        if key in seen:
            continue
        seen.add(key)
        cases.append(case)

    if ensure_normal and (not cases or not any(c.case_type == "正常" for c in cases)):
        fallback = generate_operation_cases(op, include_auth=False)
        normal = next((c for c in fallback if c.case_type == "正常"), None)
        if normal is not None:
            normal.id = f"{op.method}_{_sanitize(op.path)}_正常_00"
            cases.insert(0, normal)
    return cases


class LLMGenerator:
    """基于 LangChain 的用例生成器；client 可注入以便测试。"""

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        temperature: float = 0.2,
        client: Any = None,
        direct: bool = True,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url
        self.temperature = temperature
        self.client = client if client is not None else build_chat_model(api_key, model, base_url, temperature, direct=direct)

    def _invoke(self, messages: list[Any]) -> str:
        if hasattr(self.client, "invoke"):
            response = self.client.invoke(messages)
            content = getattr(response, "content", None)
            if content is None and isinstance(response, dict):
                content = response.get("content")
            return str(content)
        return str(self.client(messages))  # 兼容简单 callable 测试替身

    def generate(
        self,
        op: Operation,
        doc: dict[str, Any] | None = None,
        include_auth: bool = True,
        extra_rules: str = "",
        existing_cases: list[TestCase] | None = None,
    ) -> list[TestCase]:
        """为单个操作生成或增强用例：调用大模型并规范化；解析失败时重试一次。"""
        op_json = operation_to_json(op)
        supplement = slice_supplement(extra_rules, op.method, op.path) if extra_rules else ""
        rules = doc_rules_text(doc, extra=supplement) if (doc or supplement) else ""
        abnormal_scenarios = (
            "参数缺失、参数为空、格式错误、类型错误、边界值、枚举非法、资源不存在、鉴权缺失、鉴权无效"
            if include_auth
            else "参数缺失、参数为空、格式错误、类型错误、边界值、枚举非法、资源不存在"
        )
        system_prompt = SYSTEM_PROMPT.replace("{abnormal_scenarios}", abnormal_scenarios)
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(
                content=_build_user_prompt(
                    op_json,
                    rules,
                    include_auth=include_auth,
                    existing_cases=existing_cases,
                )
            ),
        ]
        raw = self._invoke(messages)
        try:
            payload = extract_json_array(raw)
        except LLMGenerationError:
            retry = [
                SystemMessage(content=system_prompt + "\n只输出 JSON 数组，不要任何额外文字。"),
                HumanMessage(
                    content=_build_user_prompt(
                        op_json,
                        rules,
                        include_auth=include_auth,
                        existing_cases=existing_cases,
                    )
                    + "\n只输出 JSON 数组，不要代码块。"
                ),
            ]
            raw = self._invoke(retry)
            payload = extract_json_array(raw)
        cases = normalize_cases(payload, op, ensure_normal=not bool(existing_cases))[:4]
        if not cases:
            raise LLMGenerationError("模型未生成任何可用用例")
        return cases


def generate_for_operation(
    op: Operation,
    api_key: str,
    model: str = DEFAULT_MODEL,
    base_url: str = DEFAULT_BASE_URL,
    doc: dict[str, Any] | None = None,
    client: Any = None,
    include_auth: bool = True,
    direct: bool = True,
    extra_rules: str = "",
) -> list[TestCase]:
    """便捷入口：单接口 LLM 生成。"""
    generator = LLMGenerator(api_key=api_key, model=model, base_url=base_url, client=client, direct=direct)
    return generator.generate(op, doc=doc, include_auth=include_auth, extra_rules=extra_rules)
