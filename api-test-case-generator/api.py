"""接口功能测试用例生成器 HTTP API（FastAPI / OpenAPI / Swagger UI）。"""
from __future__ import annotations

from pathlib import Path
from textwrap import dedent
from typing import Annotated, Any, Literal

import yaml
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from generator.cache import AICaseCache
from generator.llm import DEFAULT_BASE_URL, DEFAULT_MODEL
from generator.service import (
    DEFAULT_DOC,
    DEFAULT_NOTES,
    EnhanceConfig,
    OperationNotFound,
    Runtime,
    SpecError,
    batch_case_payloads,
    batch_stats,
    operation_summary,
    run_enhance,
    run_generate,
    run_parse,
)

API_VERSION = "1.0.0"
API_DESCRIPTION = dedent(
    """
    接口功能测试用例生成器的 HTTP 接口。读取 OpenAPI 3.x 文档，由本地规则引擎生成正常/异常基础用例；
    可选调用 DeepSeek 按接口补充 2–4 条复杂业务场景。

    本服务**只生成用例，不向被测系统发 HTTP 请求**。页面版入口仍是 Streamlit（默认 `http://localhost:8501`）。

    **默认文档**（请求体省略 `document` 时）：
    - 契约：`ecommerce-simulation/docs/openapi.yaml`
    - 补充说明：`ecommerce-simulation/docs/接口补充说明.md`（独立于 Swagger，按接口注入前置条件与业务异常码）

    **生成策略**
    - `POST /v1/generate`：纯本地规则，不需要 API Key，通常在 1 秒内返回。
    - `POST /v1/enhance`：先出本地用例，再合并 AI 增量；无 Key 或 AI 失败时仍返回本地用例，并在 `warnings` 说明原因。
    - 成功的 AI 结果缓存在 `.cache/ai-cases/`，缓存键不含 API Key。

    **筛选**
    - 不传 `method` / `path` / `operationId`：处理文档中全部接口。
    - `method` 与 `path` 必须成对出现；也可只传 `operationId`。
    """
).strip()


class ErrorBody(BaseModel):
    code: str = Field(examples=["INVALID_DOCUMENT"])
    message: str = Field(examples=["文档解析失败"])
    details: list[dict[str, str]] | None = None


class ParameterOut(BaseModel):
    name: str
    in_: str = Field(alias="in")
    required: bool
    type: str = "string"

    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)


class OperationOut(BaseModel):
    method: str = Field(examples=["POST"])
    path: str = Field(examples=["/orders"])
    operationId: str = Field(examples=["placeOrder"])
    tag: str = Field(examples=["Orders"])
    summary: str = ""
    description: str = ""
    hasRequestBody: bool = False
    parameters: list[ParameterOut] = Field(default_factory=list)


class DocInfoOut(BaseModel):
    title: str = ""
    version: str = ""
    description: str = ""


class RequestSpecOut(BaseModel):
    method: str
    path: str
    query: dict[str, Any] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    body: Any = None


class ExpectedOut(BaseModel):
    status: str = Field(examples=["201"])
    description: str = ""
    checkPoints: list[str] = Field(default_factory=list)


class TestCaseOut(BaseModel):
    id: str
    operationId: str
    method: str
    path: str
    tag: str
    title: str
    case_type: Literal["正常", "异常"]
    category: Literal["正常", "参数校验异常", "业务资源异常"]
    scenario: str
    description: str = ""
    priority: str = "P2"
    precondition: str = ""
    steps: list[str] = Field(default_factory=list)
    request: RequestSpecOut
    expected: ExpectedOut
    source: Literal["rules", "llm", "llm_cache"] = "rules"


class StatsOut(BaseModel):
    operations: int
    total: int
    normal: int
    abnormal: int
    aiAdded: int = 0
    cacheHits: int = 0


class HealthOut(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    builtinDocument: bool
    builtinNotes: bool


class ParseResponse(BaseModel):
    docLabel: str
    info: DocInfoOut
    operations: list[OperationOut]


class GenerateRequest(BaseModel):
    document: str = Field(
        "",
        description="OpenAPI 3.x 的 YAML 或 JSON 文本。留空则使用项目内置电商契约。",
    )
    notes: str | None = Field(
        None,
        description="接口补充说明 Markdown。省略且使用内置文档时，自动加载默认补充说明；自定义 document 时默认不带补充说明。",
    )
    includeAuth: bool = Field(True, description="是否生成 token 缺失/无效/过期类鉴权用例。")
    method: str | None = Field(None, description="筛选单个接口的 HTTP 方法，需与 path 同时提供。", examples=["POST"])
    path: str | None = Field(None, description="筛选单个接口的路径模板，需与 method 同时提供。", examples=["/orders"])
    operationId: str | None = Field(None, description="按 OpenAPI operationId 筛选，优先于 method/path。")

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {"includeAuth": True},
                {"includeAuth": True, "method": "POST", "path": "/orders"},
            ]
        },
    )


class EnhanceRequest(GenerateRequest):
    apiKey: str = Field(
        "",
        description="DeepSeek API Key。也可放在请求头 X-DeepSeek-API-Key；请求头优先。不会写入缓存。",
        json_schema_extra={"format": "password"},
    )
    model: str = Field(DEFAULT_MODEL, description="DeepSeek 模型名，已知别名会自动归一化为小写。")
    baseUrl: str = Field(DEFAULT_BASE_URL, description="兼容 OpenAI 协议的 Base URL。")
    direct: bool = Field(False, description="为 true 时直连、不走系统 HTTP 代理。")

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {"includeAuth": True, "method": "POST", "path": "/orders", "direct": True},
            ]
        },
    )


class GenerateResponse(BaseModel):
    docLabel: str
    source: Literal["rules", "hybrid", "hybrid_cache", "mixed"]
    elapsedMs: float
    stats: StatsOut
    cases: list[TestCaseOut]
    warnings: list[str] = Field(default_factory=list)


class CacheClearResponse(BaseModel):
    removed: int


def _runtime(request: Request) -> Runtime:
    return request.app.state.runtime


def _http_error(exc: SpecError | OperationNotFound) -> HTTPException:
    status = 404 if isinstance(exc, OperationNotFound) else 400
    return HTTPException(status_code=status, detail={"code": exc.code, "message": str(exc)})


def _serialize_generate(batch) -> dict[str, Any]:
    return {
        "docLabel": batch.doc_label,
        "source": batch.source,
        "elapsedMs": round(batch.elapsed * 1000, 1),
        "stats": batch_stats(batch),
        "cases": batch_case_payloads(batch),
        "warnings": batch.warnings,
    }


def create_app(
    *,
    cache_root: Path | None = None,
    default_doc: Path | None = None,
    default_notes: Path | None = None,
) -> FastAPI:
    application = FastAPI(
        title="接口功能测试用例生成器 API",
        version=API_VERSION,
        description=API_DESCRIPTION,
        contact={"name": "api-test-case-generator"},
        license_info={"name": "UNLICENSED"},
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        servers=[
            {"url": "http://localhost:8000", "description": "本地开发"},
        ],
        openapi_tags=[
            {"name": "Meta", "description": "健康检查与规范导出"},
            {"name": "Parse", "description": "解析 OpenAPI，列出可生成用例的接口"},
            {"name": "Generate", "description": "本地规则引擎生成基础用例"},
            {"name": "Enhance", "description": "在本地用例上按需合并 DeepSeek 增量用例"},
            {"name": "Cache", "description": "AI 结果磁盘缓存"},
        ],
    )
    application.openapi_version = "3.0.3"
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.state.runtime = Runtime(
        cache=AICaseCache(Path(cache_root) if cache_root is not None else Path(__file__).resolve().parent / ".cache" / "ai-cases"),
        default_doc=Path(default_doc) if default_doc is not None else DEFAULT_DOC,
        default_notes=Path(default_notes) if default_notes is not None else DEFAULT_NOTES,
    )

    @application.exception_handler(HTTPException)
    def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail
        if isinstance(detail, dict) and "code" in detail:
            return JSONResponse(status_code=exc.status_code, content=detail)
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": "HTTP_ERROR", "message": str(detail)},
        )

    @application.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse(url="/docs")

    @application.get(
        "/health",
        tags=["Meta"],
        summary="健康检查",
        operation_id="health",
        response_model=HealthOut,
    )
    def health(request: Request) -> HealthOut:
        runtime = _runtime(request)
        return HealthOut(
            status="ok",
            service="api-test-case-generator",
            version=API_VERSION,
            builtinDocument=runtime.default_doc.exists(),
            builtinNotes=runtime.default_notes.exists(),
        )

    @application.get(
        "/openapi.yaml",
        include_in_schema=False,
        responses={200: {"content": {"application/yaml": {}}}},
    )
    def openapi_yaml() -> Response:
        spec = application.openapi()
        text = yaml.dump(spec, allow_unicode=True, sort_keys=False, default_flow_style=False)
        return Response(content=text, media_type="application/yaml")

    @application.get(
        "/v1/operations",
        tags=["Parse"],
        summary="列出内置文档中的接口",
        operation_id="listOperations",
        response_model=ParseResponse,
        responses={400: {"model": ErrorBody}},
    )
    def list_builtin_operations(request: Request) -> ParseResponse:
        try:
            label, info, ops = run_parse(_runtime(request))
        except SpecError as exc:
            raise _http_error(exc) from exc
        return ParseResponse(docLabel=label, info=DocInfoOut(**info), operations=[OperationOut(**operation_summary(op)) for op in ops])

    @application.post(
        "/v1/parse",
        tags=["Parse"],
        summary="解析 OpenAPI 文档",
        operation_id="parseDocument",
        response_model=ParseResponse,
        responses={400: {"model": ErrorBody}},
    )
    def parse_document(payload: GenerateRequest, request: Request) -> ParseResponse:
        try:
            label, info, ops = run_parse(_runtime(request), document=payload.document or None, notes=payload.notes)
        except SpecError as exc:
            raise _http_error(exc) from exc
        return ParseResponse(docLabel=label, info=DocInfoOut(**info), operations=[OperationOut(**operation_summary(op)) for op in ops])

    @application.post(
        "/v1/generate",
        tags=["Generate"],
        summary="生成本地基础用例",
        operation_id="generateCases",
        response_model=GenerateResponse,
        responses={400: {"model": ErrorBody}, 404: {"model": ErrorBody}},
    )
    def generate(payload: GenerateRequest, request: Request) -> dict[str, Any]:
        try:
            batch = run_generate(
                _runtime(request),
                document=payload.document or None,
                notes=payload.notes,
                include_auth=payload.includeAuth,
                method=payload.method,
                path=payload.path,
                operation_id=payload.operationId,
            )
        except SpecError as exc:
            raise _http_error(exc) from exc
        except OperationNotFound as exc:
            raise _http_error(exc) from exc
        return _serialize_generate(batch)

    @application.post(
        "/v1/enhance",
        tags=["Enhance"],
        summary="AI 增强用例",
        operation_id="enhanceCases",
        description="本地基础用例始终返回。未提供 DeepSeek Key、缓存命中或模型失败时不会变成 5xx。",
        response_model=GenerateResponse,
        responses={400: {"model": ErrorBody}, 404: {"model": ErrorBody}},
    )
    def enhance(
        payload: EnhanceRequest,
        request: Request,
        x_deepseek_api_key: Annotated[str | None, Header(alias="X-DeepSeek-API-Key")] = None,
    ) -> dict[str, Any]:
        api_key = (x_deepseek_api_key or payload.apiKey or "").strip()
        cfg = EnhanceConfig(
            include_auth=payload.includeAuth,
            api_key=api_key,
            model=payload.model,
            base_url=payload.baseUrl,
            direct=payload.direct,
        )
        try:
            batch = run_enhance(
                _runtime(request),
                cfg,
                document=payload.document or None,
                notes=payload.notes,
                method=payload.method,
                path=payload.path,
                operation_id=payload.operationId,
            )
        except SpecError as exc:
            raise _http_error(exc) from exc
        except OperationNotFound as exc:
            raise _http_error(exc) from exc
        return _serialize_generate(batch)

    @application.delete(
        "/v1/cache",
        tags=["Cache"],
        summary="清除 AI 缓存",
        operation_id="clearCache",
        response_model=CacheClearResponse,
    )
    def clear_cache(request: Request) -> CacheClearResponse:
        return CacheClearResponse(removed=_runtime(request).cache.clear())

    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api:app", host="127.0.0.1", port=8000, reload=True)
