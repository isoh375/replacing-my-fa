"""Who is calling the API.

With FA_ACCOUNTS=1, people sign up and sign in with an email and password
(see fa/accounts.py). A sign-in returns a session token, which the browser
sends as `Authorization: Bearer <token>` on every request.

With FA_ACCOUNTS unset, sign-in is off and every request belongs to the single
local user. Use that only on your own computer.
"""

from fastapi import Header, HTTPException, Request

from fa import accounts
from fa.store import LOCAL_USER


def bearer(authorization: str | None) -> str | None:
    if authorization and authorization.startswith("Bearer "):
        return authorization.removeprefix("Bearer ").strip() or None
    return None


def current_user(request: Request, authorization: str | None = Header(default=None)) -> str:
    if not accounts.enabled():
        return LOCAL_USER
    user = accounts.user_for(request.app.state.store, bearer(authorization))
    if not user:
        raise HTTPException(401, "Please sign in.")
    return user
