"""HTTP API / Swagger 契约测试。"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from generator.cases import generate_cases
from generator.parser import OpenApiParser, load_document

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DOC = ROOT.parent / "ecommerce-simulation" / "docs" / "openapi.yaml"


def _client(cache_dir: str):
    from fastapi.testclient import TestClient

    from api import create_app

    app = create_app(cache_root=Path(cache_dir))
    return TestClient(app)


class TestApi(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.client = _client(self.tmp.name)

    def tearDown(self) -> None:
        self.client.close()
        self.tmp.cleanup()

    def test_health(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "ok")
        self.assertTrue(body["builtinDocument"])
        self.assertTrue(body["builtinNotes"])

    def test_root_redirects_to_docs(self) -> None:
        response = self.client.get("/", follow_redirects=False)
        self.assertIn(response.status_code, (307, 302))
        self.assertEqual(response.headers["location"], "/docs")

    def test_swagger_ui_and_openapi_json(self) -> None:
        docs = self.client.get("/docs")
        self.assertEqual(docs.status_code, 200)
        self.assertIn("swagger", docs.text.lower())
        spec = self.client.get("/openapi.json").json()
        self.assertEqual(spec["openapi"], "3.0.3")
        for path in ("/health", "/v1/operations", "/v1/parse", "/v1/generate", "/v1/enhance", "/v1/cache"):
            self.assertIn(path, spec["paths"], path)
        self.assertNotIn("/openapi.yaml", spec["paths"])

    def test_list_builtin_operations(self) -> None:
        response = self.client.get("/v1/operations")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(len(body["operations"]), 13)
        self.assertTrue(body["info"]["title"])
        methods = {(item["method"], item["path"]) for item in body["operations"]}
        self.assertIn(("POST", "/orders"), methods)
        orders = next(item for item in body["operations"] if item["path"] == "/orders" and item["method"] == "POST")
        self.assertTrue(orders["hasRequestBody"])
        self.assertEqual(orders["operationId"], "placeOrder")

    def test_generate_builtin_all(self) -> None:
        response = self.client.post("/v1/generate", json={"includeAuth": True})
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["source"], "rules")
        self.assertEqual(body["stats"]["operations"], 13)
        self.assertGreater(body["stats"]["total"], 13)
        self.assertEqual(body["stats"]["normal"], 13)
        self.assertTrue(all(case["source"] == "rules" for case in body["cases"]))
        self.assertLess(body["elapsedMs"], 2000)

    def test_generate_single_operation(self) -> None:
        response = self.client.post(
            "/v1/generate",
            json={"includeAuth": False, "method": "POST", "path": "/orders"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["stats"]["operations"], 1)
        self.assertTrue(all(case["method"] == "POST" and case["path"] == "/orders" for case in body["cases"]))
        self.assertFalse(any(case["scenario"].startswith("鉴权") for case in body["cases"]))
        self.assertTrue(any(case["expected"]["status"] == "400" for case in body["cases"]))

    def test_generate_by_operation_id(self) -> None:
        response = self.client.post("/v1/generate", json={"operationId": "listProducts", "includeAuth": False})
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["stats"]["operations"], 1)
        self.assertEqual(body["cases"][0]["operationId"], "listProducts")

    def test_generate_unknown_operation_404(self) -> None:
        response = self.client.post("/v1/generate", json={"method": "GET", "path": "/missing"})
        self.assertEqual(response.status_code, 404)
        body = response.json()
        self.assertEqual(body["code"], "OPERATION_NOT_FOUND")

    def test_generate_method_without_path_400(self) -> None:
        response = self.client.post("/v1/generate", json={"method": "POST"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "INVALID_DOCUMENT")

    def test_parse_invalid_document(self) -> None:
        response = self.client.post("/v1/parse", json={"document": "not: [valid"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "INVALID_DOCUMENT")

    def test_parse_swagger_2_rejected(self) -> None:
        response = self.client.post("/v1/parse", json={"document": "swagger: '2.0'\ninfo:\n  title: old\n  version: '1'\npaths: {}\n"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("Swagger 2.0", response.json()["message"])

    def test_parse_custom_yaml(self) -> None:
        spec = """
openapi: 3.0.3
info:
  title: Demo
  version: "1.0"
paths:
  /ping:
    get:
      operationId: ping
      responses:
        "200":
          description: ok
"""
        response = self.client.post("/v1/parse", json={"document": spec})
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["info"]["title"], "Demo")
        self.assertEqual(body["operations"][0]["path"], "/ping")

    def test_enhance_without_key_keeps_local_cases(self) -> None:
        response = self.client.post(
            "/v1/enhance",
            json={"includeAuth": False, "method": "GET", "path": "/products"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["source"], "rules")
        self.assertGreater(body["stats"]["total"], 0)
        self.assertTrue(body["warnings"])
        self.assertIn("API Key", body["warnings"][0])

    def test_clear_cache(self) -> None:
        response = self.client.delete("/v1/cache")
        self.assertEqual(response.status_code, 200)
        self.assertIn("removed", response.json())

    def test_static_openapi_yaml_matches_live_paths(self) -> None:
        yaml_path = ROOT / "docs" / "openapi.yaml"
        self.assertTrue(yaml_path.exists(), yaml_path)
        spec = load_document(yaml_path)
        live = self.client.get("/openapi.json").json()
        self.assertEqual(set(spec["paths"]), set(live["paths"]))
        self.assertTrue(str(spec.get("openapi", "")).startswith("3."))
        self.assertNotIn("/openapi.yaml", spec["paths"])

    def test_self_spec_can_generate_cases(self) -> None:
        spec = load_document(ROOT / "docs" / "openapi.yaml")
        ops = OpenApiParser(spec).operations()
        self.assertGreaterEqual(len(ops), 5)
        cases = generate_cases(spec, include_auth=False)
        self.assertTrue(any(case.case_type == "正常" for case in cases))
        methods_paths = {(op.method, op.path) for op in ops}
        self.assertIn(("POST", "/v1/generate"), methods_paths)


if __name__ == "__main__":
    unittest.main()
