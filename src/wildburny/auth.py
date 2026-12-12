from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import select

from wildburny.request_models import DatabaseText
from wildburny.schema import users
from wildburny.shared import Actor

router = APIRouter(prefix="/api")
_bearer = HTTPBearer(auto_error=False)
_passwords = PasswordHash.recommended()
_issuer = "wildburny"
_audience = "wildburny-api"
_algorithm = "HS256"
_actor_columns = (
    users.c.id,
    users.c.username,
    users.c.display_name,
    users.c.role,
    users.c.department_id,
)


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: DatabaseText = Field(min_length=1, max_length=128)
    password: SecretStr = Field(min_length=1, max_length=1024)


class LoginResult(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: Actor


def hash_password(password: str) -> str:
    return _passwords.hash(password)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Authentication failed",
        headers={"WWW-Authenticate": "Bearer"},
    )


@router.post("/login")
def login(data: Login, request: Request, response: Response) -> LoginResult:
    secret = request.app.state.jwt_secret
    if not secret or len(secret.strip().encode()) < 32:
        raise HTTPException(status_code=503, detail="Service unavailable")

    query = select(*_actor_columns, users.c.password_hash).where(users.c.username == data.username)
    with request.app.state.db_engine.connect() as connection:
        row = connection.execute(query).mappings().one_or_none()

    password = data.password.get_secret_value()
    if row is None:
        hash_password(password)
        raise _unauthorized()
    try:
        valid = _passwords.verify(password, row["password_hash"])
    except (UnknownHashError, HashVerificationError):
        raise _unauthorized() from None
    if not valid:
        raise _unauthorized()

    actor = Actor(**{column.name: row[column] for column in _actor_columns})
    token = jwt.encode(
        {
            "sub": str(actor.id),
            "exp": datetime.now(UTC) + timedelta(minutes=15),
            "iss": _issuer,
            "aud": _audience,
        },
        secret,
        algorithm=_algorithm,
    )
    response.headers["Cache-Control"] = "no-store"
    return LoginResult(access_token=token, user=actor)


def current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Actor:
    secret = request.app.state.jwt_secret
    if credentials is None or not secret or len(secret.strip().encode()) < 32:
        raise _unauthorized()
    try:
        claims = jwt.decode(
            credentials.credentials,
            secret,
            algorithms=[_algorithm],
            issuer=_issuer,
            audience=_audience,
            options={"require": ["sub", "exp", "iss", "aud"], "strict_aud": True},
        )
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError, RecursionError):
        raise _unauthorized() from None
    if str(user_id) != claims["sub"] or not 1 <= user_id <= 2**63 - 1:
        raise _unauthorized()
    if type(claims["exp"]) is not int:
        raise _unauthorized()

    with request.app.state.db_engine.connect() as connection:
        query = select(*_actor_columns).where(users.c.id == user_id)
        row = connection.execute(query).mappings().one_or_none()
    if row is None:
        raise _unauthorized()
    return Actor(**row)


@router.get("/me")
def me(actor: Annotated[Actor, Depends(current_user)]) -> Actor:
    return actor
