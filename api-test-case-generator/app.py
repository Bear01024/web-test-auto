"""Streamlit 入口：LangChain 调用大模型（DeepSeek）根据 OpenAPI 文档生成接口测试用例。"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from generator.cases import generate_operation_cases
from generator.cache import AICaseCache, build_ai_cache_key, content_fingerprint, merge_cases
from generator.llm import (
    AI_PROMPT_VERSION,
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    LLMGenerator,
    doc_rules_text,
    operation_to_json,
    slice_supplement,
)
from generator.models import Operation, TestCase
from generator.parser import OpenApiParser, load_document

ROOT = Path(__file__).resolve().parent
DEFAULT_DOC = ROOT.parent / "ecommerce-simulation" / "docs" / "openapi.yaml"
DEFAULT_NOTES = ROOT.parent / "ecommerce-simulation" / "docs" / "接口补充说明.md"
AI_CACHE = AICaseCache(ROOT / ".cache" / "ai-cases")

TYPE_COLORS = {"正常": "#d4edda", "异常": "#f8d7da"}
CATEGORY_COLORS = {"正常": "#d4edda", "参数校验异常": "#fff3cd", "业务资源异常": "#f8d7da"}
SOURCE_LABELS = {
    "rules": "⚙️ 本地规则",
    "hybrid": "✨ 本地规则 + AI 新生成",
    "hybrid_cache": "⚡ 本地规则 + AI 缓存",
}
CASE_SOURCE_LABELS = {"rules": "本地规则", "llm": "AI 新生成", "llm_cache": "AI 缓存"}


def op_key(op: Operation) -> str:
    return f"{op.method} {op.path}"


def sanitize(text: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in text).strip("_")


def badge(text: str, background: str, color: str = "#212529") -> str:
    return (
        f'<span style="background-color:{background};color:{color};'
        f'padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600">{text}</span>'
    )


def style_type(value: str) -> str:
    bg = TYPE_COLORS.get(value, "#ffffff")
    color = "#155724" if value == "正常" else "#721c24"
    return f"background-color: {bg}; color: {color};"


def style_category(value: str) -> str:
    bg = CATEGORY_COLORS.get(value, "#ffffff")
    color = {"正常": "#155724", "参数校验异常": "#856404", "业务资源异常": "#721c24"}.get(value, "#212529")
    return f"background-color: {bg}; color: {color};"


SCENARIO_STYLES = {
    "正常": ("#dcefe4", "#246b45"),
    "参数缺失": ("#fff0d6", "#8a5700"),
    "参数为空": ("#fff0d6", "#8a5700"),
    "格式错误": ("#fde2e4", "#9b2c3b"),
    "类型错误": ("#f8dce6", "#8b3154"),
    "边界值": ("#f7e7c6", "#7a5300"),
    "枚举非法": ("#dff1f2", "#25666a"),
    "资源不存在": ("#dde7f3", "#315b7d"),
    "业务冲突": ("#f3e0d7", "#8b4528"),
}
DEFAULT_SCENARIO_STYLE = ("#e9ecef", "#495057")
AUTH_SCENARIO_STYLE = ("#e2d9f3", "#4b0082")


def scenario_colors(value: str) -> tuple[str, str]:
    if value.startswith("鉴权"):
        return AUTH_SCENARIO_STYLE
    return SCENARIO_STYLES.get(value, DEFAULT_SCENARIO_STYLE)


def style_scenario(value: str) -> str:
    bg, color = scenario_colors(value)
    return f"background-color: {bg}; color: {color};"


def style_status(value: str) -> str:
    if value.startswith("2"):
        return "background-color: #d4edda; color: #155724;"
    return "background-color: #f8d7da; color: #721c24;"


PRIORITY_STYLES = {
    "P0": ("#fce8d5", "#9a4d00"),
    "P1": ("#eadcf8", "#6b2e83"),
    "P2": ("#dceafa", "#245b8a"),
    "P3": ("#dcefe4", "#246b45"),
}


def style_priority(value: str) -> str:
    bg, color = PRIORITY_STYLES.get(value, ("#e2e3e5", "#212529"))
    return f"background-color: {bg}; color: {color};"


def _param_type(value: Any) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return "null" if value is None else type(value).__name__


def _path_param_value(template: str, concrete: str, name: str) -> str:
    for t, c in zip(template.split("/"), concrete.split("/")):
        if t == "{" + name + "}":
            return c
    return "—"


def _flatten_body(body: Any, schema: dict[str, Any] | None, prefix: str = "") -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not isinstance(body, dict):
        return rows
    props = (schema or {}).get("properties", {}) if schema else {}
    required = set((schema or {}).get("required", []) or [])
    if not isinstance(props, dict):
        props = {}
    for key, value in body.items():
        name = f"{prefix}{key}"
        child = props.get(key)
        if isinstance(value, dict):
            rows.extend(_flatten_body(value, child if isinstance(child, dict) else None, name + "."))
        else:
            rows.append(
                {
                    "参数名": name,
                    "类型": child.get("type", _param_type(value)) if isinstance(child, dict) else _param_type(value),
                    "值": str(value),
                    "必填": "是" if key in required else ("否" if isinstance(child, dict) else "—"),
                }
            )
    return rows


def case_parameter_rows(op: Operation, case: TestCase) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p in op.parameters:
        if p.location not in ("path", "query"):
            continue
        if p.location == "path":
            value = _path_param_value(op.path, case.request.path, p.name)
        else:
            value = case.request.query.get(p.name, "—")
        rows.append(
            {
                "参数名": f"{p.location}:{p.name}",
                "类型": p.schema.get("type", "string"),
                "值": str(value),
                "必填": "是" if p.required else "否",
            }
        )
    for name, value in case.request.headers.items():
        rows.append({"参数名": f"header:{name}", "类型": "string", "值": value, "必填": "—"})
    rows.extend(_flatten_body(case.request.body, op.request_body_schema))
    return rows


def case_steps(case: TestCase) -> list[str]:
    if case.steps:
        return case.steps
    return [f"1 发送请求 {case.request.method} {case.request.path}", "2 查看响应状态码", "3 校验响应体与业务断言"]


def cases_to_dataframe(cases: list[TestCase]) -> pd.DataFrame:
    rows = []
    for case in cases:
        rows.append(
            {
                "ID": case.id,
                "operationId": case.operation_id,
                "method": case.method,
                "path": case.path,
                "tag": case.tag,
                "title": case.title,
                "priority": case.priority,
                "case_type": case.case_type,
                "category": case.category,
                "scenario": case.scenario,
                "precondition": case.precondition,
                "description": case.description,
                "steps": " | ".join(case.steps),
                "expected_status": case.expected.status,
                "expected_description": case.expected.description,
                "check_points": " | ".join(case.expected.check_points),
                "request": json.dumps(case.request.to_dict(), ensure_ascii=False),
            }
        )
    return pd.DataFrame(rows)


def cases_to_csv(cases: list[TestCase]) -> bytes:
    return cases_to_dataframe(cases).to_csv(index=False).encode("utf-8-sig")


def build_markdown(cases: list[TestCase], doc_label: str, source_label: str) -> str:
    normal = sum(1 for c in cases if c.case_type == "正常")
    lines = [
        "# 接口功能测试用例",
        "",
        f"> 文档来源：{doc_label}",
        f"> 生成方式：{source_label}",
        f"> 用例总数：{len(cases)}（正常 {normal} / 异常 {len(cases) - normal}）",
        "",
    ]
    groups: dict[tuple[str, str, str], list[TestCase]] = {}
    for case in cases:
        groups.setdefault((case.tag, case.method, case.path), []).append(case)
    for (tag, method, path), items in groups.items():
        lines.append(f"## {method} {path}")
        lines.append("")
        lines.append(f"标签：{tag}｜用例数：{len(items)}")
        lines.append("")
        lines.append("| ID | 标题 | 优先级 | 类型 | 分类 | 场景 | 期望状态 |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for case in items:
            title = case.title.replace("|", "\\|")
            lines.append(
                f"| {case.id} | {title} | {case.priority} | {case.case_type} | {case.category} | "
                f"{case.scenario} | {case.expected.status} |"
            )
        lines.append("")
    return "\n".join(lines)


def all_generated_cases() -> list[TestCase]:
    cases: list[TestCase] = []
    for entry in st.session_state["generated"].values():
        cases.extend(entry["cases"])
    return cases


def local_entry(op: Operation, include_auth: bool) -> dict[str, Any]:
    """即时生成一个接口的确定性基础用例。"""
    started = time.perf_counter()
    cases = generate_operation_cases(op, include_auth=include_auth)
    return {
        "cases": cases,
        "source": "rules",
        "case_sources": {case.id: "rules" for case in cases},
        "ai_added": 0,
        "cache_hit": False,
        "error": "",
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "elapsed": f"{time.perf_counter() - started:.3f}s",
    }


def ensure_local_entries(ops: list[Operation], doc: dict[str, Any], include_auth: bool) -> None:
    """文档或鉴权选项变化时，为全部接口一次性建立本地基础用例。"""
    fingerprint = content_fingerprint({"doc": doc, "include_auth": include_auth})
    if st.session_state.get("baseline_fingerprint") == fingerprint:
        return
    started = time.perf_counter()
    st.session_state["generated"] = {op_key(op): local_entry(op, include_auth) for op in ops}
    st.session_state["baseline_fingerprint"] = fingerprint
    st.session_state["baseline_elapsed"] = time.perf_counter() - started


def _cache_context(op: Operation, cfg: dict[str, Any], doc: dict[str, Any]) -> tuple[str, str]:
    supplement = slice_supplement(cfg.get("extra_rules", ""), op.method, op.path)
    rules = doc_rules_text(doc, extra=supplement)
    key = build_ai_cache_key(
        operation=operation_to_json(op),
        rules=rules,
        model=cfg["model"],
        base_url=cfg["base_url"],
        include_auth=cfg["include_auth"],
        prompt_version=AI_PROMPT_VERSION,
    )
    return key, rules


def enhance_for_op(op: Operation, cfg: dict[str, Any], doc: dict[str, Any]) -> dict[str, Any]:
    """在本地基础用例上合并 AI 增强；优先读取持久缓存。"""
    started = time.perf_counter()
    entry = local_entry(op, cfg["include_auth"])
    base_cases = entry["cases"]
    cache_key, _ = _cache_context(op, cfg, doc)
    cached_cases = AI_CACHE.get(cache_key)
    if cached_cases is not None:
        merged, added = merge_cases(base_cases, cached_cases)
        entry.update(
            cases=merged,
            source="hybrid_cache",
            case_sources={
                **{case.id: "rules" for case in base_cases},
                **{case.id: "llm_cache" for case in added},
            },
            ai_added=len(added),
            cache_hit=True,
            elapsed=f"{time.perf_counter() - started:.3f}s",
        )
        return entry
    if not cfg.get("api_key"):
        entry["error"] = "未配置 DeepSeek API Key；已保留全部本地基础用例。"
        return entry
    try:
        generator = LLMGenerator(
            api_key=cfg["api_key"],
            model=cfg["model"],
            base_url=cfg["base_url"],
            direct=cfg["direct"],
        )
        ai_cases = generator.generate(
            op,
            doc=doc,
            include_auth=cfg["include_auth"],
            extra_rules=cfg.get("extra_rules", ""),
            existing_cases=base_cases,
        )
        merged, added = merge_cases(base_cases, ai_cases)
        cache_error = ""
        try:
            AI_CACHE.put(cache_key, ai_cases)
        except OSError as exc:
            cache_error = f"AI 用例已生成，但缓存写入失败：{exc}"
        entry.update(
            cases=merged,
            source="hybrid",
            case_sources={
                **{case.id: "rules" for case in base_cases},
                **{case.id: "llm" for case in added},
            },
            ai_added=len(added),
            error=cache_error,
            elapsed=f"{time.perf_counter() - started:.1f}s",
        )
        return entry
    except Exception as exc:  # noqa: BLE001 - AI 失败不能影响本地基础用例
        entry["error"] = f"AI 增强失败：{type(exc).__name__}: {exc}；已保留全部本地基础用例。"
        entry["elapsed"] = f"{time.perf_counter() - started:.1f}s"
        return entry


def enhance_all(ops: list[Operation], cfg: dict[str, Any], doc: dict[str, Any]) -> None:
    generated = st.session_state["generated"]
    total = len(ops)
    progress = st.progress(0.0, text="正在并行增强全部接口…")
    done = 0
    with ThreadPoolExecutor(max_workers=min(6, total)) as pool:
        futures = {pool.submit(enhance_for_op, op, cfg, doc): op for op in ops}
        for future in as_completed(futures):
            op = futures[future]
            try:
                generated[op_key(op)] = future.result()
            except Exception as exc:  # noqa: BLE001 - 单个接口失败不影响其余接口
                entry = local_entry(op, cfg["include_auth"])
                entry["error"] = f"AI 增强失败：{type(exc).__name__}: {exc}"
                generated[op_key(op)] = entry
            done += 1
            progress.progress(done / total, text=f"已完成 {done}/{total}：{op.method} {op.path}")
    progress.empty()
    enhanced = sum(1 for entry in generated.values() if entry.get("source") in ("hybrid", "hybrid_cache"))
    cache_hits = sum(1 for entry in generated.values() if entry.get("cache_hit"))
    failures = sum(1 for entry in generated.values() if entry.get("error"))
    if failures:
        st.warning(f"AI 增强完成：成功 {enhanced}/{total}，缓存命中 {cache_hits}，失败 {failures}；失败接口仍保留本地用例。")
    else:
        st.success(f"AI 增强完成：{enhanced}/{total} 个接口，缓存命中 {cache_hits}。")


def render_top_stats(ops: list[Operation]) -> None:
    """页面顶部统计：本地基础用例即时可用，AI 仅作为增量。"""
    generated = st.session_state["generated"]
    entries = [e for e in generated.values() if e.get("cases")]
    if not entries:
        st.caption("正在建立本地基础用例…")
        return
    all_cases = [c for e in entries for c in e["cases"]]
    local_count = sum(
        1 for entry in entries for case in entry["cases"] if entry.get("case_sources", {}).get(case.id) == "rules"
    )
    ai_count = len(all_cases) - local_count
    covered = len([e for e in entries if e["cases"]])
    normal = sum(1 for c in all_cases if c.case_type == "正常")
    abnormal = len(all_cases) - normal
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("当前用例总数", len(all_cases))
    m2.metric("本地基础用例", local_count)
    m3.metric("覆盖接口", f"{covered}/{len(ops)}")
    m4.metric("AI 增强用例", ai_count)
    st.markdown(
        f"""
        <div style="display:flex;gap:16px;margin:8px 0 4px;">
          <div style="background:#d4edda;color:#155724;border-radius:12px;padding:10px 28px;min-width:140px;text-align:center;">
            <div style="font-size:13px;font-weight:700;">正常用例</div>
            <div style="font-size:30px;font-weight:800;line-height:1.2;">{normal}</div>
          </div>
          <div style="background:#fff3cd;color:#856404;border-radius:12px;padding:10px 28px;min-width:140px;text-align:center;">
            <div style="font-size:13px;font-weight:700;">异常用例</div>
            <div style="font-size:30px;font-weight:800;line-height:1.2;">{abnormal}</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    baseline_ms = st.session_state.get("baseline_elapsed", 0.0) * 1000
    cache_hits = sum(1 for entry in entries if entry.get("cache_hit"))
    st.caption(f"本地解析与基础生成耗时 {baseline_ms:.1f} ms｜AI 缓存命中接口 {cache_hits} 个")


def render_entry(entry: dict[str, Any], op: Operation) -> None:
    cases = entry["cases"]
    if entry.get("error"):
        st.warning(entry["error"])
    source_label = SOURCE_LABELS.get(entry.get("source", ""), entry.get("source", "未知"))
    elapsed = f"｜耗时 {entry.get('elapsed', '—')}" if entry.get("elapsed") else ""
    st.caption(
        f"来源：{source_label}｜AI 新增 {entry.get('ai_added', 0)} 条｜"
        f"生成时间：{entry.get('at', '—')}{elapsed}｜共 {len(cases)} 条"
    )

    normal = sum(1 for c in cases if c.case_type == "正常")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("用例总数", len(cases))
    m2.metric("正常用例", normal)
    m3.metric("异常用例", len(cases) - normal)
    m4.metric("期望覆盖", "、".join(sorted({c.expected.status for c in cases})))

    frame = cases_to_dataframe(cases)[
        ["ID", "title", "tag", "priority", "case_type", "category", "scenario", "expected_status"]
    ].copy()
    case_sources = entry.get("case_sources", {})
    frame.insert(1, "source", [CASE_SOURCE_LABELS.get(case_sources.get(case.id, "rules"), "本地规则") for case in cases])
    styled = (
        frame.style.map(style_priority, subset=["priority"])
        .map(style_type, subset=["case_type"])
        .map(style_category, subset=["category"])
        .map(style_scenario, subset=["scenario"])
        .map(style_status, subset=["expected_status"])
    )
    st.dataframe(styled, width="stretch", hide_index=True)

    for case in cases:
        icon = "✅" if case.case_type == "正常" else "❌"
        p_bg, p_color = PRIORITY_STYLES.get(case.priority, ("#e2e3e5", "#212529"))
        s_bg, s_color = scenario_colors(case.scenario)
        source = CASE_SOURCE_LABELS.get(case_sources.get(case.id, "rules"), "本地规则")
        with st.expander(f"{icon} {case.title}（{case.expected.status}｜{case.category}｜{case.priority}）", expanded=False):
            st.markdown(
                badge(f"来源：{source}", "#e8eef3", "#33586e")
                + " "
                + badge(f"模块：{case.tag}", "#d6e3ec", "#33586e")
                + " "
                + badge(f"优先级：{case.priority}", p_bg, p_color)
                + " "
                + badge(f"类型：{case.case_type}", "#cfe2ff", "#084298")
                + " "
                + badge(f"分类：{case.category}", "#fff3cd", "#856404")
                + " "
                + badge(f"场景：{case.scenario}", s_bg, s_color),
                unsafe_allow_html=True,
            )
            st.markdown(f"**描述**：{case.description or '—'}")
            st.markdown(f"**前置条件**：{case.precondition or '无'}")
            col1, col2 = st.columns(2)
            with col1:
                st.markdown(f"**请求类型**：{case.request.method} {case.request.path}")
                param_rows = case_parameter_rows(op, case)
                if param_rows:
                    st.dataframe(pd.DataFrame(param_rows), width="stretch", hide_index=True)
                else:
                    st.caption("无请求参数")
                st.markdown("**操作步骤**")
                for step in case_steps(case):
                    st.markdown(f"- {step}")
            with col2:
                st.markdown("**预期结果**")
                st.markdown(f"状态码：**{case.expected.status}**")
                st.markdown(f"响应主体：{case.expected.description or '—'}")
                st.markdown("业务逻辑 / 校验点：")
                for point in case.expected.check_points:
                    st.markdown(f"- {point}")

    st.download_button(
        "⬇️ 下载本接口用例 CSV",
        data=cases_to_csv(cases),
        file_name=f"api-test-cases_{sanitize(op.method)}_{sanitize(op.path)}.csv",
        mime="text/csv",
    )


def render_tab(tab: Any, op: Operation, cfg: dict[str, Any], doc: dict[str, Any]) -> None:
    key = op_key(op)
    with tab:
        st.markdown(f"### {op.method} {op.path}")
        header = f"`{op.operation_id}`｜标签：{op.tag}"
        if op.summary:
            header += f"｜{op.summary}"
        st.caption(header)
        if op.description:
            st.markdown(op.description)
        st.divider()
        if st.button("✨ AI 增强当前接口", key=f"enhance_{key}", type="primary", width="stretch"):
            with st.spinner(f"正在为 {op.method} {op.path} 补充复杂场景；缓存命中时会立即完成…"):
                st.session_state["generated"][key] = enhance_for_op(op, cfg, doc)
        render_entry(st.session_state["generated"][key], op)


def main() -> None:
    st.set_page_config(page_title="接口功能测试用例生成工具", page_icon="🧪", layout="wide")
    st.html(
        """
        <style>
            .app-title {
                margin: 0 0 0.65rem;
                font-size: 3rem;
                font-weight: 700;
                line-height: 1.2;
                letter-spacing: -0.025em;
            }
            .app-title__text {
                color: #123f32;
                background: linear-gradient(105deg, #082f24 0%, #145a43 48%, #3f7758 100%);
                -webkit-background-clip: text;
                background-clip: text;
                -webkit-text-fill-color: transparent;
            }
        </style>
        <h1 class="app-title">
            <span aria-hidden="true">🧪</span>
            <span class="app-title__text">接口功能测试用例生成工具</span>
        </h1>
        """
    )
    st.caption(
        "OpenAPI / Swagger 文档由本地规则即时生成基础用例；DeepSeek 仅按需补充复杂场景。"
        "仅生成与展示，不发送 HTTP 请求。"
    )
    st.session_state.setdefault("generated", {})
    st.session_state.setdefault("enhance_all", False)

    with st.sidebar:
        st.header("⚙️ 生成配置")
        st.caption("基础用例始终在本地生成；以下配置仅用于可选的 AI 增强。")
        api_key = st.text_input(
            "DeepSeek API Key（可选）",
            type="password",
            help="仅在点击 AI 增强时使用，不会写入缓存或日志。",
        )
        model = st.text_input(
            "DeepSeek 模型名",
            value=DEFAULT_MODEL,
            help="支持：deepseek-v4-pro / deepseek-v4-flash / deepseek-v4-flash-vision-exp（大小写会自动归一化）",
        )
        base_url = st.text_input("API Base URL", value=DEFAULT_BASE_URL)
        direct = st.checkbox("直连 DeepSeek（不走系统代理）", value=False, help="关闭时使用系统 HTTP/HTTPS 代理。")
        include_auth = st.checkbox("包含鉴权用例（token 缺失/无效）", value=True)
        if not api_key:
            st.info("未填写 API Key：本地基础用例仍会完整生成。")

        st.divider()
        st.subheader("📄 文档来源")
        source = st.radio("文档来源", ["项目内置文档", "上传文档文件"], index=0)
        uploaded = None
        uploaded_notes = None
        if source == "上传文档文件":
            uploaded = st.file_uploader("上传 OpenAPI 文档（openapi.yaml / swagger.json）", type=["yaml", "yml", "json"])
            uploaded_notes = st.file_uploader(
                "上传接口补充说明（可选，.md / .txt）",
                type=["md", "txt"],
                help="与 Swagger 分开的业务补充。不传则大模型只看 OpenAPI 描述。",
            )

        st.divider()
        if st.button("✨ AI 增强全部接口", width="stretch"):
            st.session_state["enhance_all"] = True
            st.rerun()
        if st.button("🗑️ 清除 AI 缓存", width="stretch"):
            removed = AI_CACHE.clear()
            st.session_state["baseline_fingerprint"] = None
            st.toast(f"已清除 {removed} 条 AI 缓存。")
            st.rerun()

    # ---------- 加载文档 ----------
    doc = None
    doc_label = ""
    extra_rules = ""
    if source == "项目内置文档":
        if not DEFAULT_DOC.exists():
            st.error(f"未找到内置文档：{DEFAULT_DOC}")
            return
        try:
            doc = load_document(DEFAULT_DOC)
            doc_label = f"项目内置：{DEFAULT_DOC.relative_to(ROOT.parent)}"
        except Exception as exc:
            st.error(f"内置文档解析失败：{exc}")
            return
        if DEFAULT_NOTES.exists():
            extra_rules = DEFAULT_NOTES.read_text(encoding="utf-8")
            st.caption(f"已加载接口补充说明：{DEFAULT_NOTES.relative_to(ROOT.parent)}（独立于 Swagger）")
        else:
            st.caption("未找到接口补充说明，大模型只使用 OpenAPI 描述。")
    else:
        if uploaded is None:
            st.info("请上传 OpenAPI 文档（openapi.yaml / swagger.json）")
            return
        try:
            doc = load_document(uploaded.getvalue())
            doc_label = f"上传：{uploaded.name}"
        except Exception as exc:
            st.error(f"文档解析失败：{exc}")
            return
        if uploaded_notes is not None:
            extra_rules = uploaded_notes.getvalue().decode("utf-8")
            st.caption(f"已加载接口补充说明：{uploaded_notes.name}")

    st.session_state["doc_label"] = doc_label
    if "swagger" in doc and "openapi" not in doc:
        st.error("检测到 Swagger 2.0 文档，本工具仅支持 OpenAPI 3.x。")
        return

    ops = OpenApiParser(doc).operations()
    if not ops:
        st.error("文档中未解析到任何接口（paths 为空）。")
        return

    ensure_local_entries(ops, doc, include_auth)

    cfg = {
        "api_key": api_key,
        "model": model,
        "base_url": base_url,
        "direct": direct,
        "include_auth": include_auth,
        "extra_rules": extra_rules,
    }

    if st.session_state.pop("enhance_all", False):
        if api_key:
            enhance_all(ops, cfg, doc)
        else:
            st.warning("请先填写 DeepSeek API Key，再执行全部接口 AI 增强；本地基础用例已可使用。")

    with st.sidebar:
        all_cases = all_generated_cases()
        st.divider()
        st.subheader("📦 导出")
        st.download_button(
            "⬇️ 下载全部用例 CSV",
            data=cases_to_csv(all_cases),
            file_name="api-test-cases.csv",
            mime="text/csv",
        )
        st.download_button(
            "⬇️ 下载全部用例 JSON",
            data=json.dumps([case.to_dict() for case in all_cases], ensure_ascii=False, indent=2).encode("utf-8"),
            file_name="api-test-cases.json",
            mime="application/json",
        )
        st.download_button(
            "⬇️ 下载全部用例 Markdown",
            data=build_markdown(all_cases, doc_label_of_run(), "本地规则 + AI 按需增强").encode("utf-8"),
            file_name="api-test-cases.md",
            mime="text/markdown",
        )

    st.divider()
    render_top_stats(ops)
    st.divider()

    st.subheader("📑 接口列表（分 Tab）")
    st.caption("基础用例已经本地生成；点击「AI 增强当前接口」仅补充复杂业务场景。")
    tabs = st.tabs([op_key(op) for op in ops], on_change="rerun")
    for tab, op in zip(tabs, ops):
        if tab.open:
            render_tab(tab, op, cfg, doc)


def doc_label_of_run() -> str:
    return str(st.session_state.get("doc_label", "OpenAPI 文档"))


if __name__ == "__main__":
    main()
