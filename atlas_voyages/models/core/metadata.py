"""One ``MetaData`` per bind key, all sharing a naming convention."""

import sqlalchemy as sa

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

_metadata_by_bind_key: dict[str | None, sa.MetaData] = {}


def get_metadata(bind_key: str | None = None) -> sa.MetaData:
    """Return the ``MetaData`` for a bind key, creating it on first use.

    The bind key is stored in ``metadata.info["bind_key"]`` so a session or a
    migration tool can pick the right engine for a table.

    Args:
        bind_key: Name of the database. ``None`` is the default database.

    Returns:
        The shared ``MetaData`` object for that bind key.
    """
    if bind_key not in _metadata_by_bind_key:
        metadata = sa.MetaData(naming_convention=NAMING_CONVENTION)
        metadata.info["bind_key"] = bind_key
        _metadata_by_bind_key[bind_key] = metadata

    return _metadata_by_bind_key[bind_key]


def bind_keys() -> list[str | None]:
    """Return every bind key that has metadata, with the default (``None``) first."""
    get_metadata(None)
    return sorted(_metadata_by_bind_key, key=lambda key: (key is not None, key or ""))
