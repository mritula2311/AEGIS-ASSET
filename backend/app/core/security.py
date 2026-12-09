"""Backend JWT authentication & role-based access control (RBAC) for AEGIS v3.1."""
from __future__ import annotations

import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

JWT_ALGORITHM = "HS256"
# Runtime ephemeral secret unless AEGIS_JWT_SECRET env var is set
JWT_SECRET = os.environ.get("AEGIS_JWT_SECRET") or secrets.token_urlsafe(32)
TOKEN_TTL_HOURS = 12

ROLE_RANK = {
    "Viewer": 1,
    "Reliability Engineer": 2,
    "Lead Reviewer": 3,
    "Platform Administrator": 4,
}


def _hash_pw(password: str, salt: str = "aegis-salt-v3") -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 50_000).hex()


# Demo credential directory (no secrets leaked in frontend; replaceable via DB/LDAP in production)
DEMO_USERS: dict[str, dict[str, Any]] = {
    "viewer": {
        "username": "viewer",
        "display_name": "Plant Observer",
        "role": "Viewer",
        "password_hash": _hash_pw(os.environ.get("AEGIS_DEMO_PASS_VIEWER", "aegis-viewer")),
    },
    "engineer": {
        "username": "engineer",
        "display_name": "Reliability Engineer",
        "role": "Reliability Engineer",
        "password_hash": _hash_pw(os.environ.get("AEGIS_DEMO_PASS_ENGINEER", "aegis-engineer")),
    },
    "lead": {
        "username": "lead",
        "display_name": "Lead Reviewer",
        "role": "Lead Reviewer",
        "password_hash": _hash_pw(os.environ.get("AEGIS_DEMO_PASS_LEAD", "aegis-lead")),
    },
    "admin": {
        "username": "admin",
        "display_name": "Platform Administrator",
        "role": "Platform Administrator",
        "password_hash": _hash_pw(os.environ.get("AEGIS_DEMO_PASS_ADMIN", "aegis-admin")),
    },
}

_bearer = HTTPBearer(auto_error=False)


def authenticate_user(username: str, password: str) -> dict[str, Any] | None:
    u = DEMO_USERS.get(username.strip().lower())
    if not u:
        return None
    if not secrets.compare_digest(_hash_pw(password), u["password_hash"]):
        return None
    return {"username": u["username"], "display_name": u["display_name"], "role": u["role"]}


def issue_access_token(user: dict[str, Any]) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user["username"],
        "name": user["display_name"],
        "role": user["role"],
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=TOKEN_TTL_HOURS)).timestamp()),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict[str, Any]:
    """Resolve authenticated principal from Bearer token or query token (for SSE/file download links)."""
    token = creds.credentials if creds else request.query_params.get("token")
    if not token:
        # Read-only anonymous Viewer session allowed on GET telemetry inspection; mutating routes require Engineer+
        return {"username": "anonymous_viewer", "display_name": "Viewer Session", "role": "Viewer", "authenticated": False}
    try:
        decoded = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return {
            "username": decoded["sub"],
            "display_name": decoded.get("name", decoded["sub"]),
            "role": decoded.get("role", "Viewer"),
            "authenticated": True,
        }
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired authentication token: {exc}",
        ) from exc


def require_min_role(min_role: str):
    min_rank = ROLE_RANK[min_role]

    def _guard(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        if ROLE_RANK.get(user["role"], 0) < min_rank:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires role `{min_role}` or higher (active role: `{user['role']}`).",
            )
        return user

    return _guard

