"""App factories: one per pod role, plus "all" for local development."""
from __future__ import annotations

import logging
import os
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy import select

from . import db as dbm
from .auth import TOKEN_HEADER, USER_HEADER, AccessVerifier, gateway_email, module_user
from .config import ROLE_FAMILY, ROLE_FULL, Settings, get_settings
from .core.models import TABLES as CORE_TABLES, User
from .places.api import router as places_router
from .places.google import PlacesClient
from .places.maps_list import MapsListClient
from .places.models import TABLES as PLACES_TABLES
from .shopping.api import router as shopping_router
from .shopping.models import TABLES as SHOPPING_TABLES
from .wish.api import router as wish_router
from .wish.gifts import router as gifts_router
from .wish.models import TABLES as WISH_TABLES

log = logging.getLogger("lists")

MODULES = {
    "places": ("places", PLACES_TABLES, [places_router]),
    "wish": ("wish", WISH_TABLES, [wish_router, gifts_router]),
    "shopping": ("shopping", SHOPPING_TABLES, [shopping_router]),
}

# /api/<prefix> -> the module pod that serves it. Gift lists live in wish-api.
ROUTE_MODULE = {"places": "places", "wish": "wish", "gifts": "wish", "shopping": "shopping"}

# What a "family" user may call: who they are, and the gift lists. Nothing else.
FAMILY_PATHS = ("/api/me", "/api/gifts")


def _under(path: str, prefixes: tuple[str, ...]) -> bool:
    return any(path == p or path.startswith(p + "/") for p in prefixes)


def path_allowed(user: User, path: str) -> bool:
    """Role check at lists-web, before anything reaches a module."""
    # Dot segments, empty segments, backslashes and leftover %-escapes could make the proxied URL
    # land on another module.
    if "\\" in path or "%" in path or any(seg in (".", "..") for seg in path.split("/")) or "//" in path:
        return False
    if _under(path, ("/api/gifts",)) and not user.gifts:
        return False
    if user.role == ROLE_FAMILY:
        return _under(path, FAMILY_PATHS)
    return user.role == ROLE_FULL


def _health(app: FastAPI) -> None:
    @app.get("/healthz", include_in_schema=False)
    def healthz():
        return {"ok": True}


def _attach_places_clients(app: FastAPI, settings: Settings) -> None:
    app.state.places_client = PlacesClient(settings.google_places_key)
    app.state.maps_list_client = MapsListClient()


def create_module_app(module: str, settings: Settings | None = None) -> FastAPI:
    """A module pod (places-api, wish-api, shopping-api). Trusts only lists-web's headers."""
    settings = settings or get_settings()
    schema, tables, routers = MODULES[module]
    dbm.init_engine(settings.database_url)
    dbm.create_schema(schema, tables)
    app = FastAPI(title=f"lists {module}", docs_url=None, redoc_url=None)
    if module == "places":
        _attach_places_clients(app, settings)

    @app.middleware("http")
    async def internal_auth(request: Request, call_next):
        if request.url.path.startswith("/api/"):
            try:
                request.state.user = module_user(request, settings)
            except HTTPException as exc:
                return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
        return await call_next(request)

    for router in routers:
        app.include_router(router)
    _health(app)
    return app


def seed_users(settings: Settings) -> None:
    with dbm.session_scope() as s:
        for seed in settings.parsed_users():
            user = s.scalar(select(User).where(User.email == seed.email))
            if user is None:
                user = User(email=seed.email, created_by="seed")
                s.add(user)
            # LISTS_USERS is the source of truth for names, roles and the gift group.
            user.display_name, user.role, user.gifts, user.updated_by = seed.name, seed.role, seed.gifts, "seed"
        s.commit()


def create_gateway_app(mode: str = "web", settings: Settings | None = None) -> FastAPI:
    """lists-web: the PWA, auth, and either proxying (web) or the modules in-process (all)."""
    settings = settings or get_settings()
    dbm.init_engine(settings.database_url)
    dbm.create_schema("core", CORE_TABLES)
    if mode == "all":
        for schema, tables, _ in MODULES.values():
            dbm.create_schema(schema, tables)
    seed_users(settings)

    verifier = None
    if settings.access_team_domain and settings.access_aud:
        verifier = AccessVerifier(settings.access_team_domain, settings.access_aud)
    elif not settings.dev_user_email:
        log.warning("ACCESS_TEAM_DOMAIN/ACCESS_AUD not set: every /api call will get 503")

    app = FastAPI(title="lists", docs_url=None, redoc_url=None)
    app.state.settings = settings

    def allowed(email: str) -> User | None:
        with dbm.session_scope() as s:
            return s.scalar(select(User).where(User.email == email))

    @app.middleware("http")
    async def access_auth(request: Request, call_next):
        if request.url.path.startswith("/api/"):
            try:
                email = gateway_email(request, settings, verifier)
            except HTTPException as exc:
                return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
            user = allowed(email)
            if user is None:
                return JSONResponse({"detail": f"{email} is not on the Lists user list"}, status_code=403)
            if not path_allowed(user, request.url.path):
                return JSONResponse({"detail": "not available for your account"}, status_code=403)
            request.state.user = email
            request.state.account = user
        return await call_next(request)

    @app.get("/api/me")
    def me(request: Request):
        account: User = request.state.account
        with dbm.session_scope() as s:
            stmt = select(User).order_by(User.id)
            if account.role == ROLE_FAMILY:
                stmt = stmt.where(User.gifts.is_(True))
            users = s.scalars(stmt).all()
            return {
                "email": request.state.user,
                "role": account.role,
                "gifts": account.gifts,
                "users": [{"email": u.email, "display_name": u.display_name, "gifts": u.gifts} for u in users],
                "google_places": bool(settings.google_places_key) and account.role == ROLE_FULL,
            }

    if mode == "all":
        _attach_places_clients(app, settings)
        for _, _, routers in MODULES.values():
            for router in routers:
                app.include_router(router)
    else:
        urls = {"places": settings.places_url, "wish": settings.wish_url, "shopping": settings.shopping_url}
        upstreams = {prefix: urls[mod] for prefix, mod in ROUTE_MODULE.items()}
        app.state.proxy_client = httpx.AsyncClient(timeout=60)

        @app.api_route("/api/{module}/{path:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE"])
        @app.api_route("/api/{module}", methods=["GET", "POST"])
        async def proxy(module: str, request: Request, path: str = ""):
            base = upstreams.get(module)
            if not base:
                raise HTTPException(404, "unknown module")
            url = f"{base.rstrip('/')}/api/{module}" + (f"/{path}" if path else "")
            headers = {k: v for k, v in request.headers.items()
                       if k.lower() in ("content-type", "accept")}
            headers[TOKEN_HEADER] = settings.internal_token
            headers[USER_HEADER] = request.state.user
            try:
                upstream = await request.app.state.proxy_client.request(request.method, url, params=request.query_params,
                                                content=await request.body(), headers=headers)
            except httpx.HTTPError as exc:
                log.error("upstream %s failed: %s", module, exc)
                raise HTTPException(502, f"{module} service unavailable") from exc
            keep = {k: v for k, v in upstream.headers.items() if k.lower() == "content-type"}
            return Response(upstream.content, status_code=upstream.status_code, headers=keep)

    _health(app)
    _mount_spa(app, Path(settings.static_dir))
    return app


def _mount_spa(app: FastAPI, static: Path) -> None:
    """Serve the built PWA; unknown paths fall back to index.html for client routing."""

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        if not static.is_dir():
            return JSONResponse({"detail": "frontend not built"}, status_code=404)
        target = (static / path).resolve()
        if path and target.is_file() and static.resolve() in target.parents:
            headers = {"Cache-Control": "no-cache"} if target.name in ("sw.js", "manifest.webmanifest") else {}
            return FileResponse(target, headers=headers)
        return FileResponse(static / "index.html", headers={"Cache-Control": "no-cache"})


def run_sync(settings: Settings | None = None) -> int:
    """maps-sync CronJob: import new places from every shared Google Maps list."""
    from .places import service
    from .places.models import MapsSyncSource

    settings = settings or get_settings()
    dbm.init_engine(settings.database_url)
    dbm.create_schema("places", PLACES_TABLES)
    gclient = PlacesClient(settings.google_places_key)
    mclient = MapsListClient()
    failures = 0
    with dbm.session_scope() as s:
        sources = s.scalars(select(MapsSyncSource).order_by(MapsSyncSource.id)).all()
        for src in sources:
            added = service.run_sync_source(s, gclient, mclient, src)
            log.info("source %s (%s): status=%s added=%s", src.id, src.list_name, src.last_status, added)
            failures += src.last_status == "error"
    return 1 if failures else 0


def port() -> int:
    return int(os.environ.get("PORT", "8000"))
