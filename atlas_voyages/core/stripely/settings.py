"""Settings and the injectable clock for the Stripely sandbox."""

from __future__ import annotations

import base64
import collections.abc as cabc
import dataclasses
import os
import time

from atlas_voyages.constants.stripely import DEFAULT_HANG_SECONDS
from atlas_voyages.utils.crypto import generate_key


@dataclasses.dataclass(frozen=True)
class Settings:
    """Configuration of the sandbox. Secrets are left out of ``repr``.

    Attributes:
        api_key (str | None): Exact API key to accept. When ``None``, any key that starts with
            ``API_KEY_PREFIX`` is accepted.
        database_url (str): SQLAlchemy URL of the sandbox database. In-memory SQLite by default, so
            every start is clean.
        encryption_key (bytes): AES-256 key that protects stored card numbers. A new random key per
            process by default, so use a fixed one with a file database.
        fingerprint_secret (bytes): HMAC secret for the card fingerprint.
        hang_seconds (float): How long the ``4000 0000 0000 5900`` card stays silent.
    """

    api_key: str | None = dataclasses.field(default=None, repr=False)
    database_url: str = "sqlite://"
    encryption_key: bytes = dataclasses.field(default_factory=generate_key, repr=False)
    fingerprint_secret: bytes = dataclasses.field(default_factory=generate_key, repr=False)
    hang_seconds: float = DEFAULT_HANG_SECONDS

    @classmethod
    def from_env(cls, environ: cabc.Mapping[str, str] | None = None) -> Settings:
        """Read settings from ``STRIPELY_*`` environment variables.

        Args:
            environ (Mapping[str, str] | None): The variables to read. Defaults to ``os.environ``.

        Returns:
            Settings: The settings. Keys given as base64 in ``STRIPELY_ENCRYPTION_KEY`` and
                ``STRIPELY_FINGERPRINT_SECRET`` are decoded.
        """
        env = os.environ if environ is None else environ
        defaults = cls()

        def secret(name: str, default: bytes) -> bytes:
            """Read one secret from the environment as bytes.

            Args:
                name (str): The environment variable.
                default (bytes): The value used when it is not set.

            Returns:
                bytes: The value as bytes.
            """
            value = env.get(name)
            return base64.b64decode(value) if value else default

        return cls(
            api_key=env.get("STRIPELY_API_KEY") or None,
            database_url=env.get("STRIPELY_DATABASE_URL", defaults.database_url),
            encryption_key=secret("STRIPELY_ENCRYPTION_KEY", defaults.encryption_key),
            fingerprint_secret=secret(
                "STRIPELY_FINGERPRINT_SECRET", defaults.fingerprint_secret
            ),
            hang_seconds=float(env.get("STRIPELY_HANG_SECONDS", defaults.hang_seconds)),
        )


@dataclasses.dataclass(frozen=True)
class Context:
    """Everything the services need from the outside world.

    Attributes:
        settings (Settings): The sandbox settings.
        now (Callable[[], float]): Returns the current time as Unix seconds. Replaced by a fixed
            clock in tests.
        sleep (Callable[[float], None]): Blocks for a number of seconds. Replaced by a fake in
            tests.
    """

    settings: Settings
    now: cabc.Callable[[], float] = time.time
    sleep: cabc.Callable[[float], None] = time.sleep
