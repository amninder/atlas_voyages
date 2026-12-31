"""Constants for the crypto helpers."""

KEY_SIZE_BYTES = 32
"""AES-256 key length in bytes. Also the minimum length accepted for an HMAC secret."""

NONCE_SIZE_BYTES = 12
"""AES-GCM nonce length in bytes. 96 bits is the size GCM is designed around."""
