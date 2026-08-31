"""用例生成 HTTP API 与 CLI 共用的编排：解析文档、本地生成、AI 增强。"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .cache import AICaseCache, build_ai_cache_key, merge_cases
from .cases import generate_operation_cases
from .llm import (
    AI_PROMPT_VERSION,
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    LLMGenerator,
    doc_rules_text,
    operation_to_json,
    slice_supplement,
)
from .models import Operation, TestCase
from .parser import OpenApiParser, load_document

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DOC = ROOT.parent / "ecommerce-simulation" / "docs" / "openapi.yaml"
DEFAULT_NOTES = ROOT.parent / "ecommerce-simulation" / "docs" / "接口补充说明.md"


class SpecError(ValueError):
    """OpenAPI 文档无法使用。"""

    code = "INVALID_DOCUMENT"


class OperationNotFound(LookupError):
    """method + path / operationId 在文档中不存在。"""

    code = "OPERATION_NOT_FOUND"


@dataclass
class Runtime:
    cache: AICaseCache
    default_doc: Path = DEFAULT_DOC
    default_notes: Path = DEFAULT_NOTES


@dataclass
class EnhanceConfig:
    include_auth: bool = True
    extra_rules: str = ""
    api_key: str = ""
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    direct: bool = False


@dataclass
class OperationResult:
    cases: list[TestCase]
    source: str
    case_sources: dict[str, str]
    ai_added: int = 0
    cache_hit: bool = False
    error: str = ""
    elapsed: float = 0.0


@dataclass
class BatchResult:
    doc_label: str
    operations: list[Operation]
    results: dict[str, OperationResult]
    elapsed: float
    warnings: list[str] = field(default_factory=list)

    @property
    def cases(self) -> list[TestCase]:
        items: list[TestCase] = []
        for op in self.operations:
            items.extend(self.results[op_key(op)].cases)
        return items

    @property
    def source(self) -> str:
        sources = {entry.source for entry in self.results.values()}
        if sources <= {"hybrid", "hybrid_cache"}:
            return "hybrid" if "hybrid" in sources else "hybrid_cache"
        if sources == {"rules"}:
            return "rules"
        return "mixed"


def op_key(op: Operation) -> str:
    return f"{op.method} {op.path}"


def case_payload(case: TestCase, source: str = "rules") -> dict[str, Any]:
    payload = case.to_dict()
    payload["source"] = source
    return payload


def load_spec(
    document: str | None,
    notes: str | None,
    runtime: Runtime,
) -> tuple[dict[str, Any], str, str]:
    """加载 OpenAPI 文档与接口补充说明。未传 document 时使用内置电商契约。"""
    raw = (document or "").strip()
    if raw:
        try:
            doc = load_document(raw)
        except Exception as exc:  # noqa: BLE001 - 转成对调用方友好的文档错误
            raise SpecError(f"文档解析失败：{exc}") from exc
        label = "request"
        extra = notes or ""
    else:
        if not runtime.default_doc.exists():
            raise SpecError(f"未找到内置文档：{runtime.default_doc}")
        try:
            doc = load_document(runtime.default_doc)
        except Exception as exc:  # noqa: BLE001
            raise SpecError(f"内置文档解析失败：{exc}") from exc
        label = f"builtin:{runtime.default_doc.name}"
        if notes is not None:
            extra = notes
        elif runtime.default_notes.exists():
            extra = runtime.default_notes.read_text(encoding="utf-8")
        else:
            extra = ""
    if not isinstance(doc, dict):
        raise SpecError("文档内容不是有效的 OpenAPI 对象")
    if "swagger" in doc and "openapi" not in doc:
        raise SpecError("检测到 Swagger 2.0 文档，本服务仅支持 OpenAPI 3.x")
    return doc, extra, label


def parse_operations(doc: dict[str, Any]) -> list[Operation]:
    ops = OpenApiParser(doc).operations()
    if not ops:
        raise SpecError("文档中未解析到任何接口（paths 为空）")
    return ops


def select_operations(
    ops: list[Operation],
    *,
    method: str | None = None,
    path: str | None = None,
    operation_id: str | None = None,
) -> list[Operation]:
    if operation_id:
        found = [op for op in ops if op.operation_id == operation_id]
        if not found:
            raise OperationNotFound(f"未找到 operationId：{operation_id}")
        return found
    method_raw = (method or "").strip()
    path_raw = (path or "").strip()
    if method_raw or path_raw:
        if not method_raw or not path_raw:
            raise SpecError("筛选单个接口时，method 与 path 必须同时提供")
        method_u = method_raw.upper()
        found = [op for op in ops if op.method == method_u and op.path == path_raw]
        if not found:
            raise OperationNotFound(f"未找到接口：{method_u} {path_raw}")
        return found
    return ops


def operation_summary(op: Operation) -> dict[str, Any]:
    return {
        "method": op.method,
        "path": op.path,
        "operationId": op.operation_id,
        "tag": op.tag,
        "summary": op.summary,
        "description": op.description,
        "hasRequestBody": op.request_body_schema is not None or op.request_body_example is not None,
        "parameters": [
            {
                "name": param.name,
                "in": param.location,
                "required": param.required,
                "type": param.schema.get("type", "string") if param.schema else "string",
            }
            for param in op.parameters
        ],
    }


def doc_info(doc: dict[str, Any]) -> dict[str, str]:
    info = doc.get("info") if isinstance(doc.get("info"), dict) else {}
    return {
        "title": str(info.get("title") or ""),
        "version": str(info.get("version") or ""),
        "description": str(info.get("description") or ""),
    }


def generate_local_entry(op: Operation, include_auth: bool) -> OperationResult:
    started = time.perf_counter()
    cases = generate_operation_cases(op, include_auth=include_auth)
    return OperationResult(
        cases=cases,
        source="rules",
        case_sources={case.id: "rules" for case in cases},
        elapsed=time.perf_counter() - started,
    )


def _cache_key(op: Operation, cfg: EnhanceConfig, doc: dict[str, Any]) -> str:
    supplement = slice_supplement(cfg.extra_rules, op.method, op.path)
    rules = doc_rules_text(doc, extra=supplement)
    return build_ai_cache_key(
        operation=operation_to_json(op),
        rules=rules,
        model=cfg.model,
        base_url=cfg.base_url,
        include_auth=cfg.include_auth,
        prompt_version=AI_PROMPT_VERSION,
    )


def enhance_operation(op: Operation, cfg: EnhanceConfig, doc: dict[str, Any], cache: AICaseCache) -> OperationResult:
    """在本地基础用例上合并 AI 增强；优先读缓存。失败时保留本地用例。"""
    started = time.perf_counter()
    entry = generate_local_entry(op, cfg.include_auth)
    base_cases = entry.cases
    cache_key = _cache_key(op, cfg, doc)
    cached_cases = cache.get(cache_key)
    if cached_cases is not None:
        merged, added = merge_cases(base_cases, cached_cases)
        entry.cases = merged
        entry.source = "hybrid_cache"
        entry.case_sources = {
            **{case.id: "rules" for case in base_cases},
            **{case.id: "llm_cache" for case in added},
        }
        entry.ai_added = len(added)
        entry.cache_hit = True
        entry.elapsed = time.perf_counter() - started
        return entry
    if not cfg.api_key:
        entry.error = "未配置 DeepSeek API Key；已保留全部本地基础用例。"
        entry.elapsed = time.perf_counter() - started
        return entry
    try:
        generator = LLMGenerator(
            api_key=cfg.api_key,
            model=cfg.model,
            base_url=cfg.base_url,
            direct=cfg.direct,
        )
        ai_cases = generator.generate(
            op,
            doc=doc,
            include_auth=cfg.include_auth,
            extra_rules=cfg.extra_rules,
            existing_cases=base_cases,
        )
        merged, added = merge_cases(base_cases, ai_cases)
        try:
            cache.put(cache_key, ai_cases)
        except OSError as exc:
            entry.error = f"AI 用例已生成，但缓存写入失败：{exc}"
        entry.cases = merged
        entry.source = "hybrid"
        entry.case_sources = {
            **{case.id: "rules" for case in base_cases},
            **{case.id: "llm" for case in added},
        }
        entry.ai_added = len(added)
        entry.elapsed = time.perf_counter() - started
        return entry
    except Exception as exc:  # noqa: BLE001 - AI 失败不能丢掉本地基础用例
        entry.error = f"AI 增强失败：{type(exc).__name__}: {exc}；已保留全部本地基础用例。"
        entry.elapsed = time.perf_counter() - started
        return entry


def run_parse(
    runtime: Runtime,
    *,
    document: str | None = None,
    notes: str | None = None,
) -> tuple[str, dict[str, str], list[Operation]]:
    doc, _extra, label = load_spec(document, notes, runtime)
    ops = parse_operations(doc)
    return label, doc_info(doc), ops


def run_generate(
    runtime: Runtime,
    *,
    document: str | None = None,
    notes: str | None = None,
    include_auth: bool = True,
    method: str | None = None,
    path: str | None = None,
    operation_id: str | None = None,
) -> BatchResult:
    started = time.perf_counter()
    doc, extra, label = load_spec(document, notes, runtime)
    selected = select_operations(
        parse_operations(doc),
        method=method,
        path=path,
        operation_id=operation_id,
    )
    results = {op_key(op): generate_local_entry(op, include_auth) for op in selected}
    return BatchResult(
        doc_label=label,
        operations=selected,
        results=results,
        elapsed=time.perf_counter() - started,
        warnings=[],
    )


def run_enhance(
    runtime: Runtime,
    cfg: EnhanceConfig,
    *,
    document: str | None = None,
    notes: str | None = None,
    method: str | None = None,
    path: str | None = None,
    operation_id: str | None = None,
) -> BatchResult:
    started = time.perf_counter()
    doc, extra, label = load_spec(document, notes, runtime)
    cfg.extra_rules = extra
    selected = select_operations(
        parse_operations(doc),
        method=method,
        path=path,
        operation_id=operation_id,
    )
    results: dict[str, OperationResult] = {}
    warnings: list[str] = []
    if len(selected) == 1:
        entry = enhance_operation(selected[0], cfg, doc, runtime.cache)
        results[op_key(selected[0])] = entry
        if entry.error:
            warnings.append(f"{op_key(selected[0])}：{entry.error}")
    else:
        with ThreadPoolExecutor(max_workers=min(6, len(selected))) as pool:
            futures = {pool.submit(enhance_operation, op, cfg, doc, runtime.cache): op for op in selected}
            for future in as_completed(futures):
                op = futures[future]
                try:
                    entry = future.result()
                except Exception as exc:  # noqa: BLE001
                    entry = generate_local_entry(op, cfg.include_auth)
                    entry.error = f"AI 增强失败：{type(exc).__name__}: {exc}"
                results[op_key(op)] = entry
                if entry.error:
                    warnings.append(f"{op_key(op)}：{entry.error}")
    return BatchResult(
        doc_label=label,
        operations=selected,
        results=results,
        elapsed=time.perf_counter() - started,
        warnings=warnings,
    )


def batch_stats(batch: BatchResult) -> dict[str, Any]:
    cases = batch.cases
    normal = sum(1 for case in cases if case.case_type == "正常")
    ai_added = sum(entry.ai_added for entry in batch.results.values())
    cache_hits = sum(1 for entry in batch.results.values() if entry.cache_hit)
    return {
        "operations": len(batch.operations),
        "total": len(cases),
        "normal": normal,
        "abnormal": len(cases) - normal,
        "aiAdded": ai_added,
        "cacheHits": cache_hits,
    }


def batch_case_payloads(batch: BatchResult) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for op in batch.operations:
        entry = batch.results[op_key(op)]
        for case in entry.cases:
            items.append(case_payload(case, entry.case_sources.get(case.id, "rules")))
    return items
