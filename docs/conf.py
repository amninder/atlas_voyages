"""Sphinx configuration for the Atlas Voyages payment gateway docs."""

import os
import sys

sys.path.insert(0, os.path.abspath(".."))

# Import every module before autodoc starts. Autodoc reads the annotations of the SQLAlchemy base
# class while documenting the first models, and on Python 3.14+ (lazy annotations) that makes
# SQLAlchemy fail on models defined afterwards. Importing first defines every model while the base
# class is untouched. The Alembic scripts are skipped, because importing them runs a migration.
import importlib
import pkgutil

import atlas_voyages

for _info in pkgutil.walk_packages(atlas_voyages.__path__, "atlas_voyages."):
    if not _info.name.startswith("atlas_voyages.migrations"):
        importlib.import_module(_info.name)

project = "Atlas Voyages Payment Gateway"
author = "Atlas Voyages"
copyright = "Atlas Voyages"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
    "sphinx.ext.intersphinx",
]

exclude_patterns = ["_build"]

# Google-style docstrings only.
napoleon_google_docstring = True
napoleon_numpy_docstring = False
# Attributes: sections become :ivar: fields, so they never duplicate what autodoc documents.
napoleon_use_ivar = True
napoleon_use_rtype = False
napoleon_include_init_with_doc = False

# Several modules define a class with the same short name (Context, Settings, ...) in each sandbox.
# Napoleon turns the type of every documented argument into a cross-reference, and Sphinx warns
# when a short name matches more than one class. The references that can be resolved still are.
suppress_warnings = ["ref.python"]

autodoc_member_order = "bysource"
autodoc_default_options = {"show-inheritance": True}

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "sqlalchemy": ("https://docs.sqlalchemy.org/en/20", None),
    "pydantic": ("https://docs.pydantic.dev/latest", None),
}

html_theme = "sphinx_rtd_theme"
html_theme_options = {"collapse_navigation": False, "navigation_depth": 3}
