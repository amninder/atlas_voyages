"""Settings and the injectable clock for the Adyenta sandbox."""

from __future__ import annotations

import base64
import collections.abc as cabc
import dataclasses
import os
import random
import time

from atlas_voyages.constants.adyenta import (
    DEFAULT_LATENCY_MS,
    DEFAULT_PASSWORD,
    DEFAULT_USERNAME,
)
from atlas_voyages.constants.sandbox import DEFAULT_HANG_SECONDS
from atlas_voyages.utils.crypto import generate_key


def _latency(text: str) -> tuple[int, int]:
    """Parse ``"300-800"`` (milliseconds) or ``"0"`` into a range."""
    low, _, high = text.partition("-")
    return int(low), int(high or low)


@dataclasses.dataclass(frozen=True)
class Settings:
    """Configuration of the sandbox. Secrets are left out of ``repr``.

    Attributes:
        username (str): SOAP ``Security`` user name to accept.
        password (str): SOAP ``Security`` password to accept.
        database_url (str): SQLAlchemy URL of the sandbox database. In-memory SQLite by default, so
            every start is clean.
        encryption_key (bytes): AES-256 key that protects stored card numbers. A new random key per
            process by default, so use a fixed one with a file database.
        fingerprint_secret (bytes): HMAC secret for the card fingerprint.
        hang_seconds (float): How long the ``4000 0000 0000 5900`` card stays silent.
        latency_ms (tuple[int, int]): ``(low, high)`` delay added to every call, in milliseconds.
            ``(0, 0)`` turns it off.
    """

    username: str = DEFAULT_USERNAME
    password: str = dataclasses.field(default=DEFAULT_PASSWORD, repr=False)
    database_url: str = "sqlite://"
    encryption_key: bytes = dataclasses.field(default_factory=generate_key, repr=False)
    fingerprint_secret: bytes = dataclasses.field(default_factory=generate_key, repr=False)
    hang_seconds: float = DEFAULT_HANG_SECONDS
    latency_ms: tuple[int, int] = DEFAULT_LATENCY_MS

    @classmethod
    def from_env(cls, environ: cabc.Mapping[str, str] | None = None) -> Settings:
        """Read settings from ``ADYENTA_*`` environment variables.

        Args:
            environ (Mapping[str, str] | None): The variables to read. Defaults to ``os.environ``.
                Keys given as base64 are decoded, and ``ADYENTA_LATENCY_MS`` is ``"300-800"`` or
                ``"0"``.

        Returns:
            Settings: The settings.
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
            username=env.get("ADYENTA_USERNAME", defaults.username),
            password=env.get("ADYENTA_PASSWORD", defaults.password),
            database_url=env.get("ADYENTA_DATABASE_URL", defaults.database_url),
            encryption_key=secret("ADYENTA_ENCRYPTION_KEY", defaults.encryption_key),
            fingerprint_secret=secret("ADYENTA_FINGERPRINT_SECRET", defaults.fingerprint_secret),
            hang_seconds=float(env.get("ADYENTA_HANG_SECONDS", defaults.hang_seconds)),
            latency_ms=_latency(env["ADYENTA_LATENCY_MS"])
            if "ADYENTA_LATENCY_MS" in env
            else defaults.latency_ms,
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
        uniform (Callable[[float, float], float]): Returns a random float between two numbers, for
            the latency.
    """

    settings: Settings
    now: cabc.Callable[[], float] = time.time
    sleep: cabc.Callable[[float], None] = time.sleep
    uniform: cabc.Callable[[float, float], float] = random.uniform
