You are working in this Python project (package `api/`, tests in `tests/`, Sphinx docs in `docs/`). Bring the Sphinx documentation fully up to date and make every Python file carry a proper Google-style docstring.

## Goal
`make docs` (root Makefile; it calls `docs/Makefile html`, output in `docs/_build/html`) builds with **zero warnings**, and every module, class, function and method in the project is documented.

## 1. Docstrings (Google style, rendered by sphinx.ext.napoleon)
Cover every `.py` file under `api/` **and** `tests/` (including factories, fixtures, conftest, test classes and test methods) and every `__init__.py` (module docstring at minimum). Check what is missing first, e.g. with `ruff check --select D` or a small `ast` script, then fix all of it.

Rules:
- Module docstring at the top of every file: one summary line, then a short paragraph on purpose.
- Every class: summary line, then `Attributes:` for public attributes/columns/fields (SQLAlchemy models and Pydantic schemas included).
- Every function/method: imperative one-line summary ending in a period, blank line, then only the sections that apply, in this order: `Args:`, `Returns:`, `Yields:`, `Raises:`, `Example:`/`Examples:`, `Note:`.
- Format `Args:` entries as `name (type): description.`; `Returns:` as `type: description.`; `Raises:` as `ExceptionType: when.`
- Do not repeat type hints wrongly: the types in the docstring must match the annotations.
- Use `Example:` blocks with `>>>` only when they are accurate; otherwise skip them.
- Cross-reference with Sphinx roles where helpful (`:class:`, `:func:`, `:mod:`, `:exc:`).
- Test methods and fixtures: one line saying what behaviour is verified or provided.
- Line length 100 (see `ruff.toml`). Do not change any behaviour, names or signatures. Docstrings only.
- Never put real card numbers (PANs), keys, secrets or tokens in docstrings or examples. Use obvious test values only.

## 2. Sphinx configuration (`docs/conf.py`)
Already uses `sphinx.ext.autodoc`, `napoleon` (Google only), `viewcode`, `intersphinx`, theme `sphinx_rtd_theme`. Verify it still works and make sure `sphinx` and `sphinx-rtd-theme` are listed in `requires/dev.txt`. Keep `napoleon_numpy_docstring = False`.

## 3. Doc pages (`docs/index.rst`, `docs/api.rst`)
- Every public module under `api/` must have an `.. automodule::` entry in `docs/api.rst`, grouped by section (constants, models, schemas, labs/core, labs/vault, labs/importer, labs/billing, labs/proxy, ...). Compare the current file list against the existing entries and add anything missing (notably new modules such as `api/constants/billing.py`, `api/labs/billing/`, and any proxy lab code).
- Remove entries for modules that no longer exist.
- `docs/index.rst`: short project overview, toctree linking `api`, and a "Building the docs" section (`make docs`).
- Keep `README.md` consistent with the above.

## 4. Verify
1. Run `make docs` and fix every warning (bad indentation in sections, unresolved references, duplicate object descriptions, missing imports during autodoc).
2. Run `ruff check` and `ruff format --check` on the files you touched.
3. Run the test suite (`pytest`) to confirm nothing broke.
4. Report: files changed, number of docstrings added, and the final `make docs` result.

Do not commit or push; leave changes in the working tree.
