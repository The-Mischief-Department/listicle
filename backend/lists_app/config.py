"""Settings read from the environment. Every module reads the same names."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


ROLE_FULL = "full"
ROLE_FAMILY = "family"


@dataclass(frozen=True)
class UserSeed:
    email: str
    name: str
    role: str = ROLE_FULL
    gifts: bool = False


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", "sqlite:///./lists-dev.db"))
    # Shared secret between lists-web and the module pods.
    internal_token: str = field(default_factory=lambda: _env("INTERNAL_TOKEN"))
    # Cloudflare Access: team domain (e.g. "example.cloudflareaccess.com") and the app's AUD tag.
    access_team_domain: str = field(default_factory=lambda: _env("ACCESS_TEAM_DOMAIN"))
    access_aud: str = field(default_factory=lambda: _env("ACCESS_AUD"))
    # Local development only: act as this email without Cloudflare Access.
    dev_user_email: str = field(default_factory=lambda: _env("DEV_USER_EMAIL"))
    # "email:Name[:flags],..." -> seeded into core.users at gateway start. Flags, joined with "+":
    #   gifts   also on the Christmas gift lists
    #   family  sees only the Christmas gift lists (implies gifts)
    users: str = field(default_factory=lambda: _env("LISTS_USERS"))
    google_places_key: str = field(default_factory=lambda: _env("GOOGLE_PLACES_KEY"))
    places_url: str = field(default_factory=lambda: _env("PLACES_URL", "http://places-api:8000"))
    wish_url: str = field(default_factory=lambda: _env("WISH_URL", "http://wish-api:8000"))
    shopping_url: str = field(default_factory=lambda: _env("SHOPPING_URL", "http://shopping-api:8000"))
    static_dir: str = field(default_factory=lambda: _env("STATIC_DIR", "/app/static"))

    def parsed_users(self) -> list[UserSeed]:
        out = []
        for chunk in self.users.split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            email, _, rest = chunk.partition(":")
            name, _, raw_flags = rest.partition(":")
            email = email.strip().lower()
            flags = {f.strip().lower() for f in raw_flags.split("+") if f.strip()}
            unknown = flags - {"gifts", "family"}
            if unknown:
                raise ValueError(f"LISTS_USERS: unknown flag(s) {sorted(unknown)} for {email}")
            role = ROLE_FAMILY if "family" in flags else ROLE_FULL
            out.append(UserSeed(email, (name or email.split("@")[0]).strip(), role,
                                role == ROLE_FAMILY or "gifts" in flags))
        return out


def get_settings() -> Settings:
    return Settings()
