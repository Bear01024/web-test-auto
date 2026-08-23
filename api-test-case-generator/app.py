"""Streamlit 入口：接口功能测试用例生成工具。"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from generator.cases import generate_cases
from generator.models import TestCase
from generator.parser import load_document

ROOT = Path(__file__).resolve().parent
DEFAULT_DOC = ROOT.parent / "ecommerce-simulation" / "docs" / "openapi.yaml"

TYPE_COLORS = {"正常": "#d4edda", "异常": "#f8d7da"}
CATEGORY_COLORS = {"正常": "#d4edda", "参数校验异常": "#fff3cd", "业务资源异常": "#f8d7da"}


def group_cases(cases: list[TestCase]) -> dict[tuple[str, str, str], list[TestCase]]:
    groups: dict[tuple[str, str, str], list[TestCase]] = {}
    for case in cases:
        groups.setdefault((case.tag, case.method, case.path), []).append(case)
    return groups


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


def style_scenario(value: str) -> str:
    if value.startswith("鉴权"):
        return "background-color: #e2d9f3; color: #4b0082;"
    return ""


def style_status(value: str) -> str:
    if value.startswith("2"):
        return "background-color: #d4edda; color: #155724;"
    return "background-color: #f8d7da; color: #721c24;"


def build_markdown(cases: list[TestCase], doc_label: str) -> str:
    normal = sum(1 for c in cases if c.case_type == "正常")
    lines = [
        "# 接口功能测试用例",
        "",
        f"> 文档来源：{doc_label}",
        f"> 用例总数：{len(cases)}（正常 {normal} / 异常 {len(cases) - normal}）",
        "",
    ]
    for (tag, method, path), items in group_cases(cases).items():
        lines.append(f"## {method} {path}")
        lines.append("")
        lines.append(f"标签：{tag}｜用例数：{len(items)}")
        lines.append("")
        lines.append("| ID | 标题 | 类型 | 分类 | 场景 | 期望状态 |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for case in items:
            title = case.title.replace("|", "\\|")
            lines.append(
                f"| {case.id} | {title} | {case.case_type} | {case.category} | "
                f"{case.scenario} | {case.expected.status} |"
            )
        lines.append("")
    return "\n".join(lines)


def render_cases(cases: list[TestCase], doc_label: str) -> None:
    normal = sum(1 for c in cases if c.case_type == "正常")
    abnormal = len(cases) - normal
    operations = {(c.method, c.path) for c in cases}

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("接口数", len(operations))
    m2.metric("用例总数", len(cases))
    m3.metric("正常用例", normal)
    m4.metric("异常用例", abnormal)

    st.markdown(f"文档来源：{doc_label}")
    st.divider()
    st.subheader("🔍 筛选")

    tags = sorted({c.tag for c in cases})
    methods = sorted({c.method for c in cases})
    categories = sorted({c.category for c in cases})
    scenarios = sorted({c.scenario for c in cases})

    f1, f2, f3 = st.columns(3)
    sel_tags = f1.multiselect("标签", tags, default=tags)
    sel_methods = f2.multiselect("方法", methods, default=methods)
    sel_types = f3.multiselect("类型", ["正常", "异常"], default=["正常", "异常"])
    f4, f5, f6 = st.columns(3)
    sel_cats = f4.multiselect("分类", categories, default=categories)
    sel_scens = f5.multiselect("场景", scenarios, default=scenarios)
    keyword = f6.text_input("关键字", placeholder="标题 / 路径 / ID / 场景")

    def match(case: TestCase) -> bool:
        if case.tag not in sel_tags or case.method not in sel_methods or case.case_type not in sel_types:
            return False
        if case.category not in sel_cats or case.scenario not in sel_scens:
            return False
        if keyword:
            hay = " ".join([case.id, case.title, case.path, case.operation_id, case.scenario, case.description]).lower()
            if keyword.lower() not in hay:
                return False
        return True

    selected = [c for c in cases if match(c)]
    if not selected:
        st.info("没有匹配当前筛选条件的用例。")
        return

    st.divider()
    st.subheader("📋 用例列表")
    for (tag, method, path), items in group_cases(selected).items():
        with st.expander(f"{method} {path}（{len(items)} 条）", expanded=False):
            st.markdown(f"{badge(tag, '#d6e3ec', '#33586e')} {badge(method, '#cfe2ff', '#084298')}")
            frame = pd.DataFrame(
                [
                    {
                        "ID": c.id,
                        "标题": c.title,
                        "类型": c.case_type,
                        "分类": c.category,
                        "场景": c.scenario,
                        "期望": c.expected.status,
                    }
                    for c in items
                ]
            )
            styled = (
                frame.style.map(style_type, subset=["类型"])
                .map(style_category, subset=["分类"])
                .map(style_scenario, subset=["场景"])
                .map(style_status, subset=["期望"])
            )
            st.dataframe(styled, width="stretch", hide_index=True)
            for case in items:
                icon = "✅" if case.case_type == "正常" else "❌"
                with st.expander(f"{icon} {case.title}（期望 {case.expected.status}）", expanded=False):
                    col1, col2 = st.columns(2)
                    with col1:
                        st.markdown("**请求**")
                        st.code(json.dumps(case.request.to_dict(), ensure_ascii=False, indent=2), language="json")
                    with col2:
                        st.markdown("**期望**")
                        st.markdown(f"状态码：**{case.expected.status}**")
                        st.markdown(case.expected.description or "—")
                        st.markdown("验证点：")
                        for point in case.expected.check_points:
                            st.markdown(f"- {point}")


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
    st.caption("从 OpenAPI 3.x 文档自动生成接口功能测试用例（正常 + 异常场景）；仅生成与展示，不发送 HTTP 请求。")

    with st.sidebar:
        st.header("⚙️ 配置")
        source = st.radio("文档来源", ["项目内置文档", "上传文档文件"], index=0)
        uploaded = None
        if source == "上传文档文件":
            uploaded = st.file_uploader("上传 OpenAPI 文档（openapi.yaml / swagger.json）", type=["yaml", "yml", "json"])
        include_auth = st.checkbox("包含鉴权用例（token 缺失/无效/过期）", value=True)
        if st.button("🔄 重新生成用例"):
            st.rerun()

    doc = None
    doc_label = ""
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

    if "swagger" in doc and "openapi" not in doc:
        st.error("检测到 Swagger 2.0 文档，本工具 v1 仅支持 OpenAPI 3.x。")
        return

    try:
        cases = generate_cases(doc, include_auth=include_auth)
    except Exception as exc:
        st.error(f"用例生成失败：{exc}")
        return

    with st.sidebar:
        st.divider()
        st.download_button(
            "⬇️ 下载全部用例 JSON",
            data=json.dumps([c.to_dict() for c in cases], ensure_ascii=False, indent=2).encode("utf-8"),
            file_name="api-test-cases.json",
            mime="application/json",
        )
        st.download_button(
            "⬇️ 下载全部用例 Markdown",
            data=build_markdown(cases, doc_label).encode("utf-8"),
            file_name="api-test-cases.md",
            mime="text/markdown",
        )

    render_cases(cases, doc_label)


if __name__ == "__main__":
    main()
