import time
from typing import Optional

import jwt
from fastapi import Cookie, HTTPException, Request, status

from config import get_jwt_secret, get_pin_hash, hash_pin

ALGORITHM = "HS256"
TOKEN_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days
COOKIE_NAME = "netpulse_token"


def verify_pin(pin: str) -> bool:
    return hash_pin(pin) == get_pin_hash()


def create_access_token() -> str:
    now = int(time.time())
    payload = {
        "sub": "netpulse_admin",
        "iat": now,
        "exp": now + TOKEN_TTL_SECONDS,
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, get_jwt_secret(), algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None


async def require_auth(
    request: Request,
    netpulse_token: Optional[str] = Cookie(default=None),
) -> dict:
    token = netpulse_token
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    payload = decode_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )
    return payload
