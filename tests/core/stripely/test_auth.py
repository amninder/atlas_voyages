import unittest

from atlas_voyages.core.stripely.auth import authenticate
from atlas_voyages.core.stripely.errors import AuthenticationError
from atlas_voyages.core.stripely.settings import Context, Settings


class AuthenticateTests(unittest.TestCase):
    def test_prefix_mode_accepts_sandbox_keys(self) -> None:
        authenticate(Context(Settings()), "Bearer sk_test_atlas_51xK123")

    def test_prefix_mode_refuses_everything_else(self) -> None:
        ctx = Context(Settings())

        for header in [None, "", "sk_test_atlas_1", "Basic abc", "Bearer ", "Bearer sk_test_atlas_", "Bearer sk_live_x"]:
            with self.subTest(header=header), self.assertRaises(AuthenticationError):
                authenticate(ctx, header)

    def test_exact_key_mode(self) -> None:
        ctx = Context(Settings(api_key="sk_test_atlas_secret"))
        authenticate(ctx, "Bearer sk_test_atlas_secret")

        with self.assertRaises(AuthenticationError):
            authenticate(ctx, "Bearer sk_test_atlas_other")

    def test_settings_repr_hides_secrets(self) -> None:
        text = repr(Settings(api_key="sk_test_atlas_secret"))

        self.assertNotIn("sk_test_atlas_secret", text)
        self.assertNotIn("encryption_key", text)
