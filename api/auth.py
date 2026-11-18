"""Who is calling the API.

The web app signs people in with Google and sends the resulting ID token as
`Authorization: Bearer <token>`. The token is checked against Google's public
keys and this app's client id, and the account's stable `sub` becomes the user
id that plans are saved under (the same id the Streamlit app uses).

With GOOGLE_CLIENT_ID unset, sign-in is off and every request belongs to the
single local user. Use that only on your own computer.
"""

import os
import threading
import time

import requests
from fastapi import Header, HTTPException
from google.auth import jwt as google_jwt

from fa.store import LOCAL_USER

CERTS_URL = "https://www.googleapis.com/oauth2/v1/certs"
ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
CERTS_TTL = 3600


def client_id() -> str | None:
    return os.environ.get("GOOGLE_CLIENT_ID") or None


class _Certs:
    """Google's signing keys, fetched at most once an hour unless a key is unknown."""

    def __init__(self):
        self.certs: dict = {}
        self.fetched = 0.0
        self.lock = threading.Lock()

    def get(self, refresh: bool = False) -> dict:
        with self.lock:
            if refresh or not self.certs or time.time() - self.fetched > CERTS_TTL:
                response = requests.get(CERTS_URL, timeout=10)
                response.raise_for_status()
                self.certs, self.fetched = response.json(), time.time()
            return self.certs


_certs = _Certs()


def verify(token: str) -> dict:
    """The token's claims if Google signed it for this app and it hasn't expired."""
    for refresh in (False, True):       # retry once with fresh keys after a key rotation
        try:
            claims = google_jwt.decode(token, certs=_certs.get(refresh), audience=client_id(),
                                       clock_skew_in_seconds=10)
            break
        except ValueError:
            if refresh:
                raise HTTPException(401, "Your sign-in has expired. Please sign in again.")
        except requests.RequestException:
            raise HTTPException(503, "Couldn't reach Google to check your sign-in.")
    if claims.get("iss") not in ISSUERS:
        raise HTTPException(401, "That sign-in wasn't issued by Google.")
    return claims


def current_user(authorization: str | None = Header(default=None)) -> str:
    if not client_id():
        return LOCAL_USER
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Please sign in.")
    return "google:" + verify(authorization.removeprefix("Bearer ").strip())["sub"]
