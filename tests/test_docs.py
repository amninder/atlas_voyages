from __future__ import annotations

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SKIPPED = ("atlas_voyages.migrations",)


def package_modules() -> set[str]:
    names = set()

    for path in (ROOT / "atlas_voyages").rglob("*.py"):
        parts = list(path.relative_to(ROOT).with_suffix("").parts)

        if parts[-1] == "__init__":
            parts.pop()

        name = ".".join(parts)

        if not name.startswith(SKIPPED):
            names.add(name)

    return names


class ApiReferenceTests(unittest.TestCase):
    def listed(self) -> set[str]:
        text = (ROOT / "docs" / "api.rst").read_text()
        return set(re.findall(r"^\.\. automodule:: (\S+)", text, re.MULTILINE))

    def test_every_module_is_documented(self) -> None:
        self.assertEqual(sorted(package_modules() - self.listed()), [])

    def test_no_module_is_listed_that_no_longer_exists(self) -> None:
        self.assertEqual(sorted(self.listed() - package_modules()), [])
