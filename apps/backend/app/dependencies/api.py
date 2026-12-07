"""FastAPI dependencies shared by controllers: authentication, pagination and access to app-wide objects."""
import hmac
from dataclasses import dataclass

from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker

from app.exceptions.api import ApiError

_bearer = HTTPBearer(auto_error=False)
MAX_LIMIT = 200


def require_token(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> None:
    expected: str = request.app.state.api_token
    supplied = credentials.credentials if credentials else ""
    # Constant-time comparison; the token is never logged or echoed (docs/11). An empty expected token (app not
    # started) never matches, not even an empty header.
    if not expected or not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise ApiError(401, "token_invalid", "missing or invalid bearer token")


@dataclass(frozen=True)
class Pagination:
    limit: int
    offset: int


def pagination(
    limit: int = Query(50, ge=1, le=MAX_LIMIT), offset: int = Query(0, ge=0)
) -> Pagination:
    return Pagination(limit, offset)


def session_factory(request: Request) -> sessionmaker[Session]:
    return request.app.state.session_factory
