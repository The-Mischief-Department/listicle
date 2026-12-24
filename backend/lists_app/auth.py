"""Who is calling.

lists-web is the only service the tunnel reaches. It verifies the Cloudflare
Access JWT, checks the email against core.users, and forwards the request to a
module pod with two headers: X-Internal-Token (shared secret) and X-Lists-User.
Module pods trust only those two headers.
"""
from __future__ import annotations

import hmac
import logging
import time

import httpx
import jwt
from fastapi import HTTPException, Request

from .config import Settings

log = logging.getLogger(__name__)

USER_HEADER = "X-Lists-User"
TOKEN_HEADER = "X-Internal-Token"
ACCESS_JWT_HEADER = "Cf-Access-Jwt-Assertion"


class AccessVerifier:
    """Verifies Cloudflare Access JWTs against the team's public keys."""

    def __init__(self, team_domain: str, aud: str, ttl: int = 3600):
        self.team_domain = team_domain.removeprefix("https://").rstrip("/")
        self.aud = aud
        self.ttl = ttl
        self._keys: dict[str, object] = {}
        self._fetched = 0.0

    @property
    def issuer(self) -> str:
        return f"https://{self.team_domain}"

    def _load_keys(self) -> None:
        resp = httpx.get(f"{self.issuer}/cdn-cgi/access/certs", timeout=10)
        resp.raise_for_status()
        keys = {}
        for k in resp.json().get("keys", []):
            keys[k["kid"]] = jwt.algorithms.RSAAlgorithm.from_jwk(k)
        self._keys = keys
        self._fetched = time.time()

    def email(self, token: str) -> str:
        try:
            kid = jwt.get_unverified_header(token).get("kid")
        except jwt.PyJWTError as exc:
            raise HTTPException(401, "bad Access token") from exc
        if kid not in self._keys or time.time() - self._fetched > self.ttl:
            self._load_keys()
        key = self._keys.get(kid)
        if key is None:
            raise HTTPException(401, "unknown Access key")
        try:
            claims = jwt.decode(token, key=key, algorithms=["RS256"], audience=self.aud, issuer=self.issuer)
        except jwt.PyJWTError as exc:
            raise HTTPException(401, "invalid Access token") from exc
        email = (claims.get("email") or "").lower()
        if not email:
            raise HTTPException(403, "Access token has no email")
        return email


def gateway_email(request: Request, settings: Settings, verifier: AccessVerifier | None) -> str:
    """Email of the person calling lists-web, or an HTTP error."""
    if settings.dev_user_email:
        return settings.dev_user_email.lower()
    if verifier is None:
        raise HTTPException(503, "Access is not configured (ACCESS_TEAM_DOMAIN / ACCESS_AUD)")
    token = request.headers.get(ACCESS_JWT_HEADER) or request.cookies.get("CF_Authorization")
    if not token:
        raise HTTPException(401, "not signed in through Cloudflare Access")
    return verifier.email(token)


def module_user(request: Request, settings: Settings) -> str:
    """Caller of a module pod: lists-web, maps-sync, or later HouseholdHub."""
    if settings.dev_user_email and not settings.internal_token:
        return settings.dev_user_email.lower()
    token = request.headers.get(TOKEN_HEADER, "")
    if not settings.internal_token or not hmac.compare_digest(token, settings.internal_token):
        raise HTTPException(401, "internal token missing or wrong")
    user = request.headers.get(USER_HEADER, "").strip().lower()
    if not user:
        raise HTTPException(400, f"{USER_HEADER} header required")
    return user


def current_user(request: Request) -> str:
    """FastAPI dependency for module routes."""
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(401, "not authenticated")
    return user
