from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from uptimemonitor.core.config import settings
from uptimemonitor.core.exceptions import (
    ClientAddressError,
    InvalidOriginError,
    IpLoginLimitError,
    SessionNotFoundError,
)
from uptimemonitor.core.security import SecurityService
from uptimemonitor.db.database import get_async_session
from uptimemonitor.dependencies.security import get_security_service
from uptimemonitor.models.sessions_model import UserSession
from uptimemonitor.models.users_model import User
from uptimemonitor.repositories.login_attempts import LoginAttemptRepository
from uptimemonitor.repositories.login_failures import LoginFailureRepository
from uptimemonitor.repositories.session import SessionRepository
from uptimemonitor.repositories.users import UserRepository
from uptimemonitor.services.users import UsersService


def get_user_repository(
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> UserRepository:
    return UserRepository(session)


def get_session_repository(
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> SessionRepository:
    return SessionRepository(session)


def get_login_failure_repository(
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> LoginFailureRepository:
    return LoginFailureRepository(session)


def get_user_service(
    user_repository: Annotated[UserRepository, Depends(get_user_repository)],
    security: Annotated[SecurityService, Depends(get_security_service)],
    session_repository: Annotated[SessionRepository, Depends(get_session_repository)],
    login_failure: Annotated[LoginFailureRepository, Depends(get_login_failure_repository)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> UsersService:
    return UsersService(
        user_repository=user_repository,
        security=security,
        session_repository=session_repository,
        login_failure=login_failure,
        session=session,
    )


async def get_current_user(
    request: Request,
    user_service: Annotated[UsersService, Depends(get_user_service)],
    security: Annotated[SecurityService, Depends(get_security_service)],
) -> tuple[User, UserSession]:
    token = request.cookies.get("session_token")
    if not token:
        raise SessionNotFoundError()
    hash_token = security.hash_token(token)
    user, user_session = await user_service.get_current_user(hash_token)
    return user, user_session


def require_allowed_origin(
    origin: Annotated[str | None, Header(alias="Origin")] = None,
) -> None:
    if origin not in settings.allowed_origins:
        raise InvalidOriginError()


def get_login_attempt_repository(
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> LoginAttemptRepository:
    return LoginAttemptRepository(session)


async def require_login_attempt(
    request: Request,
    repository: Annotated[LoginAttemptRepository, Depends(get_login_attempt_repository)],
) -> None:
    if request.client is None:
        raise ClientAddressError()
    if not await repository.try_record_attempt(request.client.host):
        raise IpLoginLimitError()
