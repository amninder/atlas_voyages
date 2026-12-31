"""Settings and the context of the gateway services."""

from __future__ import annotations

import collections.abc as cabc
import dataclasses
import datetime as dt
import os
import time

from atlas_voyages.integrations import ConfigurationError, PspClient

DEFAULT_DATABASE_URL = "sqlite://"


@dataclasses.dataclass(frozen=True)
class Settings:
    """Configuration of the gateway. The API key is left out of ``repr``.

    Attributes:
        api_key (str): The key Atlas sends as ``Authorization: Bearer <key>``.
        database_url (str): SQLAlchemy URL of the gateway database. In-memory SQLite by default,
            which is lost on restart. Use PostgreSQL for anything real.
        default_window_seconds (int): How long failover may go on when the request has no
            ``expires_at``.
        max_window_seconds (int): The furthest ``expires_at`` accepted, counted from now.
        health_window_seconds (int): How long a ``down`` health check keeps a PSP out of selection.
            After that it is tried again.
        unknown_replays (int): How many times a charge with an unknown outcome is sent again with
            the same idempotency key, at PSPs that support one.
        seed_psps (bool): Whether to make sure the known PSPs exist when the app starts.
    """

    api_key: str = dataclasses.field(repr=False)
    database_url: str = DEFAULT_DATABASE_URL
    default_window_seconds: int = 300
    max_window_seconds: int = 3600
    health_window_seconds: int = 60
    unknown_replays: int = 2
    seed_psps: bool = True

    @classmethod
    def from_env(cls, environ: cabc.Mapping[str, str] | None = None) -> Settings:
        """Read settings from ``GATEWAY_*`` environment variables.

        ``GATEWAY_API_KEY`` is required. Optional: ``GATEWAY_DATABASE_URL``,
        ``GATEWAY_DEFAULT_WINDOW_SECONDS``, ``GATEWAY_MAX_WINDOW_SECONDS``,
        ``GATEWAY_HEALTH_WINDOW_SECONDS``, ``GATEWAY_UNKNOWN_REPLAYS`` and
        ``GATEWAY_SEED_PSPS`` (``0`` to turn off).

        Args:
            environ (Mapping[str, str] | None): The variables to read. Defaults to ``os.environ``.

        Returns:
            Settings: The settings.

        Raises:
            ConfigurationError: ``GATEWAY_API_KEY`` is not set.

        Example:
            >>> from atlas_voyages.core.gateway.settings import Settings
            >>> environ = {"GATEWAY_API_KEY": "s3cret-key", "GATEWAY_DEFAULT_WINDOW_SECONDS": "60"}
        >>> settings = Settings.from_env(environ)
            >>> settings.default_window_seconds, settings.max_window_seconds
            (60, 3600)
            >>> "s3cret-key" in repr(settings)
            False
        """
        env = os.environ if environ is None else environ

        if not env.get("GATEWAY_API_KEY"):
            raise ConfigurationError("GATEWAY_API_KEY is not set.")

        defaults = cls(api_key="x")
        return cls(
            api_key=env["GATEWAY_API_KEY"],
            database_url=env.get("GATEWAY_DATABASE_URL", defaults.database_url),
            default_window_seconds=int(
                env.get("GATEWAY_DEFAULT_WINDOW_SECONDS", defaults.default_window_seconds)
            ),
            max_window_seconds=int(env.get("GATEWAY_MAX_WINDOW_SECONDS", defaults.max_window_seconds)),
            health_window_seconds=int(
                env.get("GATEWAY_HEALTH_WINDOW_SECONDS", defaults.health_window_seconds)
            ),
            unknown_replays=int(env.get("GATEWAY_UNKNOWN_REPLAYS", defaults.unknown_replays)),
            seed_psps=env.get("GATEWAY_SEED_PSPS", "1") != "0",
        )


def utc_now() -> dt.datetime:
    """Return the current time, timezone-aware, in UTC.

    Returns:
        datetime.datetime: The current time, timezone aware.

    Example:
        >>> from atlas_voyages.core.gateway.settings import utc_now
        >>> utc_now().utcoffset().total_seconds()
        0.0
    """
    return dt.datetime.now(dt.UTC)


@dataclasses.dataclass(frozen=True)
class Context:
    """Everything the services need from the outside world.

    Attributes:
        settings (Settings): The gateway settings.
        clients (Mapping[str, PspClient]): Vendor code to client. A PSP in the database without a
            client here is treated as unavailable.
        now (Callable[[], datetime.datetime]): Returns the current time. Replaced by a controllable
            clock in tests.
        monotonic (Callable[[], float]): Returns seconds from a steady clock, to time PSP calls.
    """

    settings: Settings
    clients: cabc.Mapping[str, PspClient] = dataclasses.field(default_factory=dict)
    now: cabc.Callable[[], dt.datetime] = utc_now
    monotonic: cabc.Callable[[], float] = time.monotonic


def as_utc(value: dt.datetime) -> dt.datetime:
    """Return a datetime as UTC-aware. SQLite hands back naive ones, which are UTC.

    Args:
        value (datetime.datetime): A datetime read from the database, or a timezone-aware one.

    Returns:
        datetime.datetime: The same moment with ``tzinfo=UTC`` if it had none.

    Example:
        >>> import datetime
        >>> from atlas_voyages.core.gateway.settings import as_utc
        >>> as_utc(datetime.datetime(2026, 8, 10, 12, 0)).isoformat()
        '2026-08-10T12:00:00+00:00'
    """
    return value if value.tzinfo else value.replace(tzinfo=dt.UTC)
