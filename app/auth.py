"""Caller identity: verify the Google-signed ID token (Cloud Run IAM) or read the IAP header,
then map the email to document groups."""
from __future__ import annotations

import json
import os

from fastapi import Header, HTTPException


def _groups_for(email: str) -> set[str]:
    mapping = json.loads(os.getenv("GROUP_MAP", "{}"))
    return set(mapping.get(email, ["all"]))


def current_user(authorization: str | None = Header(default=None),
                 x_goog_authenticated_user_email: str | None = Header(default=None),
                 x_debug_user: str | None = Header(default=None)) -> dict:
    mode = os.getenv("AUTH_MODE", "google")
    if mode == "none":                         # local development only
        email = x_debug_user or "dev@example.com"
    elif mode == "iap":
        if not x_goog_authenticated_user_email:
            raise HTTPException(401, "missing IAP identity")
        email = x_goog_authenticated_user_email.split(":")[-1]
    else:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "missing bearer token")
        from google.auth.transport import requests as grequests
        from google.oauth2 import id_token
        try:
            claims = id_token.verify_oauth2_token(authorization[7:], grequests.Request(),
                                                  audience=os.getenv("AUTH_AUDIENCE"))
        except ValueError as exc:
            raise HTTPException(401, f"invalid token: {exc}") from exc
        email = claims.get("email", "")
    return {"email": email, "groups": _groups_for(email)}
