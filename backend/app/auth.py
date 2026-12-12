"""Invite-only accounts: email + passcode, session in an httpOnly cookie (brief §19).

First sign-in: email + invite code + a new passcode (min 6 characters) creates the account.
Later sign-ins: email + passcode. Without auth (mock mode or SPEAKMARK_REQUIRE_AUTH=0) every
request uses a single local user.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app.config import get_settings
from app.db import AuthSession, Invite, User, engine, get_db, now

COOKIE = "sm_session"
SESSION_DAYS = 30
LOCAL_USER_ID = "local"

router = APIRouter(prefix="/api/auth", tags=["auth"])


def hash_passcode(passcode: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(passcode.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_passcode(passcode: str, stored: str) -> bool:
    try:
        _, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    expected = hash_passcode(passcode, bytes.fromhex(salt_hex)).split("$")[2]
    return hmac.compare_digest(expected, digest_hex)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_invite(db: Session, email: str) -> str:
    code = "-".join(secrets.token_hex(2).upper() for _ in range(3))
    db.add(Invite(code=code, email=email.lower().strip()))
    db.commit()
    return code


def local_user(db: Session) -> User:
    user = db.get(User, LOCAL_USER_ID)
    if user is None:
        user = User(id=LOCAL_USER_ID, email="local@localhost")
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def user_from_token(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    sess = db.get(AuthSession, _token_hash(token))
    if sess is None:
        return None
    expires = sess.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=now().tzinfo)
    if expires < now():
        return None
    return db.get(User, sess.user_id)


def resolve_user(db: Session, token: str | None) -> User | None:
    user = user_from_token(db, token)
    if user is None and not get_settings().require_auth:
        user = local_user(db)
    return user


def current_user(request: Request, db: Annotated[Session, Depends(get_db)]) -> User:
    user = resolve_user(db, request.cookies.get(COOKIE))
    if user is None:
        raise HTTPException(401, "Please sign in.")
    return user


def user_for_websocket(cookies: dict[str, str]) -> User | None:
    with Session(engine()) as db:
        return resolve_user(db, cookies.get(COOKIE))


CurrentUser = Annotated[User, Depends(current_user)]
Db = Annotated[Session, Depends(get_db)]


class LoginBody(BaseModel):
    email: str = Field(max_length=200)
    passcode: str = Field(min_length=6, max_length=200)
    invite_code: str | None = Field(default=None, max_length=40)


@router.post("/login")
def login(body: LoginBody, response: Response, db: Db) -> dict:
    email = body.email.lower().strip()
    user = db.exec(select(User).where(User.email == email)).first()
    if user is None:
        invite = db.get(Invite, (body.invite_code or "").strip().upper())
        if invite is None or invite.used_at is not None or invite.email != email:
            raise HTTPException(401, "Email, passcode or invite code not recognised.")
        user = User(
            id=secrets.token_hex(8), email=email, passcode_hash=hash_passcode(body.passcode)
        )
        invite.used_at = now()
        db.add(user)
        db.add(invite)
        db.commit()
    elif not verify_passcode(body.passcode, user.passcode_hash):
        raise HTTPException(401, "Email, passcode or invite code not recognised.")
    token = secrets.token_urlsafe(32)
    db.add(
        AuthSession(
            token_hash=_token_hash(token),
            user_id=user.id,
            expires_at=now() + timedelta(days=SESSION_DAYS),
        )
    )
    db.commit()
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        secure=get_settings().speakmark_cookie_secure,
        samesite="strict",
        max_age=SESSION_DAYS * 86400,
    )
    return {"user_id": user.id, "email": user.email}


@router.post("/logout")
def logout(request: Request, response: Response, db: Db) -> dict:
    token = request.cookies.get(COOKIE)
    if token and (sess := db.get(AuthSession, _token_hash(token))):
        db.delete(sess)
        db.commit()
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/me")
def me(request: Request, db: Db) -> dict:
    user = resolve_user(db, request.cookies.get(COOKIE))
    return {
        "signed_in": user is not None,
        "user_id": user.id if user else None,
        "email": user.email if user else None,
        "auth_required": get_settings().require_auth,
    }
