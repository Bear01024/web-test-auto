"""OpenAPI 3.x 文档解析：加载、引用解析、操作提取。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from .models import Operation, Parameter


def load_document(source: str | Path | bytes | dict[str, Any]) -> dict[str, Any]:
    """从路径、字符串、字节或字典加载 OpenAPI 文档（JSON 或 YAML）。"""
    if isinstance(source, dict):
        return source
    if isinstance(source, (str, Path)):
        path = Path(source)
        text = path.read_text(encoding="utf-8") if path.exists() else str(source)
    else:
        text = source.decode("utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        doc = yaml.safe_load(text)
        if not isinstance(doc, dict):
            raise ValueError("文档内容不是有效的 OpenAPI 对象")
        return doc


class OpenApiParser:
    def __init__(self, doc: dict[str, Any]) -> None:
        self.doc = doc

    @staticmethod
    def _merge_schemas(base: dict[str, Any], add: dict[str, Any]) -> None:
        for key, value in add.items():
            if key == "properties" and isinstance(value, dict):
                props = base.setdefault("properties", {})
                if not isinstance(props, dict):
                    props = {}
                    base["properties"] = props
                props.update(value)
            elif key == "required" and isinstance(value, list):
                base["required"] = list(dict.fromkeys(base.get("required", []) + value))
            else:
                base[key] = value

    def deref(self, node: Any, _stack: tuple[str, ...] = ()) -> Any:
        """递归解析本地 $ref，并合并 allOf。"""
        if isinstance(node, dict):
            out: dict[str, Any] = {}
            for key, value in node.items():
                if key == "allOf" and isinstance(value, list):
                    for sub in value:
                        sub_deref = self.deref(sub, _stack)
                        if isinstance(sub_deref, dict):
                            self._merge_schemas(out, sub_deref)
                elif key == "$ref" and isinstance(value, str) and value.startswith("#/"):
                    if value in _stack:
                        out[key] = value
                        continue
                    target = self._resolve_ref(value)
                    merged: dict[str, Any] = {}
                    self._merge_schemas(merged, target)
                    self._merge_schemas(
                        merged,
                        self.deref({k: v for k, v in node.items() if k != "$ref"}, _stack + (value,)),
                    )
                    return self.deref(merged, _stack + (value,))
                else:
                    self._merge_schemas(out, {key: self.deref(value, _stack)})
            return out
        if isinstance(node, list):
            return [self.deref(item, _stack) for item in node]
        return node

    def _resolve_ref(self, ref: str) -> Any:
        node: Any = self.doc
        for part in ref.lstrip("#/").split("/"):
            if isinstance(node, dict):
                node = node.get(part)
            else:
                return {}
            if node is None:
                return {}
        return node

    def operations(self) -> list[Operation]:
        ops: list[Operation] = []
        for path, path_item in self.doc.get("paths", {}).items():
            if not isinstance(path_item, dict):
                continue
            for method in ("get", "post", "put", "patch", "delete", "head", "options"):
                raw = path_item.get(method)
                if not isinstance(raw, dict):
                    continue
                ops.append(self._parse_operation(path, method.upper(), raw))
        return ops

    def _parse_operation(self, path: str, method: str, raw: dict[str, Any]) -> Operation:
        tags = raw.get("tags") or []
        tag = str(tags[0]) if tags else "未分类"
        security = raw.get("security", self.doc.get("security"))
        parameters = [self._parse_parameter(p) for p in raw.get("parameters", [])]

        body_required = False
        body_schema: dict[str, Any] | None = None
        body_example: Any = None
        body = raw.get("requestBody")
        if isinstance(body, dict):
            body_required = bool(body.get("required", False))
            content = body.get("content", {})
            media = content.get("application/json")
            if not isinstance(media, dict) and isinstance(content, dict):
                media = next(iter(content.values()), None)
            if isinstance(media, dict):
                schema = media.get("schema")
                if isinstance(schema, dict):
                    body_schema = self.deref(schema)
                body_example = self._first_example(media)

        responses: dict[str, dict[str, Any]] = {}
        for code, resp in raw.get("responses", {}).items():
            if isinstance(resp, dict):
                responses[str(code)] = {"description": str(resp.get("description", ""))}

        return Operation(
            path=path,
            method=method,
            operation_id=str(raw.get("operationId", f"{method}_{path}")),
            tag=tag,
            summary=str(raw.get("summary", "")),
            description=str(raw.get("description", "")),
            parameters=parameters,
            request_body_required=body_required,
            request_body_schema=body_schema,
            request_body_example=body_example,
            responses=responses,
            security=security,
        )

    def _parse_parameter(self, p: Any) -> Parameter:
        if not isinstance(p, dict):
            return Parameter(name="?", location="query", required=False)
        if "$ref" in p and isinstance(p["$ref"], str) and p["$ref"].startswith("#/"):
            p = self.deref(p)
        schema = p.get("schema", {})
        if isinstance(schema, dict):
            schema = self.deref(schema)
        return Parameter(
            name=str(p.get("name", "?")),
            location=str(p.get("in", "query")),
            required=bool(p.get("required", False)),
            schema=schema if isinstance(schema, dict) else {},
            description=str(p.get("description", "")),
        )

    def _first_example(self, media: dict[str, Any]) -> Any:
        examples = media.get("examples")
        if isinstance(examples, dict):
            for ex in examples.values():
                if not isinstance(ex, dict):
                    continue
                if "$ref" in ex and isinstance(ex["$ref"], str):
                    ex = self._resolve_ref(ex["$ref"])
                if isinstance(ex, dict) and "value" in ex:
                    return ex["value"]
        if "example" in media:
            return media["example"]
        schema = media.get("schema")
        if isinstance(schema, dict):
            schema = self.deref(schema)
            if "example" in schema:
                return schema["example"]
        return None
