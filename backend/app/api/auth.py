from __future__ import annotations

import jwt
from fastapi import APIRouter, Depends, Header, HTTPException, status
from jwt import ExpiredSignatureError, InvalidTokenError
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.checkpoint.operator_auth import (
    AUTHORIZED_APPROVAL_ROLES,
    OfficerAuthError,
    issue_operator_token,
)
from app.config.settings import get_settings
from app.database.session import get_db
from app.models.user import User

router = APIRouter(prefix="/api/auth", tags=["operator-auth"])


class OperatorRead(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
    team: str
    can_approve: bool
    is_admin: bool = False


class OperatorTokenRequest(BaseModel):
    username: str


class LoginRequest(BaseModel):
    username: str
    password: str


class OperatorTokenResponse(BaseModel):
    token: str
    username: str
    full_name: str
    role: str
    team: str
    can_approve: bool
    is_admin: bool = False


@router.get("/operators", response_model=list[OperatorRead])
def list_operators(db: Session = Depends(get_db)) -> list[OperatorRead]:
    users = db.query(User).filter(User.is_active.is_(True)).order_by(User.id.asc()).all()
    return [
        OperatorRead(
            id=u.id,
            username=u.username,
            full_name=u.full_name,
            role=u.role,
            team=u.team,
            can_approve=u.role in AUTHORIZED_APPROVAL_ROLES,
            is_admin=u.role == "admin",
        )
        for u in users
    ]


@router.post("/operator-token", response_model=OperatorTokenResponse)
def create_operator_token(
    payload: OperatorTokenRequest,
    db: Session = Depends(get_db),
) -> OperatorTokenResponse:
    try:
        data = issue_operator_token(db, payload.username)
        return OperatorTokenResponse(**data, is_admin=data["role"] == "admin")
    except OfficerAuthError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/login", response_model=OperatorTokenResponse)
def login_operator(
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> OperatorTokenResponse:
    """Authenticate a synthetic operator account and return a signed JWT."""
    if not payload.password or len(payload.password.strip()) < 4:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )
    try:
        data = issue_operator_token(db, payload.username.strip())
        return OperatorTokenResponse(**data, is_admin=data["role"] == "admin")
    except OfficerAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc


@router.get("/me", response_model=OperatorRead)
def get_current_operator(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> OperatorRead:
    """Validate current operator JWT and return authenticated profile."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )
    token = authorization.split(" ", 1)[1].strip()
    try:
        decoded = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
    except ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session token has expired.",
        ) from exc
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid session token: {exc}",
        ) from exc

    if decoded.get("actor_type") != "human_operator":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid operator token type.",
        )

    username = str(decoded.get("username") or "")
    user = db.query(User).filter(User.username == username, User.is_active.is_(True)).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
        )

    return OperatorRead(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        team=user.team,
        can_approve=user.role in AUTHORIZED_APPROVAL_ROLES,
        is_admin=user.role == "admin",
    )
