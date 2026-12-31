"""Nightly job: permanently delete rows the application soft-deleted.

The application only ever sets ``deleted_at``. This job is the one place that runs
real ``DELETE`` statements, and it runs them inside :func:`allow_hard_delete`.

Run it from a scheduler (cron, a Kubernetes ``CronJob``) with
``python -m atlas_voyages.core.maintenance.purge``, or ``make purge-deleted``. It reads
the database URL from ``DATABASE_URL``. Give it a database role that may delete; the
application's own role should not be able to.
"""

from __future__ import annotations

import datetime as dt
import os
import sys

import sqlalchemy as sa

from atlas_voyages.models import core as models_core
from atlas_voyages.models.core import allow_hard_delete, db_session, soft_delete_tables

# Importing the models registers every table, so the job finds them all.
import atlas_voyages.models  # noqa: F401  # isort: skip


def purge_soft_deleted(
    *, retention: dt.timedelta = dt.timedelta(0), now: dt.datetime | None = None
) -> dict[str, int]:
    """Delete every soft-deleted row that is old enough, in one transaction.

    Children are deleted before their parents, so the counts show what was removed
    from each table. Rows a parent owns through ``ON DELETE CASCADE`` that were not
    marked are removed with it, and rows linked with ``ON DELETE SET NULL`` (a
    ledger entry of a purged payment) are kept and lose the link.

    Args:
        retention (datetime.timedelta): How long a row must have been marked before it is removed.
            The default removes everything that is marked when the job runs.
        now (datetime.datetime | None): The current time. Defaults to the current UTC time.

    Returns:
        dict[str, int]: The number of rows deleted, per table name. A second run returns zeros.

    Raises:
        BaseException: Anything raised while deleting is re-raised after the transaction is rolled
            back.

    Example:
        >>> from atlas_voyages.core.maintenance.purge import purge_soft_deleted
        >>> sum(purge_soft_deleted().values())
        0
    """
    cutoff = (now or dt.datetime.now(dt.UTC)) - retention
    removed: dict[str, int] = {}

    try:
        with allow_hard_delete():
            for table in reversed(soft_delete_tables()):
                result = db_session.execute(
                    sa.delete(table)
                    .where(table.c.deleted_at.is_not(None), table.c.deleted_at <= cutoff)
                    .execution_options(include_deleted=True)
                )
                removed[table.name] = result.rowcount

        db_session.commit()
    except BaseException:
        db_session.rollback()
        raise
    finally:
        db_session.remove()

    return removed


def main() -> int:
    """Connect to ``DATABASE_URL`` and run the purge. Used by the scheduler.

    Returns:
        int: ``0`` on success. The per-table counts are printed, never row data.
    """
    url = os.environ.get("DATABASE_URL")

    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2

    models_core.configure_engines({None: url})

    for name, count in purge_soft_deleted().items():
        print(f"{name}: {count}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
