from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import config
from app.core.security import (
    SESSION_COOKIE,
    create_session_token,
    hash_password,
    login_throttle,
    require_admin,
    require_user,
    verify_password,
)
from app.database.connection import get_db
from app.database.models import User

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class LoginSchema(BaseModel):
    username: str
    password: str


class ChangePasswordSchema(BaseModel):
    current_password: str
    new_password: str


class CreateUserSchema(BaseModel):
    username: str
    password: str
    role: Optional[str] = "guard"


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/login")
def login(payload: LoginSchema, request: Request, response: Response, db: Session = Depends(get_db)):
    username = payload.username.strip()
    login_throttle.check(username, _client(request))
    user = db.query(User).filter(User.username == username).first()
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        login_throttle.fail(username, _client(request))
        raise HTTPException(status_code=401, detail="Invalid username or password")
    login_throttle.reset(username, _client(request))

    user.last_login_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()

    token = create_session_token(user.username, user.role)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        samesite="lax",
        secure=config.SESSION_COOKIE_SECURE,
        max_age=int(config.SESSION_TTL_HOURS * 3600),
        path="/",
    )
    # The token is also returned for API clients/scripts (send as Authorization: Bearer)
    return {"success": True, "user": user.to_dict(), "token": token}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"success": True}


@router.get("/me")
def me(session: dict = Depends(require_user), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == session["sub"]).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Login required")
    return user.to_dict()


@router.post("/change-password")
def change_password(payload: ChangePasswordSchema, session: dict = Depends(require_user), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == session["sub"]).first()
    if not user or not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if len(payload.new_password) < 8:
        raise HTTPException(status_code=400, detail="New password must be at least 8 characters")
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"success": True}


@router.post("/users")
def create_user(payload: CreateUserSchema, _admin: dict = Depends(require_admin), db: Session = Depends(get_db)):
    """Admins can add more operator accounts (e.g. one per security guard)."""
    username = payload.username.strip()
    if not username or len(payload.password) < 8:
        raise HTTPException(status_code=400, detail="Username required and password must be at least 8 characters")
    if payload.role not in ("admin", "guard"):
        raise HTTPException(status_code=400, detail="role must be admin or guard")
    if db.query(User).filter(User.username == username).first():
        raise HTTPException(status_code=400, detail="User already exists")
    user = User(username=username, password_hash=hash_password(payload.password), role=payload.role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user.to_dict()
