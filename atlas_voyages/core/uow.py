"""One unit of work per service call: commit, roll back and release the session."""

from __future__ import annotations

import collections.abc as cabc
import contextlib

from atlas_voyages.models.core import Session, db_session


@contextlib.contextmanager
def unit_of_work() -> cabc.Iterator[Session]:
    """Run a block in one transaction on the thread's session.

    The block commits when it ends normally and rolls back on any exception. The
    session is always removed afterwards, in the same thread, so no session or
    connection leaks between requests.

    Yields:
        Iterator[Session]: Yields the session. It is committed on a clean exit.

    Raises:
        BaseException: Anything raised in the block is re-raised after a rollback.

    Example:
        >>> import sqlalchemy as sa
        >>> from atlas_voyages.core.uow import unit_of_work
        >>> from atlas_voyages.models import Psp
        >>> with unit_of_work() as session:
        ...     session.scalar(sa.select(sa.func.count()).select_from(Psp))
        2
    """
    try:
        yield db_session()
        db_session.commit()
    except BaseException:
        db_session.rollback()
        raise
    finally:
        db_session.remove()
