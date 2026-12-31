"""AES-256-GCM encryption and keyed card fingerprints."""

import hashlib
import hmac
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from atlas_voyages.constants.crypto import KEY_SIZE_BYTES, NONCE_SIZE_BYTES

from .pan import normalize_pan


class DecryptionError(Exception):
    """Decryption failed: wrong key, wrong associated data, or altered data."""


def generate_key() -> bytes:
    """Return a new random AES-256 key.

    Returns:
        ``KEY_SIZE_BYTES`` random bytes from ``os.urandom``.
    """
    return os.urandom(KEY_SIZE_BYTES)


def _check_key(key: bytes) -> None:
    """Raise ``ValueError`` if ``key`` is not ``KEY_SIZE_BYTES`` long."""
    if len(key) != KEY_SIZE_BYTES:
        raise ValueError(f"key must be {KEY_SIZE_BYTES} bytes, got {len(key)}")


def encrypt(key: bytes, plaintext: bytes, aad: bytes) -> tuple[bytes, bytes]:
    """Encrypt with AES-256-GCM using a fresh random nonce.

    The associated data ``aad`` is not encrypted but is authenticated. Use a record
    id so a ciphertext cannot be copied onto another row. The nonce is new on every
    call, because reusing one with the same key breaks GCM.

    Args:
        key: A ``KEY_SIZE_BYTES`` key.
        plaintext: The bytes to protect.
        aad: Associated data that must be given again to decrypt.

    Returns:
        ``(nonce, ciphertext)``. The ciphertext ends with the 16-byte tag.

    Raises:
        ValueError: ``key`` has the wrong length.
    """
    _check_key(key)
    nonce = os.urandom(NONCE_SIZE_BYTES)
    return nonce, AESGCM(key).encrypt(nonce, plaintext, aad)


def decrypt(key: bytes, nonce: bytes, ciphertext: bytes, aad: bytes) -> bytes:
    """Decrypt and authenticate data made by :func:`encrypt`.

    Args:
        key: The key used to encrypt.
        nonce: The nonce returned by :func:`encrypt`.
        ciphertext: The ciphertext returned by :func:`encrypt`.
        aad: The associated data given to :func:`encrypt`.

    Returns:
        The original plaintext.

    Raises:
        ValueError: ``key`` or ``nonce`` has the wrong length.
        DecryptionError: The key, nonce, data or ``aad`` do not match.
    """
    _check_key(key)

    if len(nonce) != NONCE_SIZE_BYTES:
        raise ValueError(f"nonce must be {NONCE_SIZE_BYTES} bytes, got {len(nonce)}")

    try:
        return AESGCM(key).decrypt(nonce, ciphertext, aad)
    except InvalidTag as exc:
        raise DecryptionError("decryption failed") from exc


def fingerprint(secret: bytes, pan: str) -> str:
    """Return a keyed duplicate-card detector (HMAC-SHA256 of the card number).

    The same card gives the same value, and separators in the input are ignored.

    Args:
        secret: An HMAC secret of at least ``KEY_SIZE_BYTES`` bytes.
        pan: The card number.

    Returns:
        A 64-character hex digest.

    Raises:
        ValueError: ``secret`` is too short or ``pan`` is malformed.
    """
    if len(secret) < KEY_SIZE_BYTES:
        raise ValueError(f"secret must be at least {KEY_SIZE_BYTES} bytes")

    digits = normalize_pan(pan)

    if digits is None:
        raise ValueError("pan is not a well-formed card number")

    return hmac.new(secret, digits.encode(), hashlib.sha256).hexdigest()


def plain_hash(pan: str) -> str:
    """Return an unkeyed SHA-256 of the card number. Not safe: demos and tests only.

    Anyone can hash every candidate in a BIN range (about 10^10 guesses per BIN) and
    compare, which is why :func:`fingerprint` exists.

    Args:
        pan: The card number.

    Returns:
        A hex digest.

    Raises:
        ValueError: ``pan`` is malformed.
    """
    digits = normalize_pan(pan)

    if digits is None:
        raise ValueError("pan is not a well-formed card number")

    return hashlib.sha256(digits.encode()).hexdigest()
