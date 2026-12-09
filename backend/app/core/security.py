"""Password hashing, token generation and password policy."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# Argon2id is the default type for argon2-cffi's PasswordHasher.
password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
)

# Used to keep login timing similar when the account does not exist.
DUMMY_PASSWORD_HASH = password_hasher.hash("zeno-dummy-password-not-used")

PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128
USERNAME_PATTERN = re.compile(r"^[a-z0-9._-]{3,32}$")


def validate_password_strength(password: str) -> str:
    """Validate the password policy and return the password unchanged.

    Raises ``ValueError`` with a user-safe message. The message never echoes
    the password itself.
    """
    if len(password) < PASSWORD_MIN_LENGTH:
        raise ValueError(
            f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
        )
    if len(password) > PASSWORD_MAX_LENGTH:
        raise ValueError(
            f"Password must be at most {PASSWORD_MAX_LENGTH} characters long."
        )
    if not re.search(r"[a-z]", password):
        raise ValueError("Password must contain a lowercase letter.")
    if not re.search(r"[A-Z]", password):
        raise ValueError("Password must contain an uppercase letter.")
    if not re.search(r"\d", password):
        raise ValueError("Password must contain a digit.")
    if not re.search(r"[^A-Za-z0-9]", password):
        raise ValueError("Password must contain a symbol.")
    return password


def normalize_username(username: str) -> str:
    normalized = username.strip().lower()
    if not USERNAME_PATTERN.match(normalized):
        raise ValueError(
            "Username must be 3-32 characters and use only letters, digits, "
            "dots, underscores or hyphens."
        )
    return normalized


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return password_hasher.check_needs_rehash(password_hash)


def generate_session_token() -> str:
    """Generate an opaque, high-entropy session token (sent to the client)."""
    return secrets.token_urlsafe(48)


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    """Hash a session token before storing it.

    The token has 288 bits of entropy, so a fast SHA-256 digest is sufficient
    for lookup and prevents raw tokens from ever being persisted.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def csrf_tokens_match(cookie_value: str | None, header_value: str | None) -> bool:
    if not cookie_value or not header_value:
        return False
    return hmac.compare_digest(cookie_value, header_value)
