"""数据模型：操作与测试用例。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Parameter:
    name: str
    location: str  # path / query / header
    required: bool
    schema: dict[str, Any] = field(default_factory=dict)
    description: str = ""


@dataclass
class Operation:
    path: str
    method: str
    operation_id: str
    tag: str
    summary: str
    description: str
    parameters: list[Parameter] = field(default_factory=list)
    request_body_required: bool = False
    request_body_schema: dict[str, Any] | None = None
    request_body_example: Any = None
    responses: dict[str, dict[str, Any]] = field(default_factory=dict)
    security: list[dict[str, Any]] | None = None


@dataclass
class RequestSpec:
    method: str
    path: str
    query: dict[str, Any] = field(default_factory=dict)
    headers: dict[str, str] = field(default_factory=dict)
    body: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "path": self.path,
            "query": self.query,
            "headers": self.headers,
            "body": self.body,
        }


@dataclass
class Expected:
    status: str
    description: str
    check_points: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "description": self.description,
            "checkPoints": self.check_points,
        }


@dataclass
class TestCase:
    id: str
    operation_id: str
    method: str
    path: str
    tag: str
    title: str
    case_type: str  # 正常 / 异常
    category: str  # 正常 / 参数校验异常 / 业务资源异常
    scenario: str  # 细分类
    request: RequestSpec
    expected: Expected
    description: str = ""
    priority: str = "P2"
    precondition: str = ""
    steps: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "operationId": self.operation_id,
            "method": self.method,
            "path": self.path,
            "tag": self.tag,
            "title": self.title,
            "case_type": self.case_type,
            "category": self.category,
            "scenario": self.scenario,
            "description": self.description,
            "priority": self.priority,
            "precondition": self.precondition,
            "steps": self.steps,
            "request": self.request.to_dict(),
            "expected": self.expected.to_dict(),
        }
