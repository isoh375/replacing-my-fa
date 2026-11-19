"""Email and password accounts, shared by the web API and the Streamlit app.

Accounts are switched on with FA_ACCOUNTS=1. Without it there is one local user
and no sign-in, which is the right setting on your own computer.

How it is kept safe:
- Passwords are never stored. Each is hashed with scrypt (memory-hard, from
  Python's standard library) and a random salt, and checked in constant time.
- A sign-in returns a random session token. Only its SHA-256 hash is stored, so
  a copy of the database can't be used to sign in as anyone.
- Signing in with an unknown email takes as long as with a wrong password, so
  the response doesn't reveal who has an account.
- After five wrong passwords for one email, that email is locked for 15 minutes.
"""

import hashlib
import hmac
import os
import re
import secrets
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

SESSION_DAYS = 30
MIN_PASSWORD = 8
MAX_PASSWORD = 200
MAX_TRIES = 5
LOCK_SECONDS = 15 * 60

_SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1, "dklen": 32}
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AccountError(ValueError):
    """A problem the person signing in can fix; the message is safe to show them."""


def enabled() -> bool:
    return os.environ.get("FA_ACCOUNTS", "").strip().lower() in ("1", "true", "yes", "on")


def normalise(email: str) -> str:
    return (email or "").strip().lower()


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
        expected = hash_password(password, bytes.fromhex(salt)).split("$")[2]
    except ValueError:
        return False
    return hmac.compare_digest(expected, digest)


_DUMMY = hash_password("not a real password")


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class _Throttle:
    """Wrong-password counts per email, kept in memory for this process."""

    def __init__(self):
        self.fails: dict[str, list[float]] = {}
        self.lock = threading.Lock()

    def locked(self, email: str) -> bool:
        with self.lock:
            recent = [t for t in self.fails.get(email, []) if time.time() - t < LOCK_SECONDS]
            self.fails[email] = recent
            return len(recent) >= MAX_TRIES

    def failed(self, email: str) -> None:
        with self.lock:
            self.fails.setdefault(email, []).append(time.time())

    def clear(self, email: str) -> None:
        with self.lock:
            self.fails.pop(email, None)


_throttle = _Throttle()


def sign_up(store, email: str, password: str) -> str:
    """Create an account and return its user id."""
    email = normalise(email)
    if not _EMAIL.match(email) or len(email) > 254:
        raise AccountError("Please enter a valid email address.")
    if len(password) < MIN_PASSWORD:
        raise AccountError(f"Please choose a password of at least {MIN_PASSWORD} characters.")
    if len(password) > MAX_PASSWORD:
        raise AccountError(f"Please keep your password under {MAX_PASSWORD} characters.")
    if password.strip().lower() == email or password.lower() in email:
        raise AccountError("Please choose a password that isn't your email address.")
    user = "user:" + uuid.uuid4().hex
    if not store.add_user(user, email, hash_password(password)):
        raise AccountError("That email already has an account. Sign in instead.")
    return user


def sign_in(store, email: str, password: str) -> str:
    """The user id if the email and password match; otherwise AccountError."""
    email = normalise(email)
    if _throttle.locked(email):
        raise AccountError("Too many wrong passwords. Please wait 15 minutes and try again.")
    found = store.user_by_email(email)
    ok = check_password(password, found[1] if found else _DUMMY) and found is not None
    if not ok:
        _throttle.failed(email)
        raise AccountError("That email and password don't match.")
    _throttle.clear(email)
    return found[0]


def new_session(store, user: str) -> str:
    """A fresh session token. Give it to the browser; only its hash is stored."""
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)
    store.add_session(_token_hash(token), user, expires.isoformat())
    return token


def user_for(store, token: str) -> str | None:
    """The user a session token belongs to, or None if it is unknown or expired."""
    if not token:
        return None
    key = _token_hash(token)
    found = store.session(key)
    if not found:
        return None
    user, expires = found
    if datetime.fromisoformat(expires) < datetime.now(timezone.utc):
        store.drop_session(key)
        return None
    return user


def sign_out(store, token: str) -> None:
    store.drop_session(_token_hash(token))
