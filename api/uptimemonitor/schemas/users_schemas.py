from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    PositiveInt,
    TypeAdapter,
    field_validator,
)


def normalize_email(value: str) -> str:
    return value.strip().lower()


class UserCreate(BaseModel):
    @field_validator("email")
    def normalize_email_field(cls, value: str) -> str:
        return normalize_email(value)

    username: str = Field(min_length=3, max_length=100, pattern=r"^[^@]+$")
    email: EmailStr = Field(min_length=3, max_length=255)
    password: str = Field(min_length=12, max_length=128)


class UserResponse(BaseModel):
    username: str
    email: EmailStr
    model_config = ConfigDict(from_attributes=True)
    user_id: PositiveInt
    created_at: datetime
    email_verified_at: datetime | None
    role_id: int


class UserLogin(BaseModel):
    @field_validator("login")
    def normalize_if_email_field(cls, value: str) -> str:
        if "@" in value:
            email = TypeAdapter(EmailStr).validate_python(value)
            return normalize_email(email)
        return value

    login: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class LoginResponse(BaseModel):
    user: UserResponse
    csrf_token: str


class MeResponse(BaseModel):
    user: UserResponse
    csrf_token: str
    email_verified: bool
    verification_delivery: str | None


class VerifyEmail(BaseModel):
    token: str = Field(min_length=1, max_length=128)
