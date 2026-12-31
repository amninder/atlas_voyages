"""Core database plumbing: the ``Model`` base class, engines and ``db_session``."""

from .base import Model, Session, configure_engines, db_session, engines
from .metadata import NAMING_CONVENTION, bind_keys, get_metadata
from .soft_delete import (
    HardDeleteError,
    SoftDeleteMixin,
    active_unique_index,
    allow_hard_delete,
    soft_delete,
    soft_delete_tables,
)

__all__ = [
    "NAMING_CONVENTION",
    "HardDeleteError",
    "Model",
    "Session",
    "SoftDeleteMixin",
    "active_unique_index",
    "allow_hard_delete",
    "bind_keys",
    "configure_engines",
    "db_session",
    "engines",
    "get_metadata",
    "soft_delete",
    "soft_delete_tables",
]
