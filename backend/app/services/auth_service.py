"""Authentication service: PBKDF2 password hashing, signed session tokens, optional Google OAuth."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import CompanyConfig, User

SESSION_COOKIE_NAME = "jeolsemiein_session"
SESSION_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days


def hash_password(password: str, salt: str | None = None) -> str:
    salt_hex = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_hex.encode("utf-8"), 120_000)
    return f"{salt_hex}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash or "$" not in stored_hash:
        return False
    salt_hex, expected_hex = stored_hash.split("$", 1)
    candidate = hash_password(password, salt_hex).split("$", 1)[1]
    return hmac.compare_digest(candidate, expected_hex)


def create_session_token(user_id: int, email: str) -> str:
    settings = get_settings()
    payload = {"uid": user_id, "email": email, "exp": int(time.time()) + SESSION_TTL_SECONDS}
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    sig = hmac.new(settings.app_secret_key.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def verify_session_token(token: str | None) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    raw, sig = token.rsplit(".", 1)
    settings = get_settings()
    expected = hmac.new(settings.app_secret_key.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def serialize_user(u: User) -> dict[str, Any]:
    return {
        "id": u.id,
        "email": u.email,
        "name": u.name,
        "role": u.role,
        "kind": u.kind,
        "color": u.avatar_color or "#0F766E",
        "avatarIcon": u.avatar_icon or "",
        "avatarImg": u.avatar_img or "",
    }


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    normalized = email.strip().lower()
    user = db.query(User).filter(User.email == normalized, User.is_active.is_(True)).first()
    if not user:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def create_oauth_state() -> str:
    settings = get_settings()
    ts = str(int(time.time()))
    nonce = secrets.token_urlsafe(12)
    body = f"{ts}.{nonce}"
    sig = hmac.new(settings.app_secret_key.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{body}.{sig}"


def verify_oauth_state(state: str | None) -> bool:
    if not state or state.count(".") != 2:
        return False
    ts_str, nonce, sig = state.split(".")
    settings = get_settings()
    expected = hmac.new(
        settings.app_secret_key.encode("utf-8"), f"{ts_str}.{nonce}".encode("utf-8"), hashlib.sha256
    ).hexdigest()[:24]
    if not hmac.compare_digest(sig, expected):
        return False
    try:
        return abs(int(time.time()) - int(ts_str)) <= 600
    except ValueError:
        return False


def get_google_oauth_credentials(db: Session | None, default_redirect_uri: str = "") -> dict[str, str]:
    settings = get_settings()
    cid = (settings.google_client_id or "").strip()
    csec = (settings.google_client_secret or "").strip()
    ruri = (settings.google_redirect_uri or "").strip()

    if db is not None:
        rows = {
            r.key: r.value
            for r in db.query(CompanyConfig)
            .filter(CompanyConfig.key.in_(["google_client_id", "google_client_secret", "google_redirect_uri"]))
            .all()
        }
        cid = cid or str(rows.get("google_client_id") or "").strip()
        csec = csec or str(rows.get("google_client_secret") or "").strip()
        ruri = ruri or str(rows.get("google_redirect_uri") or "").strip()

    return {
        "client_id": cid,
        "client_secret": csec,
        "redirect_uri": ruri or default_redirect_uri or "http://localhost:8000/api/auth/google/callback",
    }


def build_google_auth_url(db: Session | None = None, default_redirect_uri: str = "") -> str | None:
    creds = get_google_oauth_credentials(db, default_redirect_uri=default_redirect_uri)
    if not creds["client_id"] or not creds["client_secret"]:
        return None
    params = {
        "client_id": creds["client_id"],
        "redirect_uri": creds["redirect_uri"],
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "online",
        "prompt": "select_account",
        "state": create_oauth_state(),
    }
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)


async def exchange_google_code(db: Session, code: str, default_redirect_uri: str = "") -> User:
    creds = get_google_oauth_credentials(db, default_redirect_uri=default_redirect_uri)
    if not creds["client_id"] or not creds["client_secret"]:
        raise ValueError("Google OAuth Client ID or Secret is not configured.")
    async with httpx.AsyncClient(timeout=15.0) as client:
        token_resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": creds["client_id"],
                "client_secret": creds["client_secret"],
                "redirect_uri": creds["redirect_uri"],
                "grant_type": "authorization_code",
            },
        )
        token_resp.raise_for_status()
        access_token = token_resp.json()["access_token"]
        info_resp = await client.get(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        info_resp.raise_for_status()
        info = info_resp.json()

    email = str(info.get("email", "")).strip().lower()
    if not email:
        raise ValueError("Google profile did not include an email address.")
    name = str(info.get("name") or email.split("@")[0])
    sub = str(info.get("sub", ""))
    picture = str(info.get("picture", ""))

    user = db.query(User).filter(User.email == email).first()
    if not user:
        kind = "개인 Gmail" if email.endswith("@gmail.com") else "Google"
        user = User(
            email=email,
            name=name,
            role="대표자",
            kind=kind,
            password_hash="",
            avatar_color="#0F766E",
            avatar_img=picture,
            google_sub=sub,
            is_active=True,
        )
        db.add(user)
    else:
        if sub:
            user.google_sub = sub
        if picture and not user.avatar_img:
            user.avatar_img = picture
    db.commit()
    db.refresh(user)
    return user
