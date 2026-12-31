import unittest

from atlas_voyages.constants.crypto import KEY_SIZE_BYTES, NONCE_SIZE_BYTES
from atlas_voyages.utils.crypto import (
    DecryptionError,
    decrypt,
    encrypt,
    fingerprint,
    generate_key,
    plain_hash,
)

PAN = "4111111111111111"
AAD = b"alias_123"


class GenerateKeyTests(unittest.TestCase):
    def test_length_and_uniqueness(self) -> None:
        self.assertEqual(len(generate_key()), KEY_SIZE_BYTES)
        self.assertNotEqual(generate_key(), generate_key())


class EncryptDecryptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.key = generate_key()
        self.nonce, self.ciphertext = encrypt(self.key, PAN.encode(), AAD)

    def test_round_trip(self) -> None:
        self.assertEqual(decrypt(self.key, self.nonce, self.ciphertext, AAD), PAN.encode())

    def test_nonce_length_and_no_plaintext_in_ciphertext(self) -> None:
        self.assertEqual(len(self.nonce), NONCE_SIZE_BYTES)
        self.assertNotIn(PAN.encode(), self.ciphertext)

    def test_each_encryption_is_different(self) -> None:
        nonce, ciphertext = encrypt(self.key, PAN.encode(), AAD)

        self.assertNotEqual(nonce, self.nonce)
        self.assertNotEqual(ciphertext, self.ciphertext)

    def test_tampering_is_detected(self) -> None:
        for index in (0, -1):
            data = bytearray(self.ciphertext)
            data[index] ^= 1

            with self.subTest(index=index), self.assertRaises(DecryptionError):
                decrypt(self.key, self.nonce, bytes(data), AAD)

    def test_wrong_aad_key_or_nonce_fails(self) -> None:
        cases = {
            "aad": (self.key, self.nonce, b"other"),
            "key": (generate_key(), self.nonce, AAD),
            "nonce": (self.key, b"\x00" * NONCE_SIZE_BYTES, AAD),
        }

        for name, (key, nonce, aad) in cases.items():
            with self.subTest(case=name), self.assertRaises(DecryptionError):
                decrypt(key, nonce, self.ciphertext, aad)

    def test_bad_sizes_raise_value_error(self) -> None:
        with self.assertRaises(ValueError):
            encrypt(b"short", b"x", AAD)

        with self.assertRaises(ValueError):
            decrypt(b"short", self.nonce, self.ciphertext, AAD)

        with self.assertRaises(ValueError):
            decrypt(self.key, b"short", self.ciphertext, AAD)


class FingerprintTests(unittest.TestCase):
    def setUp(self) -> None:
        self.secret = generate_key()

    def test_same_card_same_value(self) -> None:
        value = fingerprint(self.secret, PAN)

        self.assertEqual(value, fingerprint(self.secret, "4111 1111-1111 1111"))
        self.assertEqual(len(value), 64)
        int(value, 16)

    def test_secret_and_card_change_the_value(self) -> None:
        value = fingerprint(self.secret, PAN)

        self.assertNotEqual(value, fingerprint(generate_key(), PAN))
        self.assertNotEqual(value, fingerprint(self.secret, "5555555555554444"))

    def test_differs_from_plain_hash(self) -> None:
        self.assertNotEqual(fingerprint(self.secret, PAN), plain_hash(PAN))

    def test_bad_input_raises(self) -> None:
        with self.assertRaises(ValueError):
            fingerprint(b"short", PAN)

        with self.assertRaises(ValueError):
            fingerprint(self.secret, "not a card")

    def test_plain_hash(self) -> None:
        self.assertEqual(plain_hash(PAN), plain_hash("4111-1111-1111-1111"))

        with self.assertRaises(ValueError):
            plain_hash("abc")
