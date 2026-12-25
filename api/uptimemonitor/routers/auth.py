import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response

from uptimemonitor.core.exceptions import InvalidCsrfTokenError
from uptimemonitor.dependencies.users import (
    get_current_user,
    get_user_service,
    require_allowed_origin,
    require_login_attempt,
)
from uptimemonitor.error_handlers import error_responses
from uptimemonitor.models.sessions_model import UserSession
from uptimemonitor.models.users_model import User
from uptimemonitor.schemas.users_schemas import LoginResponse, UserCreate, UserLogin, UserResponse
from uptimemonitor.services.users import SessionInfo, UsersService

authrouter = APIRouter()


@authrouter.post(
    "/register",
    response_model=UserResponse,
    status_code=201,
    dependencies=[Depends(require_allowed_origin)],
    responses=error_responses(403, 409, 422, 500, 503),
)
async def register(
    user_data: UserCreate, user_service: Annotated[UsersService, Depends(get_user_service)]
) -> UserResponse:
    return await user_service.register(user_data)


@authrouter.post(
    "/login",
    response_model=LoginResponse,
    dependencies=[Depends(require_allowed_origin), Depends(require_login_attempt)],
    responses=error_responses(400, 401, 403, 422, 429, 500, 503),
)
async def login(
    user_data: UserLogin,
    response: Response,
    user_service: Annotated[UsersService, Depends(get_user_service)],
) -> LoginResponse:
    result: SessionInfo = await user_service.login(user_data)
    response.set_cookie(
        "session_token",
        result.session_token,
        expires=result.expires_at,
        secure=True,
        httponly=True,
        samesite="lax",
    )
    return LoginResponse(user=result.user, csrf_token=result.csrf_token)


@authrouter.post(
    "/logout",
    status_code=204,
    dependencies=[Depends(require_allowed_origin)],
    responses=error_responses(401, 403, 422, 500, 503),
)
async def logout(
    response: Response,
    user_service: Annotated[UsersService, Depends(get_user_service)],
    current: Annotated[tuple[User, UserSession], Depends(get_current_user)],
    csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> None:
    _, user_session = current
    if not csrf_token or not secrets.compare_digest(
        user_session.csrf_token.encode(), csrf_token.encode()
    ):
        raise InvalidCsrfTokenError()
    await user_service.logout(user_session.session_id)
    response.delete_cookie("session_token", path="/")
