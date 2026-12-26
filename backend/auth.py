"""OdysAI password and session helpers."""
import os
from datetime import datetime, timezone, timedelta

import bcrypt
import jwt
from fastapi import Request, HTTPException

from database import get_conn

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_DAYS = 7
ACCESS_TOKEN_MAX_AGE = ACCESS_TOKEN_DAYS * 24 * 60 * 60
COOKIE_NAME = "access_token"


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))


def signing_secret() -> str:
    value = os.environ.get("JWT_SECRET", "")
    if not value.strip():
        raise RuntimeError("Set JWT_SECRET in backend/.env before starting OdysAI.")
    return value


def create_access_token(user_id: int, email: str) -> str:
    payload = {
        "sub": str(user_id),
        "email": email,
        "exp": datetime.now(timezone.utc) + timedelta(days=ACCESS_TOKEN_DAYS),
        "type": "access",
    }
    return jwt.encode(payload, signing_secret(), algorithm=JWT_ALGORITHM)


def _cookie_options() -> dict:
    # Both issuing and deleting a cookie need the same scope.
    local_http = os.getenv("ODYS_LOCAL_HTTP") == "1"
    return {
        "httponly": True,
        "secure": not local_http,
        "samesite": "lax" if local_http else "none",
        "path": "/",
    }


def set_auth_cookie(response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=ACCESS_TOKEN_MAX_AGE,
        **_cookie_options(),
    )


def clear_auth_cookie(response) -> None:
    response.delete_cookie(COOKIE_NAME, **_cookie_options())


async def get_current_user(request: Request) -> dict:
    # Prefer the httpOnly cookie; fall back to Authorization header for tooling/tests.
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(token, signing_secret(), algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

    conn = get_conn()
    row = conn.execute(
        "SELECT user_id, full_name, email FROM users WHERE user_id = ?",
        (int(payload["sub"]),),
    ).fetchone()
    conn.close()
    if row is None:
        raise HTTPException(status_code=401, detail="User not found")
    return dict(row)
