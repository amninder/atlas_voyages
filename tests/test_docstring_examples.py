from __future__ import annotations

import doctest
import importlib
import pathlib
import pkgutil
import unittest

import atlas_voyages
from atlas_voyages.playground import start

FLAGS = doctest.ELLIPSIS | doctest.NORMALIZE_WHITESPACE | doctest.IGNORE_EXCEPTION_DETAIL
SKIPPED = ("atlas_voyages.migrations",)
DOCS = pathlib.Path(__file__).resolve().parents[1] / "docs"


def modules() -> list[object]:
    found = [atlas_voyages]

    for info in pkgutil.walk_packages(atlas_voyages.__path__, "atlas_voyages."):
        if not info.name.startswith(SKIPPED):
            found.append(importlib.import_module(info.name))

    return found


class DocstringExampleTests(unittest.TestCase):
    def test_examples(self) -> None:
        finder = doctest.DocTestFinder(exclude_empty=True)
        ran = 0

        for module in modules():
            for test in finder.find(module, module.__name__, globs={}):
                if not test.examples:
                    continue

                with self.subTest(docstring=test.name):
                    playground = start()
                    self.addCleanup(playground.stop)
                    test.globs.update(playground.namespace())
                    output: list[str] = []
                    runner = doctest.DocTestRunner(optionflags=FLAGS, verbose=False)
                    runner.run(test, out=output.append, clear_globs=False)

                    self.assertEqual(runner.failures, 0, "".join(output))
                    ran += 1

        self.assertGreater(ran, 0)


class DocPageExampleTests(unittest.TestCase):
    def test_ipython_page(self) -> None:
        playground = start()
        self.addCleanup(playground.stop)
        text = (DOCS / "ipython.rst").read_text()
        test = doctest.DocTestParser().get_doctest(text, playground.namespace(), "ipython.rst", "ipython.rst", 0)
        output: list[str] = []
        runner = doctest.DocTestRunner(optionflags=FLAGS, verbose=False)
        runner.run(test, out=output.append)

        self.assertEqual(runner.failures, 0, "".join(output))
        self.assertGreater(len(test.examples), 20)
