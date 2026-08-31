"""生成器与页面冒烟测试（标准库 unittest）。"""
from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from generator.cache import AICaseCache, build_ai_cache_key, case_from_dict, merge_cases
from generator.cases import generate_cases
from generator.llm import LLMGenerator, doc_rules_text, extract_json_array, normalize_cases, slice_supplement
from generator.models import TestCase
from generator.parser import OpenApiParser, load_document

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DOC = ROOT.parent / "ecommerce-simulation" / "docs" / "openapi.yaml"
DEFAULT_NOTES = ROOT.parent / "ecommerce-simulation" / "docs" / "接口补充说明.md"


class TestParsing(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.doc = load_document(DEFAULT_DOC)
        cls.ops = OpenApiParser(cls.doc).operations()

    def test_operation_count(self) -> None:
        self.assertEqual(len(self.ops), 13)

    def test_refs_resolved(self) -> None:
        for op in self.ops:
            for param in op.parameters:
                self.assertNotIn("$ref", str(param.schema))
            if op.request_body_schema:
                self.assertNotIn("$ref", str(op.request_body_schema))

    def test_allof_merged(self) -> None:
        parser = OpenApiParser(self.doc)
        invoice = parser.deref(self.doc["components"]["schemas"]["Invoice"])
        props = invoice.get("properties", {})
        self.assertIn("id", props)
        self.assertIn("shopName", props)
        for name in ["id", "customer", "items", "shopName", "invoiceNumber", "issuedAt"]:
            self.assertIn(name, invoice.get("required", []))

    def test_parameters_resolved_from_ref(self) -> None:
        products = [op for op in self.ops if op.path == "/products" and op.method == "GET"][0]
        self.assertEqual(products.parameters[0].name, "category")
        self.assertEqual(products.parameters[0].location, "query")
        self.assertIn("men", products.parameters[0].schema.get("enum", []))


class TestGeneration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.doc = load_document(DEFAULT_DOC)
        cls.cases = generate_cases(cls.doc, include_auth=True)
        cls.cases_no_auth = generate_cases(cls.doc, include_auth=False)

    def test_normal_per_operation(self) -> None:
        keys = {(c.method, c.path) for c in self.cases if c.case_type == "正常"}
        self.assertEqual(len(keys), 13)

    def test_auth_toggle(self) -> None:
        auth_on = [c for c in self.cases if c.scenario.startswith("鉴权")]
        self.assertEqual(len(auth_on), 39)  # 13 个操作 × 3 类 token 用例
        auth_off = [c for c in self.cases_no_auth if c.scenario.startswith("鉴权")]
        self.assertEqual(len(auth_off), 0)

    def test_scenario_coverage(self) -> None:
        scenarios = {c.scenario for c in self.cases}
        for expected in [
            "正常", "参数缺失", "参数为空", "格式错误", "类型错误",
            "边界值", "枚举非法", "资源不存在", "鉴权缺失", "鉴权无效", "鉴权过期",
        ]:
            self.assertIn(expected, scenarios)

    def test_category_consistency(self) -> None:
        for case in self.cases:
            if case.case_type == "正常":
                self.assertEqual(case.category, "正常")
                self.assertTrue(case.expected.status.startswith("2"))
            elif case.expected.status.startswith("400"):
                self.assertEqual(case.category, "参数校验异常")
            else:
                self.assertEqual(case.category, "业务资源异常")

    def test_all_local_cases_generate_under_one_second(self) -> None:
        started = time.perf_counter()
        cases = generate_cases(self.doc, include_auth=True)
        elapsed = time.perf_counter() - started
        self.assertTrue(cases)
        self.assertLess(elapsed, 1.0, f"本地生成耗时 {elapsed:.3f}s")


    def test_json_serializable(self) -> None:
        payload = [c.to_dict() for c in self.cases]
        text = json.dumps(payload, ensure_ascii=False)
        self.assertTrue(text)
        self.assertEqual(len(json.loads(text)), len(payload))

    def test_unique_ids(self) -> None:
        ids = [c.id for c in self.cases]
        self.assertEqual(len(ids), len(set(ids)))

    def test_missing_required_nested_fields(self) -> None:
        missing = [
            c for c in self.cases
            if c.method == "POST" and c.path == "/orders" and c.scenario == "参数缺失"
        ]
        titles = " ".join(c.title for c in missing)
        self.assertIn("customer.name", titles)
        self.assertIn("customer.address", titles)
        self.assertTrue(all(c.expected.status == "400" for c in missing))

    def test_not_found_expected_404(self) -> None:
        not_found = [c for c in self.cases if c.scenario == "资源不存在"]
        self.assertGreaterEqual(len(not_found), 4)
        self.assertTrue(all(c.expected.status == "404" for c in not_found))


class TestAICacheAndMerge(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.doc = load_document(DEFAULT_DOC)
        cls.op = OpenApiParser(cls.doc).operations()[0]
        cls.base_cases = [case for case in generate_cases(cls.doc) if case.operation_id == cls.op.operation_id]

    def _ai_case(self) -> TestCase:
        raw = self.base_cases[0].to_dict()
        raw["id"] = "ai_complex_01"
        raw["title"] = "AI 补充复杂场景"
        raw["case_type"] = "异常"
        raw["category"] = "业务资源异常"
        raw["scenario"] = "复杂业务规则"
        raw["expected"] = {"status": "422", "description": "业务拒绝", "checkPoints": ["响应 422"]}
        return case_from_dict(raw)

    def test_cache_persists_across_instances(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "ai-cases"
            AICaseCache(root).put("abc", [self._ai_case()])
            loaded = AICaseCache(root).get("abc")
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded[0].scenario, "复杂业务规则")

    def test_cache_key_changes_with_inputs(self) -> None:
        common = {
            "operation": {"method": "GET", "path": "/products"},
            "rules": "规则 A",
            "model": "deepseek-v4-flash",
            "base_url": "https://api.deepseek.com",
            "include_auth": True,
            "prompt_version": "hybrid-v1",
        }
        first = build_ai_cache_key(**common)
        for field, value in (
            ("operation", {"method": "GET", "path": "/orders"}),
            ("rules", "规则 B"),
            ("model", "other"),
            ("base_url", "http://mock.local/v1"),
            ("include_auth", False),
            ("prompt_version", "hybrid-v2"),
        ):
            changed = dict(common)
            changed[field] = value
            self.assertNotEqual(first, build_ai_cache_key(**changed))

    def test_merge_keeps_local_and_deduplicates(self) -> None:
        duplicate = case_from_dict(self.base_cases[0].to_dict())
        merged, added = merge_cases(self.base_cases, [duplicate, self._ai_case()])
        self.assertEqual(len(merged), len(self.base_cases) + 1)
        self.assertEqual([case.scenario for case in added], ["复杂业务规则"])
        self.assertEqual(len({case.id for case in merged}), len(merged))

    def test_enhance_uses_cache_and_failure_is_not_cached(self) -> None:
        import app as streamlit_app

        cfg = {
            "api_key": "sk-test",
            "model": "mock-model",
            "base_url": "http://mock.local/v1",
            "direct": True,
            "include_auth": True,
            "extra_rules": "",
        }
        ai_case = self._ai_case()

        class SuccessfulGenerator:
            calls = 0

            def __init__(self, **_: object) -> None:
                pass

            def generate(self, *_: object, **__: object) -> list[TestCase]:
                SuccessfulGenerator.calls += 1
                return [ai_case]

        with tempfile.TemporaryDirectory() as temp_dir:
            cache = AICaseCache(Path(temp_dir))
            with patch.object(streamlit_app, "AI_CACHE", cache), patch.object(
                streamlit_app, "LLMGenerator", SuccessfulGenerator
            ):
                first = streamlit_app.enhance_for_op(self.op, cfg, self.doc)
                cache_started = time.perf_counter()
                second = streamlit_app.enhance_for_op(self.op, cfg, self.doc)
                cache_elapsed = time.perf_counter() - cache_started
            self.assertEqual(SuccessfulGenerator.calls, 1)
            self.assertEqual(first["source"], "hybrid")
            self.assertEqual(second["source"], "hybrid_cache")
            self.assertTrue(second["cache_hit"])
            self.assertLess(cache_elapsed, 0.2, f"缓存命中耗时 {cache_elapsed:.3f}s")

        class FailingGenerator:
            def __init__(self, **_: object) -> None:
                pass

            def generate(self, *_: object, **__: object) -> list[TestCase]:
                raise RuntimeError("boom")

        with tempfile.TemporaryDirectory() as temp_dir:
            cache = AICaseCache(Path(temp_dir))
            with patch.object(streamlit_app, "AI_CACHE", cache), patch.object(
                streamlit_app, "LLMGenerator", FailingGenerator
            ):
                entry = streamlit_app.enhance_for_op(self.op, cfg, self.doc)
            self.assertEqual(entry["source"], "rules")
            self.assertIn("boom", entry["error"])
            self.assertEqual(list(Path(temp_dir).glob("*.json")), [])


class TestSwagger2Detection(unittest.TestCase):
    def test_swagger2_marker(self) -> None:
        doc = load_document('{"swagger": "2.0", "paths": {}}')
        self.assertNotIn("openapi", doc)


class FakeLLMClient:
    """测试替身：按调用次数依次返回预设文本。"""

    def __init__(self, responses: list[str]) -> None:
        self.responses = list(responses)
        self.calls = 0
        self.last_messages: list[object] = []

    def invoke(self, messages: list[object]) -> object:
        self.calls += 1
        self.last_messages = messages
        idx = min(self.calls, len(self.responses)) - 1
        return type("Resp", (), {"content": self.responses[idx]})()


class TestLLMGeneration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.doc = load_document(DEFAULT_DOC)
        cls.op = [op for op in OpenApiParser(cls.doc).operations() if op.path == "/orders" and op.method == "POST"][0]

    def _valid_payload(self) -> str:
        return json.dumps(
            [
                {
                    "title": "正常下单",
                    "caseType": "正常",
                    "category": "正常",
                    "scenario": "正常",
                    "description": "合法请求下单成功",
                    "request": {
                        "method": "POST",
                        "path": "/orders",
                        "query": {},
                        "headers": {"Content-Type": "application/json"},
                        "body": {
                            "customer": {"name": "Ada", "email": "ada@example.com", "address": "Mumbai"},
                            "tip": 50,
                            "payment": "cod",
                        },
                    },
                    "expected": {"status": "201", "description": "下单成功", "checkPoints": ["响应 201", "返回订单号"]},
                },
                {
                    "title": "缺少姓名",
                    "caseType": "异常",
                    "category": "参数校验异常",
                    "scenario": "参数缺失",
                    "description": "缺少 customer.name",
                    "request": {"method": "POST", "path": "/orders", "query": {}, "headers": {}, "body": {"customer": {"address": "Mumbai"}}},
                    "expected": {"status": "400", "description": "校验失败", "checkPoints": ["响应 400", "code=VALIDATION_ERROR"]},
                },
            ],
            ensure_ascii=False,
        )

    def test_extract_json_array_from_fenced_block(self) -> None:
        payload = extract_json_array(f"```json\n{self._valid_payload()}\n```")
        self.assertEqual(len(payload), 2)

    def test_generate_normalizes_and_keeps_normal(self) -> None:
        client = FakeLLMClient([self._valid_payload()])
        generator = LLMGenerator(api_key="sk-test", client=client)
        cases = generator.generate(self.op, doc=self.doc)
        self.assertEqual(len(cases), 2)
        self.assertTrue(all(isinstance(c, TestCase) for c in cases))
        self.assertTrue(any(c.case_type == "正常" for c in cases))
        normal = next(c for c in cases if c.case_type == "正常")
        self.assertEqual(normal.expected.status, "201")
        self.assertEqual(normal.method, "POST")
        self.assertEqual(normal.path, "/orders")
        self.assertEqual(client.calls, 1)

    def test_retry_on_invalid_json(self) -> None:
        client = FakeLLMClient(["sorry no json", self._valid_payload()])
        generator = LLMGenerator(api_key="sk-test", client=client)
        cases = generator.generate(self.op, doc=self.doc)
        self.assertEqual(len(cases), 2)
        self.assertEqual(client.calls, 2)

    def test_normal_case_inserted_when_missing(self) -> None:
        payload = json.dumps(
            [
                {
                    "title": "异常用例",
                    "caseType": "异常",
                    "category": "参数校验异常",
                    "scenario": "参数缺失",
                    "request": {"method": "POST", "path": "/orders", "query": {}, "headers": {}, "body": {}},
                    "expected": {"status": "400", "description": "校验失败", "checkPoints": ["响应 400"]},
                }
            ],
            ensure_ascii=False,
        )
        cases = normalize_cases(json.loads(payload), self.op)
        self.assertTrue(any(c.case_type == "正常" for c in cases))
        self.assertEqual(cases[0].case_type, "正常")

    def test_unique_ids(self) -> None:
        client = FakeLLMClient([self._valid_payload()])
        generator = LLMGenerator(api_key="sk-test", client=client)
        cases = generator.generate(self.op, doc=self.doc)
        ids = [c.id for c in cases]
        self.assertEqual(len(ids), len(set(ids)))

    def test_generate_includes_sliced_supplement(self) -> None:
        extra = (
            "# 接口补充说明\n\n"
            "## 全局约定\n空车下单返回 409 CART_EMPTY。\n\n"
            "## POST /orders\n成功后必须清空购物车。\n\n"
            "## GET /cart\n空车金额全 0。\n"
        )
        client = FakeLLMClient([self._valid_payload()])
        generator = LLMGenerator(api_key="sk-test", client=client)
        generator.generate(self.op, doc=self.doc, extra_rules=extra)
        prompt = "\n".join(str(getattr(m, "content", m)) for m in client.last_messages)
        self.assertIn("409 CART_EMPTY", prompt)
        self.assertIn("清空购物车", prompt)
        self.assertNotIn("空车金额全 0", prompt)

    def test_enhancement_prompt_sends_existing_summary_and_only_adds_ai_cases(self) -> None:
        abnormal_payload = json.dumps(
            [
                {
                    "title": "购物车并发更新冲突",
                    "caseType": "异常",
                    "category": "业务资源异常",
                    "scenario": "并发冲突",
                    "request": {"method": "POST", "path": "/orders", "query": {}, "headers": {}, "body": {}},
                    "expected": {"status": "409", "description": "冲突", "checkPoints": ["响应 409"]},
                }
            ],
            ensure_ascii=False,
        )
        existing = generate_cases(self.doc, include_auth=False)
        existing = [case for case in existing if case.operation_id == self.op.operation_id]
        client = FakeLLMClient([abnormal_payload])
        generator = LLMGenerator(api_key="sk-test", client=client)
        cases = generator.generate(self.op, doc=self.doc, existing_cases=existing)
        prompt = "\n".join(str(getattr(message, "content", message)) for message in client.last_messages)
        self.assertEqual([case.scenario for case in cases], ["并发冲突"])
        self.assertIn("已有本地用例（禁止生成等价重复项）", prompt)
        self.assertIn(existing[0].scenario, prompt)
        self.assertLess(len(prompt), 25_000)


class TestSupplementSlice(unittest.TestCase):
    SAMPLE = (
        "# 接口补充说明\n\n"
        "## 全局约定\n运费门槛 2000。\n\n"
        "## GET /products\n未知分类返回 200 空列表。\n\n"
        "## POST /orders\n空车 409。\n"
    )

    def test_keeps_global_and_matching_section(self) -> None:
        text = slice_supplement(self.SAMPLE, "POST", "/orders")
        self.assertIn("运费门槛 2000", text)
        self.assertIn("空车 409", text)
        self.assertNotIn("未知分类", text)

    def test_appends_extra_in_doc_rules(self) -> None:
        rules = doc_rules_text({"info": {"title": "Demo", "version": "1.0", "description": "契约"}}, extra="空车 409")
        self.assertIn("Demo", rules)
        self.assertIn("契约", rules)
        self.assertIn("空车 409", rules)

    def test_builtin_notes_file_has_all_operations(self) -> None:
        self.assertTrue(DEFAULT_NOTES.exists(), DEFAULT_NOTES)
        text = DEFAULT_NOTES.read_text(encoding="utf-8")
        doc = load_document(DEFAULT_DOC)
        for op in OpenApiParser(doc).operations():
            sliced = slice_supplement(text, op.method, op.path)
            self.assertIn(f"{op.method} {op.path}", sliced, f"缺少章节 {op.method} {op.path}")


class MockOpenAIServer:
    """本地 OpenAI 兼容 mock：根据请求中的接口定义回填 method/path 并返回用例 JSON。"""

    def __init__(self) -> None:
        self.server = HTTPServer(("127.0.0.1", 0), self._handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.requests = 0

    def _handler(self, *args: object, **kwargs: object) -> BaseHTTPRequestHandler:
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                server.requests += 1
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length))
                content = ""
                for message in body.get("messages", []):
                    if message.get("role") == "user":
                        content = message.get("content", "")
                op_json = self._extract_operation(content)
                method = op_json.get("method", "GET")
                path = op_json.get("path", "/")
                concrete = (
                    path.replace("{orderId}", "ORD1724300000000")
                    .replace("{productId}", "1")
                    .replace("{id}", "1")
                )
                cases = [
                    {
                        "title": f"正常：{op_json.get('summary') or op_json.get('operationId')}",
                        "caseType": "正常",
                        "category": "正常",
                        "scenario": "正常",
                        "description": "合法请求",
                        "request": {"method": method, "path": concrete, "query": {}, "headers": {}, "body": None},
                        "expected": {"status": "200", "description": "成功", "checkPoints": ["响应 200", "业务数据正确"]},
                    },
                    {
                        "title": "缺少必填参数",
                        "caseType": "异常",
                        "category": "参数校验异常",
                        "scenario": "参数缺失",
                        "description": "缺少必填参数",
                        "request": {"method": method, "path": path, "query": {}, "headers": {}, "body": {}},
                        "expected": {"status": "400", "description": "校验失败", "checkPoints": ["响应 400", "code=VALIDATION_ERROR"]},
                    },
                ]
                payload = {
                    "id": "chatcmpl-mock",
                    "object": "chat.completion",
                    "created": 0,
                    "model": "mock",
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": json.dumps(cases, ensure_ascii=False)},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
                }
                data = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            @staticmethod
            def _extract_operation(content: str) -> dict[str, object]:
                marker = "接口定义（JSON）：\n"
                idx = content.find(marker)
                if idx == -1:
                    return {"method": "GET", "path": "/"}
                rest = content[idx + len(marker):]
                start = rest.find("{")
                depth = 0
                in_str = False
                escaped = False
                for i in range(start, len(rest)):
                    ch = rest[i]
                    if in_str:
                        if escaped:
                            escaped = False
                        elif ch == "\\":
                            escaped = True
                        elif ch == '"':
                            in_str = False
                    elif ch == '"':
                        in_str = True
                    elif ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if depth == 0:
                            return json.loads(rest[start : i + 1])
                return {"method": "GET", "path": "/"}

            def log_message(self, *args: object) -> None:  # noqa: A002
                return

        return Handler(*args, **kwargs)

    def __enter__(self) -> "MockOpenAIServer":
        self.thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.server.shutdown()
        self.server.server_close()


class TestTemplateFields(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.doc = load_document(DEFAULT_DOC)
        cls.cases = generate_cases(cls.doc, include_auth=False)

    def test_rules_cases_have_template_fields(self) -> None:
        for case in self.cases:
            self.assertIn(case.priority, ("P1", "P2", "P3"))
            self.assertTrue(case.steps)
            self.assertTrue(case.precondition)
        normal = next(c for c in self.cases if c.case_type == "正常")
        self.assertEqual(normal.priority, "P1")

    def test_llm_normalization_fills_template_fields(self) -> None:
        from generator.llm import LLMGenerator

        payload = json.dumps(
            [
                {
                    "title": "正常",
                    "caseType": "正常",
                    "category": "正常",
                    "scenario": "正常",
                    "request": {"method": "GET", "path": "/products", "query": {}, "headers": {}, "body": None},
                    "expected": {"status": "200", "description": "ok", "checkPoints": ["响应 200"]},
                }
            ],
            ensure_ascii=False,
        )
        op = OpenApiParser(self.doc).operations()[0]
        client = FakeLLMClient([payload])
        generator = LLMGenerator(api_key="sk-test", client=client)
        cases = generator.generate(op, doc=self.doc)
        self.assertEqual(cases[0].priority, "P1")
        self.assertEqual(cases[0].precondition, "无")
        self.assertTrue(cases[0].steps)

    def test_parameter_rows_flatten_request(self) -> None:
        from app import case_parameter_rows

        op = next(o for o in OpenApiParser(self.doc).operations() if o.path == "/orders" and o.method == "POST")
        case = next(c for c in self.cases if c.method == "POST" and c.path == "/orders" and c.case_type == "正常")
        rows = case_parameter_rows(op, case)
        names = [r["参数名"] for r in rows]
        self.assertIn("customer.name", names)
        self.assertIn("customer.address", names)
        self.assertIn("header:Content-Type", names)

    def test_csv_contains_template_columns(self) -> None:
        from app import cases_to_dataframe

        frame = cases_to_dataframe(self.cases[:3])
        for col in ("priority", "precondition", "steps"):
            self.assertIn(col, frame.columns)


class TestModelNameNormalization(unittest.TestCase):
    def test_default_model_is_lowercase(self) -> None:
        from generator.llm import DEFAULT_MODEL

        self.assertEqual(DEFAULT_MODEL, "deepseek-v4-flash")

    def test_build_chat_model_normalizes_known_alias(self) -> None:
        from generator.llm import build_chat_model

        model = build_chat_model(api_key="sk-test", model="DeepSeek-V4-Flash")
        self.assertEqual(model.model_name, "deepseek-v4-flash")

    def test_build_chat_model_keeps_lowercase(self) -> None:
        from generator.llm import build_chat_model

        model = build_chat_model(api_key="sk-test", model="deepseek-v4-pro")
        self.assertEqual(model.model_name, "deepseek-v4-pro")


class TestLLMHttpIntegration(unittest.TestCase):
    """真实 LangChain → ChatOpenAI HTTP 链路（本地 mock 服务器）验证：全部接口均可生成。"""

    def test_all_operations_generate_via_http(self) -> None:
        try:
            from generator.llm import LLMGenerator
        except Exception:  # pragma: no cover
            self.skipTest("langchain 未安装，跳过 HTTP 集成测试")
        doc = load_document(DEFAULT_DOC)
        ops = OpenApiParser(doc).operations()
        with MockOpenAIServer() as mock:
            generator = LLMGenerator(
                api_key="sk-mock",
                model="mock-model",
                base_url=f"http://127.0.0.1:{mock.port}/v1",
                direct=True,
            )
            results = []
            for op in ops:
                cases = generator.generate(op, doc=doc)
                results.append((op.method, op.path, len(cases)))
                self.assertGreaterEqual(len(cases), 2, msg=f"{op.method} {op.path} 用例不足")
                self.assertTrue(
                    any(c.case_type == "正常" for c in cases),
                    msg=f"{op.method} {op.path} 缺少正常用例",
                )
        self.assertEqual(len(results), 13)
        self.assertEqual(mock.requests, 13)


class TestAppSmoke(unittest.TestCase):
    def test_app_runs_headless(self) -> None:
        try:
            from streamlit.testing.v1 import AppTest
        except ImportError:
            self.skipTest("streamlit.testing 不可用，跳过页面冒烟")
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
        app.run()
        self.assertFalse(app.exception, msg=[str(e) for e in app.exception])
        self.assertGreaterEqual(len(app.tabs), 13)
        self.assertTrue(any(b.label == "✨ AI 增强当前接口" for b in app.button))
        labels = [metric.label for metric in app.metric]
        self.assertIn("当前用例总数", labels)
        self.assertIn("本地基础用例", labels)
        self.assertIn("覆盖接口", labels)

    def test_enhance_without_key_keeps_local_cases(self) -> None:
        try:
            from streamlit.testing.v1 import AppTest
        except ImportError:
            self.skipTest("streamlit.testing 不可用，跳过页面冒烟")
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
        app.run()
        enhance_buttons = [b for b in app.button if b.label == "✨ AI 增强当前接口"]
        self.assertTrue(enhance_buttons, "未找到「AI 增强当前接口」按钮")
        enhance_buttons[0].click().run()
        self.assertFalse(app.exception, msg=[str(e) for e in app.exception])
        warnings = " ".join(str(item.value) for item in app.warning)
        self.assertIn("本地基础用例", warnings)
        labels = [metric.label for metric in app.metric]
        self.assertIn("用例总数", labels)

    def test_enhance_all_requires_key_but_local_results_remain(self) -> None:
        try:
            from streamlit.testing.v1 import AppTest
        except ImportError:
            self.skipTest("streamlit.testing 不可用，跳过页面冒烟")
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
        app.run()
        all_buttons = [b for b in app.button if b.label == "✨ AI 增强全部接口"]
        self.assertTrue(all_buttons, "未找到「AI 增强全部接口」按钮")
        all_buttons[0].click().run()
        self.assertFalse(app.exception, msg=[str(e) for e in app.exception])
        all_text = " ".join(str(item.value) for item in app.warning)
        self.assertIn("API Key", all_text)
        labels = [m.label for m in app.metric]
        self.assertIn("当前用例总数", labels)
        self.assertIn("本地基础用例", labels)


if __name__ == "__main__":
    unittest.main()
