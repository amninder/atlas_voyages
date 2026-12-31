"""Tests for ``build_clients`` and the shared HTTP helpers."""

import unittest

import httpx

from atlas_voyages.integrations import ConfigurationError, build_clients
from atlas_voyages.integrations.errors import TransportFailure
from atlas_voyages.integrations.http import MAX_MESSAGE_LENGTH, clip, send
from atlas_voyages.models.enums import AttemptOutcome as O

from .support import Recorder

ENV = {"STRIPELY_API_KEY": "k", "ADYENTA_USERNAME": "u", "ADYENTA_PASSWORD": "p"}


class RegistryTests(unittest.TestCase):
    """:func:`atlas_voyages.integrations.build_clients`."""

    def test_builds_every_vendor_by_default(self) -> None:
        """The keys are the ``psp.code`` values."""
        clients = build_clients(environ=ENV)
        self.addCleanup(lambda: [c.close() for c in clients.values()])

        self.assertEqual(list(clients), ["stripely", "adyenta"])
        self.assertEqual([c.code for c in clients.values()], ["stripely", "adyenta"])

    def test_builds_only_the_vendors_asked_for(self) -> None:
        """A vendor that is not listed needs no settings."""
        clients = build_clients(["stripely"], {"STRIPELY_API_KEY": "k"})
        self.addCleanup(lambda: [c.close() for c in clients.values()])

        self.assertEqual(list(clients), ["stripely"])

    def test_missing_settings_and_unknown_codes_are_loud(self) -> None:
        """A misconfigured vendor is an error, not a silent gap."""
        with self.assertRaisesRegex(ConfigurationError, "STRIPELY_API_KEY"):
            build_clients(environ={})

        with self.assertRaisesRegex(ConfigurationError, "Unknown PSP"):
            build_clients(["paypal"], ENV)

    def test_shared_http_client(self) -> None:
        """A client handed in is shared, so tests can fake the network."""
        http = Recorder(httpx.ConnectError("x")).client()
        self.addCleanup(http.close)
        clients = build_clients(environ=ENV, http=http)

        self.assertEqual({c._http for c in clients.values()}, {http})


class HttpHelperTests(unittest.TestCase):
    """:mod:`atlas_voyages.integrations.http`."""

    def test_clip(self) -> None:
        """Text is cut. Anything else is ``None``."""
        self.assertEqual(len(clip("x" * 1000)), MAX_MESSAGE_LENGTH)
        self.assertEqual(clip("ok"), "ok")

        for value in ("", None, 5, ["a"], {"a": 1}):
            with self.subTest(value=value):
                self.assertIsNone(clip(value))

    def test_send_names_the_failure_but_not_the_request(self) -> None:
        """The failure message has the error class only."""
        client = Recorder(httpx.ReadTimeout("secret-card-4242")).client()

        with self.assertRaises(TransportFailure) as caught:
            send(client, "POST", "http://x/", content=b"secret")

        self.assertEqual(caught.exception.outcome, O.UNKNOWN)
        self.assertNotIn("4242", caught.exception.message)
        self.assertNotIn("secret", caught.exception.message)
