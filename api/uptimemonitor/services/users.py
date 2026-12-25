import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from uptimemonitor.core.exceptions import (
    AccountLoginLimitError,
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    SessionNotFoundError,
    UsernameAlreadyExistsError,
    UserNotFoundError,
)
from uptimemonitor.core.security import SecurityService
from uptimemonitor.models.sessions_model import UserSession
from uptimemonitor.models.users_model import User
from uptimemonitor.repositories.login_failures import LoginFailureRepository
from uptimemonitor.repositories.session import SessionRepository
from uptimemonitor.repositories.users import UserRepository
from uptimemonitor.schemas.users_schemas import UserCreate, UserLogin, UserResponse


@dataclass(frozen=True)
class SessionInfo:
    user: UserResponse
    session_token: str = field(repr=False)
    csrf_token: str = field(repr=False)
    expires_at: datetime


class UsersService:
    def __init__(
        self,
        session: AsyncSession,
        user_repository: UserRepository,
        security: SecurityService,
        session_repository: SessionRepository,
        login_failure: LoginFailureRepository,
    ):
        self.user_repository = user_repository
        self.security = security
        self.session_repository = session_repository
        self.login_failure = login_failure
        self.session = session

    async def register(self, user_data: UserCreate) -> UserResponse:
        check_username = await self.user_repository.get_by_username(user_data.username)
        check_email = await self.user_repository.get_by_email(user_data.email)
        if check_email is not None:
            raise EmailAlreadyExistsError()
        if check_username is not None:
            raise UsernameAlreadyExistsError()
        password_hash = await run_in_threadpool(self.security.hash_password, user_data.password)
        try:
            user = await self.user_repository.register(
                user_data.username, user_data.email, password_hash
            )
        except IntegrityError as exc:
            constraint_name = getattr(exc.orig.__cause__, "constraint_name", None)
            if constraint_name == "uq_user_username":
                raise UsernameAlreadyExistsError() from exc
            if constraint_name == "uq_user_email":
                raise EmailAlreadyExistsError() from exc
            raise
        return UserResponse.model_validate(user)

    def get_account_key(self, user: User | None, login: str) -> str:
        if user is not None:
            return f"user:{user.user_id}"
        login_hash = hashlib.sha256(login.encode()).hexdigest()
        return f"login:{login_hash}"

    async def authenticate(self, user_data: UserLogin) -> User:
        async with self.session.begin():
            # транказцию открываю в сервисе изза того чтобы блокировка постри понимала когда переставать работать
            if "@" in user_data.login:
                user = await self.user_repository.get_by_email(user_data.login)
            else:
                user = await self.user_repository.get_by_username(user_data.login)
            account_key = self.get_account_key(user, user_data.login)
            await self.login_failure.lock_account(account_key)
            now = await self.login_failure.current_time()
            failure = await self.login_failure.count_recent(account_key, now - timedelta(minutes=5))
            if user is not None:
                password_hash = user.password_hash
            else:
                password_hash = self.security.dummy_password_hash
            if failure >= 5:
                raise AccountLoginLimitError()
            check_password = await run_in_threadpool(
                self.security.verify_password, user_data.password, password_hash
            )
            if user is not None and check_password:
                return user
            self.login_failure.record_failure(account_key, now)
        raise InvalidCredentialsError

    async def login(self, user_data: UserLogin) -> SessionInfo:
        user: User = await self.authenticate(user_data)
        expires_at = datetime.now(UTC) + timedelta(hours=12)
        csrf_token = self.security.generate_token()
        token = self.security.generate_token()
        token_hash = self.security.hash_token(token)
        await self.session_repository.create(user.user_id, token_hash, csrf_token, expires_at)
        user_response = UserResponse.model_validate(user)
        return SessionInfo(
            user=user_response,
            session_token=token,
            csrf_token=csrf_token,
            expires_at=expires_at,
        )

    async def get_current_user(self, token_hash: str) -> tuple[User, UserSession]:
        user_session = await self.session_repository.get_active_by_token_hash(token_hash)
        if user_session is None:
            raise SessionNotFoundError()
        user = await self.user_repository.get_by_id(user_session.user_id)
        if user is None:
            raise UserNotFoundError()
        return user, user_session

    async def logout(self, session_id: int) -> None:
        await self.session_repository.revoke(session_id)
