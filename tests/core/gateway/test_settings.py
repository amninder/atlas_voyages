"""Tests for the gateway settings and the API key check."""

import datetime as dt
import unittest

from atlas_voyages.core.gateway import auth
from atlas_voyages.core.gateway.errors import AuthenticationRequired
from atlas_voyages.core.gateway.settings import Context, Settings, as_utc
from atlas_voyages.integrations import ConfigurationError


class SettingsTests(unittest.TestCase):
    """:class:`~atlas_voyages.core.gateway.settings.Settings`."""

    def test_defaults(self) -> None:
        """Five minutes of failover, at most an hour, in-memory database."""
        settings = Settings.from_env({"GATEWAY_API_KEY": "k"})

        self.assertEqual(
            (settings.default_window_seconds, settings.max_window_seconds, settings.health_window_seconds, settings.unknown_replays),
            (300, 3600, 60, 2),
        )
        self.assertEqual((settings.database_url, settings.seed_psps), ("sqlite://", True))

    def test_everything_can_be_set(self) -> None:
        """Each variable is read."""
        settings = Settings.from_env({
            "GATEWAY_API_KEY": "k", "GATEWAY_DATABASE_URL": "postgresql://h/db", "GATEWAY_DEFAULT_WINDOW_SECONDS": "30",
            "GATEWAY_MAX_WINDOW_SECONDS": "90", "GATEWAY_HEALTH_WINDOW_SECONDS": "5",
            "GATEWAY_UNKNOWN_REPLAYS": "0", "GATEWAY_SEED_PSPS": "0",
        })  # fmt: skip

        self.assertEqual(
            (settings.database_url, settings.default_window_seconds, settings.max_window_seconds,
             settings.health_window_seconds, settings.unknown_replays, settings.seed_psps),
            ("postgresql://h/db", 30, 90, 5, 0, False),
        )  # fmt: skip

    def test_the_key_is_required_and_hidden(self) -> None:
        """No key, no gateway. The key is not in the repr."""
        for env in ({}, {"GATEWAY_API_KEY": ""}):
            with self.assertRaisesRegex(ConfigurationError, "GATEWAY_API_KEY"):
                Settings.from_env(env)

        self.assertNotIn("secret-key", repr(Settings(api_key="secret-key")))

    def test_as_utc(self) -> None:
        """Naive datetimes are read as UTC. Aware ones are left alone."""
        naive = dt.datetime(2026, 8, 10, 12, 0)
        aware = dt.datetime(2026, 8, 10, 12, 0, tzinfo=dt.timezone(dt.timedelta(hours=2)))

        self.assertEqual(as_utc(naive), naive.replace(tzinfo=dt.UTC))
        self.assertIs(as_utc(aware), aware)

    def test_the_real_clock_is_timezone_aware(self) -> None:
        """The default clock gives UTC."""
        self.assertEqual(Context(Settings(api_key="k")).now().utcoffset(), dt.timedelta(0))


class AuthTests(unittest.TestCase):
    """:func:`atlas_voyages.core.gateway.auth.authenticate`."""

    ctx = Context(Settings(api_key="right"))

    def test_the_right_key_passes(self) -> None:
        """Nothing is raised."""
        auth.authenticate(self.ctx, "Bearer right")

    def test_everything_else_is_refused(self) -> None:
        """Missing, malformed, wrong and near-miss keys."""
        for header in (None, "", "right", "Basic right", "Bearer ", "Bearer wrong", "Bearer righ", "Bearer rightt"):
            with self.subTest(header=header), self.assertRaises(AuthenticationRequired):
                auth.authenticate(self.ctx, header)
