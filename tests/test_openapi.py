import pathlib
import sys
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import build_openapi


class OpenApiFileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.document = build_openapi.build()

    def test_file_is_up_to_date(self) -> None:
        written = yaml.safe_load(build_openapi.OUT.read_text())
        self.assertEqual(
            written, yaml.safe_load(yaml.safe_dump(self.document)), "run: make openapi"
        )

    def test_sections_are_the_providers(self) -> None:
        self.assertEqual(
            [tag["name"] for tag in self.document["tags"]], ["Gateway", "Stripely", "Adyenta"]
        )

    def test_every_operation_belongs_to_one_section(self) -> None:
        for path, item in self.document["paths"].items():
            for method, operation in item.items():
                if method == "servers":
                    continue
                self.assertEqual(len(operation["tags"]), 1, (method, path))

    def test_every_section_has_its_own_server(self) -> None:
        servers = {item["servers"][0]["url"] for item in self.document["paths"].values()}
        self.assertEqual(servers, {"/gateway", "/stripely", "/adyenta"})

    def test_references_resolve(self) -> None:
        text = yaml.safe_dump(self.document)
        for name in set(__import__("re").findall(r"#/components/schemas/(\w+)", text)):
            self.assertIn(name, self.document["components"]["schemas"])
