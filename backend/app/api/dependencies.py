import hashlib
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config_store import load_config
from app.database import get_db
from app.models import AuthSession

SESSION_COOKIE = "listabob_session"


def utcnow() -> datetime:
    """Naive UTC, matching how the database stores dates."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hash_token(token: str) -> str:
    """Only the hash is stored, so a leaked database or backup holds no usable tokens."""
    return hashlib.sha256(token.encode()).hexdigest()


def get_request_token(request: Request) -> str | None:
    """Bearer token (API clients) or session cookie (web app)."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and token.strip():
        return token.strip()
    return request.cookies.get(SESSION_COOKIE)


def find_session(token: str | None, db: Session) -> AuthSession | None:
    if not token:
        return None
    session = db.get(AuthSession, hash_token(token))
    if session is None or session.expires_at <= utcnow():
        return None
    if session.revoke_timestamp != load_config()["revoke_timestamp"]:
        return None
    return session


def require_auth(request: Request, db: Session = Depends(get_db)) -> None:
    """Reject the request unless it carries a valid session."""
    if find_session(get_request_token(request), db) is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
