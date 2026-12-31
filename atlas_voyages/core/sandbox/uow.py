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
        The thread-local session.
    """
    try:
        yield db_session()
        db_session.commit()
    except BaseException:
        db_session.rollback()
        raise
    finally:
        db_session.remove()
