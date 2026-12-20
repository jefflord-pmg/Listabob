import ipaddress
import secrets
import threading
import time
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.dependencies import SESSION_COOKIE, find_session, get_request_token, hash_token, utcnow
from app.config_store import load_config, verify_password
from app.database import get_db
from app.logger import get_logger
from app.models import AuthSession

router = APIRouter(prefix="/auth", tags=["auth"])
log = get_logger("listabob")

SESSION_LIFETIME = timedelta(days=90)


class LoginLimiter:
    """
    In-memory limit on failed logins. The per-client limit stops ordinary
    guessing; the higher total limit bounds guessing spread over many addresses.
    """

    def __init__(self, per_client: int = 5, total: int = 100, window_seconds: int = 900):
        self.per_client = per_client
        self.total = total
        self.window = window_seconds
        self._attempts: list[tuple[float, str]] = []
        self._lock = threading.Lock()

    def reserve(self, client: str) -> bool:
        """Count an attempt before checking it, so parallel guesses can't slip through."""
        now = time.monotonic()
        with self._lock:
            self._attempts = [a for a in self._attempts if now - a[0] < self.window]
            from_client = sum(1 for _, c in self._attempts if c == client)
            if from_client >= self.per_client or len(self._attempts) >= self.total:
                return False
            self._attempts.append((now, client))
            return True

    def clear(self, client: str) -> None:
        with self._lock:
            self._attempts = [a for a in self._attempts if a[1] != client]


login_limiter = LoginLimiter()


def get_client_id(request: Request) -> str:
    """Client address, trusting Cloudflare's header only from a local or private peer."""
    peer = request.client.host if request.client else "unknown"
    try:
        address = ipaddress.ip_address(peer)
    except ValueError:
        return peer
    if address.is_loopback or address.is_private:
        return request.headers.get("cf-connecting-ip", peer)
    return peer


def is_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"


class LoginRequest(BaseModel):
    password: str


class LoginResponse(BaseModel):
    token: str


class SessionResponse(BaseModel):
    authenticated: bool


@router.post("/login", response_model=LoginResponse)
def login(data: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Sign in. Sets the web app's cookie and returns a bearer token for API clients."""
    client = get_client_id(request)
    if not login_limiter.reserve(client):
        log.warning("Login blocked by rate limit for %s", client)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed logins. Try again in 15 minutes.",
            headers={"Retry-After": str(login_limiter.window)},
        )

    config = load_config()
    if not verify_password(data.password, config["password_hash"]):
        log.warning("Failed login from %s", client)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid password")

    login_limiter.clear(client)

    now = utcnow()
    db.query(AuthSession).filter(AuthSession.expires_at <= now).delete()
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(
        token_hash=hash_token(token),
        revoke_timestamp=config["revoke_timestamp"],
        created_at=now,
        expires_at=now + SESSION_LIFETIME,
    ))
    db.commit()

    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        secure=is_https(request),
        samesite="strict",
        path="/",
    )
    return LoginResponse(token=token)


@router.get("/session", response_model=SessionResponse)
def get_session(request: Request, db: Session = Depends(get_db)):
    """Tell the web app whether its cookie is still valid."""
    return SessionResponse(authenticated=find_session(get_request_token(request), db) is not None)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    """End the current session. Safe to call when already signed out."""
    session = find_session(get_request_token(request), db)
    if session:
        db.delete(session)
        db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
