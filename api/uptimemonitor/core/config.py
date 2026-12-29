from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DB_HOST: str = Field(default="localhost")
    DB_USER: str = Field(default="postgres")
    DB_PORT: int = Field(default="5432")
    DB_PASSWORD: str
    DB_NAME: str
    TEST_DATABASE_URL: str | None = None

    allowed_origins: tuple[str, ...] = ()

    MAIL_TOKEN_KEY: SecretStr | None = None
    PUBLIC_URL: Literal["http://localhost:8000", "http://127.0.0.1:8000"] = "http://localhost:8000"
    SMTP_HOST: str = "127.0.0.1"
    SMTP_PORT: int = Field(default=1025, ge=1, le=65535)
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: SecretStr = SecretStr("")
    SMTP_FROM: str = "noreply@uptimemonitor.test"

    SMTP_SECURITY: Literal["plain", "ssl"] = "plain"
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    @property
    def database_url(self):
        return (
            f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )


settings = Settings()
