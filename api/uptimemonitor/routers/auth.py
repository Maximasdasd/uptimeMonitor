from typing import Annotated

from fastapi import APIRouter, Depends, Response

from uptimemonitor.dependencies.users import (
    get_user_service,
    get_verification_service,
    require_allowed_origin,
    require_csrf,
    require_login_attempt,
)
from uptimemonitor.error_handlers import error_responses
from uptimemonitor.models.sessions_model import UserSession
from uptimemonitor.schemas.users_schemas import (
    LoginResponse,
    UserCreate,
    UserLogin,
    UserResponse,
    VerifyEmail,
)
from uptimemonitor.services.users import SessionInfo, UsersService
from uptimemonitor.services.verification import VerificationService

authrouter = APIRouter(dependencies=[Depends(require_allowed_origin)])
Verification = Annotated[VerificationService, Depends(get_verification_service)]
CurrentSession = Annotated[UserSession, Depends(require_csrf)]


@authrouter.post(
    "/register",
    response_model=UserResponse,
    status_code=201,
    responses=error_responses(403, 409, 422, 500, 503),
)
async def register(
    user_data: UserCreate, user_service: Annotated[UsersService, Depends(get_user_service)]
) -> UserResponse:
    return await user_service.register(user_data)


@authrouter.post(
    "/login",
    response_model=LoginResponse,
    dependencies=[Depends(require_login_attempt)],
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
    responses=error_responses(401, 403, 422, 500, 503),
)
async def logout(
    response: Response,
    user_service: Annotated[UsersService, Depends(get_user_service)],
    current: CurrentSession,
) -> None:
    await user_service.logout(current.session_id)
    response.delete_cookie("session_token", path="/", secure=True, httponly=True)


@authrouter.post("/verify-email", status_code=204, responses=error_responses(400, 403, 422, 503))
async def verify_email(data: VerifyEmail, service: Verification) -> None:
    await service.verify(data.token)


@authrouter.post(
    "/resend-verification",
    status_code=202,
    responses=error_responses(401, 403, 409, 429, 503),
)
async def resend_verification(current: CurrentSession, service: Verification) -> Response:
    await service.resend(current)
    return Response(status_code=202)
