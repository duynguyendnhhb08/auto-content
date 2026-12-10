from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Mapping, Optional
from dotenv import load_dotenv

from app.models import AppSettings, PublicSettings

IS_SERVERLESS = bool(
    os.getenv("VERCEL")
    or os.getenv("VERCEL_ENV")
    or os.getenv("AWS_LAMBDA_FUNCTION_NAME")
)

if getattr(sys, "frozen", False):
    APP_ROOT = Path(sys.executable).resolve().parent
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", APP_ROOT))
else:
    APP_ROOT = Path(__file__).resolve().parent.parent
    RESOURCE_DIR = APP_ROOT

BASE_DIR = APP_ROOT
STATIC_DIR = RESOURCE_DIR / "static"

if IS_SERVERLESS:
    DATA_DIR = Path("/tmp/x-jp-radar-data")
else:
    DATA_DIR = APP_ROOT / "data"

DATA_DIR.mkdir(parents=True, exist_ok=True)
SETTINGS_FILE = DATA_DIR / "settings.json"
DB_FILE = DATA_DIR / "scanner.db"

load_dotenv(APP_ROOT / ".env")


def _mask(secret: str) -> str:
    if not secret:
        return ""
    if len(secret) <= 8:
        return "*" * len(secret)
    return f"{secret[:4]}...{secret[-4:]}"


def _is_placeholder(val: str) -> bool:
    u = val.strip().upper()
    if not u:
        return True
    placeholders = ("YOUR_", "YOUR-", "REPLACE_", "CHANGEME", "ENTER_", "PASTE_", "API_KEY_HERE", "EXAMPLE")
    return any(p in u for p in placeholders) or (u.startswith("<") and u.endswith(">"))


def has_active_x_api(s: AppSettings) -> bool:
    if s.x_provider == "twitterapi_io" and s.twitterapi_io_key:
        return True
    if s.x_provider == "x_official" and s.x_bearer_token:
        return True
    if s.x_provider == "rapidapi" and s.rapidapi_key:
        return True
    if s.x_provider == "apify" and s.apify_api_token:
        return True
    return False


def load_settings(headers: Optional[Mapping[str, str]] = None) -> AppSettings:
    file_data: dict = {}
    if SETTINGS_FILE.exists():
        try:
            file_data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except Exception:
            file_data = {}

    # Optional per-request headers (used on Vercel serverless where browser stores user API keys in localStorage)
    hdr_lower = {k.lower(): v for k, v in (headers or {}).items()} if headers else {}

    def pick(key: str, env_key: str, hdr_key: str = "", default: str = "", is_secret: bool = False) -> str:
        if hdr_key:
            hval = (hdr_lower.get(hdr_key) or "").strip()
            if hval and not (is_secret and _is_placeholder(hval)):
                return hval
        val = file_data.get(key)
        if val is not None and str(val).strip() != "":
            cleaned = str(val).strip()
            if not (is_secret and _is_placeholder(cleaned)):
                return cleaned
        env_val = os.getenv(env_key, default).strip()
        if is_secret and _is_placeholder(env_val):
            return ""
        return env_val

    return AppSettings(
        gemini_api_key=pick("gemini_api_key", "GEMINI_API_KEY", "x-cfg-gemini-key", "", is_secret=True),
        gemini_model=pick("gemini_model", "GEMINI_MODEL", "x-cfg-gemini-model", "gemini-3.1-flash-lite"),
        x_provider=pick("x_provider", "X_PROVIDER", "x-cfg-x-provider", "none"),
        twitterapi_io_key=pick("twitterapi_io_key", "TWITTERAPI_IO_KEY", "x-cfg-twitterapi-key", "", is_secret=True),
        x_bearer_token=pick("x_bearer_token", "X_BEARER_TOKEN", "x-cfg-x-bearer", "", is_secret=True),
        rapidapi_key=pick("rapidapi_key", "RAPIDAPI_KEY", "x-cfg-rapidapi-key", "", is_secret=True),
        rapidapi_host=pick("rapidapi_host", "RAPIDAPI_HOST", "x-cfg-rapidapi-host", "twitter241.p.rapidapi.com"),
        apify_api_token=pick("apify_api_token", "APIFY_API_TOKEN", "x-cfg-apify-token", "", is_secret=True),
    )


def save_settings(new_settings: AppSettings) -> AppSettings:
    current = load_settings()
    merged = current.model_dump()
    incoming = new_settings.model_dump()

    secret_keys = (
        "gemini_api_key",
        "twitterapi_io_key",
        "x_bearer_token",
        "rapidapi_key",
        "apify_api_token",
    )
    for key, val in incoming.items():
        if key in secret_keys:
            if val == "__CLEAR__":
                merged[key] = ""
            elif val and not val.endswith("..."):
                merged[key] = val.strip()
        else:
            if val is not None:
                merged[key] = str(val).strip()

    try:
        SETTINGS_FILE.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    return AppSettings(**merged)


def to_public_settings(s: AppSettings) -> PublicSettings:
    return PublicSettings(
        gemini_configured=bool(s.gemini_api_key),
        gemini_key_masked=_mask(s.gemini_api_key),
        gemini_model=s.gemini_model,
        x_provider=s.x_provider,
        x_api_ready=has_active_x_api(s),
        is_serverless=IS_SERVERLESS,
        twitterapi_io_configured=bool(s.twitterapi_io_key),
        x_bearer_configured=bool(s.x_bearer_token),
        rapidapi_configured=bool(s.rapidapi_key),
        rapidapi_host=s.rapidapi_host,
        apify_configured=bool(s.apify_api_token),
    )
