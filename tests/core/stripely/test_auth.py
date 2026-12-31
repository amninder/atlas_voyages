"""Tests for ``atlas_voyages.core.stripely.auth``."""

import unittest

from atlas_voyages.core.stripely.auth import authenticate
from atlas_voyages.core.stripely.errors import AuthenticationError
from atlas_voyages.core.stripely.settings import Context, Settings


class AuthenticateTests(unittest.TestCase):
    """Tests for :func:`atlas_voyages.core.stripely.auth.authenticate`."""

    def test_prefix_mode_accepts_sandbox_keys(self) -> None:
        """Without a configured key, any ``sk_test_atlas_`` key works."""
        authenticate(Context(Settings()), "Bearer sk_test_atlas_51xK123")

    def test_prefix_mode_refuses_everything_else(self) -> None:
        """Missing, malformed, empty and foreign keys are refused."""
        ctx = Context(Settings())

        for header in [None, "", "sk_test_atlas_1", "Basic abc", "Bearer ", "Bearer sk_test_atlas_", "Bearer sk_live_x"]:
            with self.subTest(header=header), self.assertRaises(AuthenticationError):
                authenticate(ctx, header)

    def test_exact_key_mode(self) -> None:
        """With a configured key only that exact key works."""
        ctx = Context(Settings(api_key="sk_test_atlas_secret"))
        authenticate(ctx, "Bearer sk_test_atlas_secret")

        with self.assertRaises(AuthenticationError):
            authenticate(ctx, "Bearer sk_test_atlas_other")

    def test_settings_repr_hides_secrets(self) -> None:
        """Keys never appear in ``repr``."""
        text = repr(Settings(api_key="sk_test_atlas_secret"))

        self.assertNotIn("sk_test_atlas_secret", text)
        self.assertNotIn("encryption_key", text)
