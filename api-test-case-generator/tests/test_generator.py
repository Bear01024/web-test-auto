"""生成器与页面冒烟测试（标准库 unittest）。"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from generator.cases import generate_cases
from generator.parser import OpenApiParser, load_document

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DOC = ROOT.parent / "ecommerce-simulation" / "docs" / "openapi.yaml"


class TestParsing(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.doc = load_document(DEFAULT_DOC)
        cls.ops = OpenApiParser(cls.doc).operations()

    def test_operation_count(self) -> None:
        self.assertEqual(len(self.ops), 13)

    def test_refs_resolved(self) -> None:
        for op in self.ops:
            for param in op.parameters:
                self.assertNotIn("$ref", str(param.schema))
            if op.request_body_schema:
                self.assertNotIn("$ref", str(op.request_body_schema))

    def test_allof_merged(self) -> None:
        parser = OpenApiParser(self.doc)
        invoice = parser.deref(self.doc["components"]["schemas"]["Invoice"])
        props = invoice.get("properties", {})
        self.assertIn("id", props)
        self.assertIn("shopName", props)
        for name in ["id", "customer", "items", "shopName", "invoiceNumber", "issuedAt"]:
            self.assertIn(name, invoice.get("required", []))

    def test_parameters_resolved_from_ref(self) -> None:
        products = [op for op in self.ops if op.path == "/products" and op.method == "GET"][0]
        self.assertEqual(products.parameters[0].name, "category")
        self.assertEqual(products.parameters[0].location, "query")
        self.assertIn("men", products.parameters[0].schema.get("enum", []))


class TestGeneration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.doc = load_document(DEFAULT_DOC)
        cls.cases = generate_cases(cls.doc, include_auth=True)
        cls.cases_no_auth = generate_cases(cls.doc, include_auth=False)

    def test_normal_per_operation(self) -> None:
        keys = {(c.method, c.path) for c in self.cases if c.case_type == "正常"}
        self.assertEqual(len(keys), 13)

    def test_auth_toggle(self) -> None:
        auth_on = [c for c in self.cases if c.scenario.startswith("鉴权")]
        self.assertEqual(len(auth_on), 39)  # 13 个操作 × 3 类 token 用例
        auth_off = [c for c in self.cases_no_auth if c.scenario.startswith("鉴权")]
        self.assertEqual(len(auth_off), 0)

    def test_scenario_coverage(self) -> None:
        scenarios = {c.scenario for c in self.cases}
        for expected in [
            "正常", "参数缺失", "参数为空", "格式错误", "类型错误",
            "边界值", "枚举非法", "资源不存在", "鉴权缺失", "鉴权无效", "鉴权过期",
        ]:
            self.assertIn(expected, scenarios)

    def test_category_consistency(self) -> None:
        for case in self.cases:
            if case.case_type == "正常":
                self.assertEqual(case.category, "正常")
                self.assertTrue(case.expected.status.startswith("2"))
            elif case.expected.status.startswith("400"):
                self.assertEqual(case.category, "参数校验异常")
            else:
                self.assertEqual(case.category, "业务资源异常")

    def test_json_serializable(self) -> None:
        payload = [c.to_dict() for c in self.cases]
        text = json.dumps(payload, ensure_ascii=False)
        self.assertTrue(text)
        self.assertEqual(len(json.loads(text)), len(payload))

    def test_unique_ids(self) -> None:
        ids = [c.id for c in self.cases]
        self.assertEqual(len(ids), len(set(ids)))

    def test_missing_required_nested_fields(self) -> None:
        missing = [
            c for c in self.cases
            if c.method == "POST" and c.path == "/orders" and c.scenario == "参数缺失"
        ]
        titles = " ".join(c.title for c in missing)
        self.assertIn("customer.name", titles)
        self.assertIn("customer.address", titles)
        self.assertTrue(all(c.expected.status == "400" for c in missing))

    def test_not_found_expected_404(self) -> None:
        not_found = [c for c in self.cases if c.scenario == "资源不存在"]
        self.assertGreaterEqual(len(not_found), 4)
        self.assertTrue(all(c.expected.status == "404" for c in not_found))


class TestSwagger2Detection(unittest.TestCase):
    def test_swagger2_marker(self) -> None:
        doc = load_document('{"swagger": "2.0", "paths": {}}')
        self.assertNotIn("openapi", doc)


class TestAppSmoke(unittest.TestCase):
    def test_app_runs_headless(self) -> None:
        try:
            from streamlit.testing.v1 import AppTest
        except ImportError:
            self.skipTest("streamlit.testing 不可用，跳过页面冒烟")
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
        app.run()
        self.assertFalse(app.exception, msg=[str(e) for e in app.exception])
        self.assertGreaterEqual(len(app.metric), 4)


if __name__ == "__main__":
    unittest.main()
