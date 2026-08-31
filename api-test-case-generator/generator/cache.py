"""AI 增强用例的持久缓存与本地/AI 用例合并。"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .models import Expected, RequestSpec, TestCase


def canonical_json(value: Any) -> str:
    """生成稳定的 JSON，用于缓存指纹和用例签名。"""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def content_fingerprint(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def build_ai_cache_key(
    *,
    operation: dict[str, Any],
    rules: str,
    model: str,
    base_url: str,
    include_auth: bool,
    prompt_version: str,
) -> str:
    """构造不含 API Key 的 AI 结果缓存键。"""
    return content_fingerprint(
        {
            "operation": operation,
            "rules": rules,
            "model": model.strip().lower(),
            "base_url": base_url.rstrip("/"),
            "include_auth": include_auth,
            "prompt_version": prompt_version,
        }
    )


def case_from_dict(raw: dict[str, Any]) -> TestCase:
    request_raw = raw.get("request") if isinstance(raw.get("request"), dict) else {}
    expected_raw = raw.get("expected") if isinstance(raw.get("expected"), dict) else {}
    request = RequestSpec(
        method=str(request_raw.get("method") or raw.get("method") or "GET"),
        path=str(request_raw.get("path") or raw.get("path") or "/"),
        query=request_raw.get("query") if isinstance(request_raw.get("query"), dict) else {},
        headers={
            str(k): str(v)
            for k, v in (
                request_raw.get("headers") if isinstance(request_raw.get("headers"), dict) else {}
            ).items()
        },
        body=request_raw.get("body"),
    )
    expected = Expected(
        status=str(expected_raw.get("status") or ""),
        description=str(expected_raw.get("description") or ""),
        check_points=[str(item) for item in (expected_raw.get("checkPoints") or expected_raw.get("check_points") or [])],
    )
    return TestCase(
        id=str(raw.get("id") or ""),
        operation_id=str(raw.get("operationId") or raw.get("operation_id") or ""),
        method=str(raw.get("method") or request.method),
        path=str(raw.get("path") or request.path),
        tag=str(raw.get("tag") or "Default"),
        title=str(raw.get("title") or ""),
        case_type=str(raw.get("case_type") or raw.get("caseType") or "异常"),
        category=str(raw.get("category") or "业务资源异常"),
        scenario=str(raw.get("scenario") or "异常"),
        request=request,
        expected=expected,
        description=str(raw.get("description") or ""),
        priority=str(raw.get("priority") or "P2"),
        precondition=str(raw.get("precondition") or "无"),
        steps=[str(item) for item in (raw.get("steps") or [])],
    )


def case_signature(case: TestCase) -> str:
    """按场景、请求参数和期望状态识别等价用例。"""
    return content_fingerprint(
        {
            "scenario": case.scenario,
            "request": case.request.to_dict(),
            "expected_status": case.expected.status,
        }
    )


def merge_cases(base_cases: list[TestCase], ai_cases: list[TestCase]) -> tuple[list[TestCase], list[TestCase]]:
    """保留全部本地用例，仅追加不重复的 AI 用例，并保证 ID 唯一。"""
    merged = list(base_cases)
    added: list[TestCase] = []
    signatures = {case_signature(case) for case in base_cases}
    used_ids = {case.id for case in base_cases}
    for original in ai_cases:
        signature = case_signature(original)
        if signature in signatures:
            continue
        case = copy.deepcopy(original)
        base_id = case.id or "ai_case"
        candidate = base_id
        suffix = 1
        while candidate in used_ids:
            candidate = f"{base_id}_ai_{suffix:02d}"
            suffix += 1
        case.id = candidate
        used_ids.add(candidate)
        signatures.add(signature)
        merged.append(case)
        added.append(case)
    return merged, added


class AICaseCache:
    """每个缓存键一个 JSON 文件，支持并发生成时的原子写入。"""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        return self.root / f"{key}.json"

    def get(self, key: str) -> list[TestCase] | None:
        path = self._path(key)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            raw_cases = payload.get("cases") if isinstance(payload, dict) else None
            if not isinstance(raw_cases, list):
                return None
            return [case_from_dict(item) for item in raw_cases if isinstance(item, dict)]
        except (OSError, ValueError, TypeError):
            return None

    def put(self, key: str, cases: list[TestCase]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        payload = {"version": 1, "cases": [case.to_dict() for case in cases]}
        fd, temp_name = tempfile.mkstemp(prefix=f"{key}.", suffix=".tmp", dir=self.root)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
            os.replace(temp_name, self._path(key))
        except Exception:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise

    def clear(self) -> int:
        if not self.root.exists():
            return 0
        removed = 0
        for path in self.root.glob("*.json"):
            path.unlink()
            removed += 1
        return removed
