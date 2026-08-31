"""用例生成引擎：根据解析后的操作生成正常与异常功能测试用例。"""
from __future__ import annotations

import copy
import re
from typing import Any, Iterator

from .models import Expected, Operation, RequestSpec, TestCase
from .parser import OpenApiParser
from .values import (
    boundary_low_value,
    empty_string_value,
    invalid_enum_value,
    invalid_format_value,
    not_found_value,
    type_mismatch_value,
    valid_value,
)

SCENARIO_NORMAL = "正常"


def generate_cases(doc: dict[str, Any], include_auth: bool = True) -> list[TestCase]:
    """从已解析的 OpenAPI 文档生成全部测试用例。"""
    parser = OpenApiParser(doc)
    cases: list[TestCase] = []
    for op in parser.operations():
        cases.extend(generate_operation_cases(op, include_auth))
    return cases


def generate_operation_cases(op: Operation, include_auth: bool = True) -> list[TestCase]:
    """为单个操作生成测试用例（内置规则引擎，离线兜底 / LLM 失败回退时使用）。"""
    return _OperationCaseGenerator(op, include_auth).generate()


def _sanitize(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")


class _OperationCaseGenerator:
    def __init__(self, op: Operation, include_auth: bool) -> None:
        self.op = op
        self.include_auth = include_auth
        self._seq = 0

    def generate(self) -> list[TestCase]:
        cases: list[TestCase] = []
        cases.extend(self._normal_case())
        cases.extend(self._missing_required_cases())
        cases.extend(self._empty_body_case())
        cases.extend(self._empty_string_cases())
        cases.extend(self._format_cases())
        cases.extend(self._type_cases())
        cases.extend(self._boundary_cases())
        cases.extend(self._enum_cases())
        cases.extend(self._not_found_cases())
        if self.include_auth:
            cases.extend(self._auth_cases())
        return cases

    # ---------- 基础工具 ----------

    def _next_id(self, scenario: str) -> str:
        self._seq += 1
        return f"{self.op.method}_{_sanitize(self.op.path)}_{_sanitize(scenario)}_{self._seq:02d}"

    def _valid_path_params(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for p in self.op.parameters:
            if p.location == "path":
                out[p.name] = valid_value(p.schema) if p.schema else 1
        return out

    def _valid_query_params(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for p in self.op.parameters:
            if p.location == "query" and (p.required or "example" in p.schema):
                out[p.name] = valid_value(p.schema)
        return out

    def _valid_body(self) -> Any:
        if self.op.request_body_example is not None:
            return copy.deepcopy(self.op.request_body_example)
        if self.op.request_body_schema:
            return valid_value(self.op.request_body_schema)
        return None

    def _headers(self, body: Any, auth: str | None) -> dict[str, str]:
        headers: dict[str, str] = {}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if auth:
            headers["Authorization"] = auth
        return headers

    def _path(self, path_params: dict[str, Any]) -> str:
        path = self.op.path
        for name, value in path_params.items():
            path = path.replace("{" + name + "}", str(value))
        return path

    def _request(self, body: Any, query: dict[str, Any] | None = None,
                 path_params: dict[str, Any] | None = None, auth: str | None = None) -> RequestSpec:
        if path_params is None:
            path_params = self._valid_path_params()
        if query is None:
            query = self._valid_query_params()
        return RequestSpec(
            method=self.op.method,
            path=self._path(path_params),
            query=query,
            headers=self._headers(body, auth),
            body=body,
        )

    def _success_status(self) -> str:
        codes = [code for code in self.op.responses if code.startswith("2")]
        if not codes:
            return "2xx"
        if "200" in codes:
            return "200"
        return min(codes, key=lambda c: int(c))

    def _make(self, scenario: str, title: str, request: RequestSpec, expected_status: str,
              description: str, check_points: list[str], category: str | None = None) -> TestCase:
        if category is None:
            category = self._category_for(expected_status)
        return TestCase(
            id=self._next_id(scenario),
            operation_id=self.op.operation_id,
            method=self.op.method,
            path=self.op.path,
            tag=self.op.tag,
            title=title,
            case_type="正常" if scenario == SCENARIO_NORMAL else "异常",
            category=category,
            scenario=scenario,
            description=description,
            priority="P1" if scenario == SCENARIO_NORMAL else ("P2" if category == "业务资源异常" else "P3"),
            precondition="无",
            steps=[f"1 发送请求 {request.method} {request.path}", "2 查看响应状态码", "3 校验响应体与业务断言"],
            request=request,
            expected=Expected(status=expected_status, description=description, check_points=check_points),
        )

    @staticmethod
    def _category_for(status: str) -> str:
        if status.startswith("2"):
            return "正常"
        if status.startswith("400"):
            return "参数校验异常"
        return "业务资源异常"

    @staticmethod
    def _validation_points(field: str | None = None) -> list[str]:
        points = ["响应 400", "code=VALIDATION_ERROR"]
        if field:
            points.append(f"details 包含 {field}")
        return points

    @staticmethod
    def _set_at_path(body: dict[str, Any], path: str, value: Any) -> None:
        parts = path.split(".")
        node = body
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        if isinstance(node, dict):
            node[parts[-1]] = value

    @staticmethod
    def _delete_at_path(body: dict[str, Any], path: str) -> None:
        parts = path.split(".")
        node = body
        for part in parts[:-1]:
            node = node.get(part, {})
            if not isinstance(node, dict):
                return
        if isinstance(node, dict):
            node.pop(parts[-1], None)

    def _required_field_paths(self, schema: dict[str, Any] | None, prefix: str = "") -> list[str]:
        paths: list[str] = []
        if not isinstance(schema, dict) or schema.get("type") != "object":
            return paths
        props = schema.get("properties", {}) or {}
        for name in schema.get("required", []) or []:
            if name not in props:
                continue
            path = f"{prefix}{name}"
            paths.append(path)
            child = props[name]
            if isinstance(child, dict) and child.get("type") == "object":
                paths.extend(self._required_field_paths(child, prefix=f"{path}."))
        return paths

    def _scalar_body_fields(self, schema: dict[str, Any] | None = None,
                            prefix: str = "", depth: int = 0) -> Iterator[tuple[str, dict[str, Any]]]:
        if schema is None:
            schema = self.op.request_body_schema
        if depth > 2 or not isinstance(schema, dict):
            return
        if schema.get("type") == "object":
            for name, prop in (schema.get("properties", {}) or {}).items():
                if isinstance(prop, dict) and prop.get("type") == "object":
                    yield from self._scalar_body_fields(prop, f"{prefix}{name}.", depth + 1)
                else:
                    yield f"{prefix}{name}", prop
        else:
            yield prefix, schema

    # ---------- 用例生成 ----------

    def _normal_case(self) -> list[TestCase]:
        body = self._valid_body()
        request = self._request(body)
        status = self._success_status()
        resp_desc = self.op.responses.get(status, {}).get("description", "")
        title = f"正常：{self.op.summary or self.op.operation_id}"
        description = f"正常场景：{self.op.summary or self.op.operation_id}"
        points = [f"响应 {status}"]
        if resp_desc:
            points.append(f"响应体符合文档定义（{resp_desc}）")
        else:
            points.append("响应体符合文档定义")
        return [self._make(SCENARIO_NORMAL, title, request, status, description, points)]

    def _missing_required_cases(self) -> list[TestCase]:
        cases: list[TestCase] = []
        for p in self.op.parameters:
            if p.required and p.location == "query":
                query = self._valid_query_params()
                query.pop(p.name, None)
                request = self._request(self._valid_body(), query=query)
                cases.append(self._make(
                    "参数缺失", f"异常-参数缺失：必填 query 参数 {p.name} 缺失", request, "400",
                    f"缺少必填查询参数 {p.name}", self._validation_points(p.name)))
        schema = self.op.request_body_schema
        if schema:
            for path in self._required_field_paths(schema):
                body = self._valid_body()
                if not isinstance(body, dict):
                    continue
                self._delete_at_path(body, path)
                request = self._request(body)
                cases.append(self._make(
                    "参数缺失", f"异常-参数缺失：{path} 缺失", request, "400",
                    f"必填字段缺失：{path}", self._validation_points(path)))
        return cases

    def _empty_body_case(self) -> list[TestCase]:
        if not self.op.request_body_required:
            return []
        request = RequestSpec(
            method=self.op.method,
            path=self._path(self._valid_path_params()),
            query=self._valid_query_params(),
            headers={"Content-Type": "application/json"},
            body={},
        )
        return [self._make(
            "参数为空", "异常-参数为空：请求体为空 {}", request, "400",
            "必填请求体传空对象", ["响应 400", "code=VALIDATION_ERROR"])]

    def _empty_string_cases(self) -> list[TestCase]:
        cases: list[TestCase] = []
        for field, schema in self._scalar_body_fields():
            if schema.get("type") == "string" and (schema.get("minLength") or 0) >= 1:
                body = self._valid_body()
                if not isinstance(body, dict):
                    continue
                self._set_at_path(body, field, empty_string_value())
                request = self._request(body)
                cases.append(self._make(
                    "参数为空", f"异常-参数为空：{field} 为空字符串", request, "400",
                    f"字符串字段 {field} 置空", self._validation_points(field)))
        return cases

    def _format_cases(self) -> list[TestCase]:
        cases: list[TestCase] = []
        for field, schema in self._scalar_body_fields():
            if schema.get("format") in ("email", "date-time") or "pattern" in schema:
                body = self._valid_body()
                if not isinstance(body, dict):
                    continue
                self._set_at_path(body, field, invalid_format_value(schema))
                request = self._request(body)
                cases.append(self._make(
                    "格式错误", f"异常-格式错误：{field} 格式非法", request, "400",
                    f"{field} 违反格式约束", self._validation_points(field)))
        for p in self.op.parameters:
            if "pattern" not in p.schema:
                continue
            value = invalid_format_value(p.schema)
            if p.location == "path":
                path_params = self._valid_path_params()
                path_params[p.name] = value
                request = self._request(self._valid_body(), path_params=path_params)
                cases.append(self._make(
                    "格式错误", f"异常-格式错误：path 参数 {p.name} 格式非法", request, "404",
                    f"{p.name} 违反 pattern 约束，资源无法匹配", ["响应 404", "code 为 *_NOT_FOUND"]))
            elif p.location == "query":
                query = self._valid_query_params()
                query[p.name] = value
                request = self._request(self._valid_body(), query=query)
                cases.append(self._make(
                    "格式错误", f"异常-格式错误：query 参数 {p.name} 格式非法", request, "400",
                    f"{p.name} 违反格式约束", self._validation_points(p.name)))
        return cases

    def _type_cases(self) -> list[TestCase]:
        cases: list[TestCase] = []
        scalar_types = ("string", "integer", "number", "boolean")
        for field, schema in self._scalar_body_fields():
            if schema.get("type") in scalar_types:
                body = self._valid_body()
                if not isinstance(body, dict):
                    continue
                self._set_at_path(body, field, type_mismatch_value(schema))
                request = self._request(body)
                cases.append(self._make(
                    "类型错误", f"异常-类型错误：{field} 类型错误", request, "400",
                    f"{field} 使用错误类型", self._validation_points(field)))
        for p in self.op.parameters:
            if p.schema.get("type") not in scalar_types:
                continue
            value = type_mismatch_value(p.schema)
            if p.location == "path":
                path_params = self._valid_path_params()
                path_params[p.name] = value
                request = self._request(self._valid_body(), path_params=path_params)
            elif p.location == "query":
                query = self._valid_query_params()
                query[p.name] = value
                request = self._request(self._valid_body(), query=query)
            else:
                continue
            cases.append(self._make(
                "类型错误", f"异常-类型错误：参数 {p.name} 类型错误", request, "400",
                f"{p.name} 使用错误类型", self._validation_points(p.name)))
        return cases

    def _boundary_cases(self) -> list[TestCase]:
        cases: list[TestCase] = []
        for field, schema in self._scalar_body_fields():
            if schema.get("type") in ("integer", "number") and "minimum" in schema:
                body = self._valid_body()
                if not isinstance(body, dict):
                    continue
                value = boundary_low_value(schema)
                self._set_at_path(body, field, value)
                request = self._request(body)
                cases.append(self._make(
                    "边界值", f"异常-边界值：{field}={value} 低于最小值", request, "400",
                    f"{field} 取值 {value} 低于 minimum {schema['minimum']}",
                    self._validation_points(field)))
        for p in self.op.parameters:
            if p.schema.get("type") in ("integer", "number") and "minimum" in p.schema:
                value = boundary_low_value(p.schema)
                if p.location == "path":
                    path_params = self._valid_path_params()
                    path_params[p.name] = value
                    request = self._request(self._valid_body(), path_params=path_params)
                elif p.location == "query":
                    query = self._valid_query_params()
                    query[p.name] = value
                    request = self._request(self._valid_body(), query=query)
                else:
                    continue
                cases.append(self._make(
                    "边界值", f"异常-边界值：{p.name}={value} 低于最小值", request, "400",
                    f"{p.name} 取值 {value} 低于 minimum {p.schema['minimum']}",
                    self._validation_points(p.name)))
        return cases

    def _enum_cases(self) -> list[TestCase]:
        cases: list[TestCase] = []
        for field, schema in self._scalar_body_fields():
            if not schema.get("enum"):
                continue
            body = self._valid_body()
            if not isinstance(body, dict):
                continue
            value = invalid_enum_value(schema)
            self._set_at_path(body, field, value)
            request = self._request(body)
            cases.append(self._make(
                "枚举非法", f"异常-枚举非法：{field}={value} 不在枚举内", request, "400",
                f"{field} 取值 {value} 不在枚举 {schema['enum']} 中",
                self._validation_points(field)))
        for p in self.op.parameters:
            if not p.schema.get("enum"):
                continue
            value = invalid_enum_value(p.schema)
            if p.location == "query":
                query = self._valid_query_params()
                query[p.name] = value
                request = self._request(self._valid_body(), query=query)
            elif p.location == "path":
                path_params = self._valid_path_params()
                path_params[p.name] = value
                request = self._request(self._valid_body(), path_params=path_params)
            else:
                continue
            cases.append(self._make(
                "枚举非法", f"异常-枚举非法：{p.name}={value} 不在枚举内", request, "400",
                f"{p.name} 取值 {value} 不在枚举 {p.schema['enum']} 中",
                self._validation_points(p.name)))
        return cases

    def _not_found_cases(self) -> list[TestCase]:
        if "404" not in self.op.responses:
            return []
        cases: list[TestCase] = []
        for p in self.op.parameters:
            if p.location != "path":
                continue
            path_params = self._valid_path_params()
            value = not_found_value(p.schema)
            path_params[p.name] = value
            request = self._request(self._valid_body(), path_params=path_params)
            cases.append(self._make(
                "资源不存在", f"异常-资源不存在：{p.name}={value}", request, "404",
                f"资源不存在（{p.name}={value}）", ["响应 404", "code 为 *_NOT_FOUND"]))
        return cases

    def _auth_cases(self) -> list[TestCase]:
        declared = bool(self.op.security)
        note = ("文档未声明鉴权（本项目 openapi.yaml 无 security），期望状态为通用约定"
                if not declared else "按文档声明的 security scheme 校验")
        specs = [
            ("鉴权缺失", None, "未携带 Authorization 头", "token 缺失"),
            ("鉴权无效", "Bearer invalid-token", "Authorization 携带无效 token", "token 无效"),
            ("鉴权过期", "Bearer expired-token", "Authorization 携带过期 token", "token 过期"),
        ]
        cases: list[TestCase] = []
        for scenario, auth, why, short in specs:
            body = self._valid_body()
            request = self._request(body, auth=auth)
            cases.append(self._make(
                scenario, f"异常-鉴权：{short}（{why}）", request, "401",
                f"鉴权校验失败：{why}；{note}",
                ["响应 401 或 403", "返回未授权/禁止错误"]))
        return cases
