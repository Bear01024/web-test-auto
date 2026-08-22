"""按 schema 生成合法值 / 非法值。"""
from __future__ import annotations

from typing import Any


def valid_value(schema: dict[str, Any]) -> Any:
    """根据 schema 生成一个合法值。"""
    if not isinstance(schema, dict):
        return None
    if "example" in schema:
        return schema["example"]
    if "default" in schema:
        return schema["default"]
    enum = schema.get("enum")
    if isinstance(enum, list) and enum:
        return enum[0]
    schema_type = schema.get("type")
    if schema_type == "string":
        fmt = schema.get("format")
        if fmt == "email":
            return "user@example.com"
        if fmt == "date-time":
            return "2026-08-22T05:49:00.000Z"
        if "pattern" in schema:
            return _value_for_pattern(schema["pattern"])
        min_length = schema.get("minLength", 0) or 0
        return "abc" if min_length <= 3 else "a" * min_length
    if schema_type == "integer":
        minimum = schema.get("minimum")
        if isinstance(minimum, (int, float)):
            return max(int(minimum), 0) if int(minimum) >= 0 else 1
        return 1
    if schema_type == "number":
        minimum = schema.get("minimum")
        if isinstance(minimum, (int, float)):
            return minimum
        return 0
    if schema_type == "boolean":
        return True
    if schema_type == "array":
        items = schema.get("items")
        return [valid_value(items) if isinstance(items, dict) else None]
    if schema_type == "object":
        out: dict[str, Any] = {}
        props = schema.get("properties", {}) or {}
        for name in schema.get("required", []) or []:
            if name in props and isinstance(props[name], dict):
                out[name] = valid_value(props[name])
        for name, prop in props.items():
            if name not in out and isinstance(prop, dict) and "example" in prop:
                out[name] = prop["example"]
        return out
    return None


def _value_for_pattern(pattern: str) -> str:
    if pattern == "^ORD[0-9]+$":
        return "ORD1724300000000"
    return "valid_value"


def empty_string_value() -> str:
    return ""


def invalid_format_value(schema: dict[str, Any]) -> Any:
    fmt = schema.get("format")
    if fmt == "email":
        return "not-an-email"
    if fmt == "date-time":
        return "not-a-date"
    if "pattern" in schema and schema["pattern"] == "^ORD[0-9]+$":
        return "ORD-invalid"
    return ""


def type_mismatch_value(schema: dict[str, Any]) -> Any:
    schema_type = schema.get("type")
    if schema_type in ("integer", "number"):
        return "abc"
    if schema_type == "boolean":
        return "not-bool"
    if schema_type == "string":
        return 123
    if schema_type == "array":
        return "not-array"
    if schema_type == "object":
        return "not-object"
    return None


def boundary_low_value(schema: dict[str, Any]) -> Any:
    schema_type = schema.get("type")
    minimum = schema.get("minimum")
    if schema_type == "integer" and isinstance(minimum, (int, float)):
        return int(minimum) - 1
    if schema_type == "number" and isinstance(minimum, (int, float)):
        return minimum - 1
    if schema_type == "integer":
        return 0
    return None


def invalid_enum_value(schema: dict[str, Any]) -> Any:
    schema_type = schema.get("type")
    if schema_type == "integer":
        return 999999
    if schema_type == "number":
        return 999999.0
    return "bogus_value"


def not_found_value(schema: dict[str, Any]) -> Any:
    schema_type = schema.get("type")
    if schema_type == "integer":
        return 999999
    if schema.get("pattern") == "^ORD[0-9]+$":
        return "ORD9999999999999"
    return "NOT_EXIST"
