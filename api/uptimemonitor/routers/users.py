from typing import Annotated

from fastapi import APIRouter, Depends

from uptimemonitor.dependencies.users import get_current_user
from uptimemonitor.error_handlers import error_responses
from uptimemonitor.models.sessions_model import UserSession
from uptimemonitor.models.users_model import User
from uptimemonitor.schemas.users_schemas import MeResponse, UserResponse

usersrouter = APIRouter()


@usersrouter.get("/me", response_model=MeResponse, responses=error_responses(401, 500, 503))
async def me(
    current: Annotated[tuple[User, UserSession], Depends(get_current_user)],
) -> MeResponse:
    user, user_session = current

    return MeResponse(
        user=UserResponse.model_validate(user),
        csrf_token=user_session.csrf_token,
        email_verified=user.email_verified_at is not None,
    )
