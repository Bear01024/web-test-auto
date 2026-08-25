"""Generated from Postman collection `接口功能测试用例生成器 API`.

The collection is linked to OpenAPI 3.0 spec
`711ad0ac-58df-4d6c-946b-7e6ddf0c5d97`.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal, Mapping, NotRequired, TypedDict, cast

import httpx


JsonObject = dict[str, Any]


class HealthOut(TypedDict):
    status: Literal["ok"]
    service: str
    version: str
    builtinDocument: bool
    builtinNotes: bool


class DocInfoOut(TypedDict):
    title: str
    version: str
    description: str


ParameterOut = TypedDict(
    "ParameterOut",
    {"name": str, "in": str, "required": bool, "type": str},
)


class OperationOut(TypedDict):
    method: str
    path: str
    operationId: str
    tag: str
    summary: str
    description: str
    hasRequestBody: bool
    parameters: list[ParameterOut]


class ParseResponse(TypedDict):
    docLabel: str
    info: DocInfoOut
    operations: list[OperationOut]


class StatsOut(TypedDict):
    operations: int
    total: int
    normal: int
    abnormal: int
    aiAdded: int
    cacheHits: int


class RequestSpecOut(TypedDict):
    method: str
    path: str
    query: NotRequired[JsonObject]
    headers: NotRequired[dict[str, str]]
    body: NotRequired[Any]


class ExpectedOut(TypedDict):
    status: str
    description: NotRequired[str]
    checkPoints: NotRequired[list[str]]


class TestCaseOut(TypedDict):
    id: str
    operationId: str
    method: str
    path: str
    tag: str
    title: str
    case_type: Literal["正常", "异常"]
    category: Literal["正常", "参数校验异常", "业务资源异常"]
    scenario: str
    description: NotRequired[str]
    priority: NotRequired[str]
    precondition: NotRequired[str]
    steps: NotRequired[list[str]]
    request: RequestSpecOut
    expected: ExpectedOut
    source: NotRequired[Literal["rules", "llm", "llm_cache"]]


class GenerateResponse(TypedDict):
    docLabel: str
    source: Literal["rules", "hybrid", "hybrid_cache", "mixed"]
    elapsedMs: float
    stats: StatsOut
    cases: list[TestCaseOut]
    warnings: NotRequired[list[str]]


class CacheClearResponse(TypedDict):
    removed: int


@dataclass(slots=True)
class GenerateRequest:
    document: str = ""
    notes: str | None = None
    includeAuth: bool = True
    method: str | None = None
    path: str | None = None
    operationId: str | None = None

    def to_payload(self) -> JsonObject:
        return _drop_none(asdict(self))


@dataclass(slots=True)
class EnhanceRequest(GenerateRequest):
    apiKey: str = ""
    model: str = "deepseek-v4-flash"
    baseUrl: str = "https://api.deepseek.com"
    direct: bool = False


class ApiError(RuntimeError):
    """An API response outside the successful 2xx range."""

    def __init__(self, response: httpx.Response) -> None:
        self.status_code = response.status_code
        try:
            self.body: Any = response.json()
        except ValueError:
            self.body = response.text
        super().__init__(f"API returned HTTP {self.status_code}: {self.body}")


class ApiTestCaseGeneratorClient:
    """Synchronous client for all six operations in the Postman collection."""

    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        *,
        timeout: float = 60.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            headers={"Accept": "application/json"},
        )

    def __enter__(self) -> ApiTestCaseGeneratorClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def health(self) -> HealthOut:
        return cast(HealthOut, self._request("GET", "/health"))

    def list_operations(self) -> ParseResponse:
        return cast(ParseResponse, self._request("GET", "/v1/operations"))

    def parse_document(
        self, request: GenerateRequest | Mapping[str, Any] | None = None
    ) -> ParseResponse:
        return cast(
            ParseResponse,
            self._request("POST", "/v1/parse", json=_payload(request)),
        )

    def generate_cases(
        self, request: GenerateRequest | Mapping[str, Any] | None = None
    ) -> GenerateResponse:
        return cast(
            GenerateResponse,
            self._request("POST", "/v1/generate", json=_payload(request)),
        )

    def enhance_cases(
        self,
        request: EnhanceRequest | Mapping[str, Any] | None = None,
        *,
        deepseek_api_key: str | None = None,
    ) -> GenerateResponse:
        headers = (
            {"X-DeepSeek-API-Key": deepseek_api_key}
            if deepseek_api_key
            else None
        )
        return cast(
            GenerateResponse,
            self._request(
                "POST",
                "/v1/enhance",
                json=_payload(request),
                headers=headers,
            ),
        )

    def clear_cache(self) -> CacheClearResponse:
        return cast(CacheClearResponse, self._request("DELETE", "/v1/cache"))

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self._client.request(method, path, **kwargs)
        if not response.is_success:
            raise ApiError(response)
        if not response.content:
            return None
        return response.json()


def _payload(
    request: GenerateRequest | EnhanceRequest | Mapping[str, Any] | None,
) -> JsonObject:
    if request is None:
        return {}
    if isinstance(request, (GenerateRequest, EnhanceRequest)):
        return request.to_payload()
    return dict(request)


def _drop_none(data: Mapping[str, Any]) -> JsonObject:
    return {key: value for key, value in data.items() if value is not None}
