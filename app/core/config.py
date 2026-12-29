"""Application settings loaded from environment variables (or a local .env file)."""

from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MAX_TOKEN_MINUTES = 365 * 24 * 60
# Tokens are signed with SECRET_KEY, a shared secret: the asymmetric algorithms need a key pair instead.
JWT_ALGORITHMS = ("HS256", "HS384", "HS512")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "HelpDesk Pro"
    api_prefix: str = "/api/v1"
    # Used to group daily metrics by the support team's local calendar day.
    timezone: str = "America/Argentina/Buenos_Aires"

    database_url: str = "sqlite:///./helpdesk.db"

    secret_key: str = "dev-only-secret-key-change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 8 * 60
    bcrypt_rounds: int = 12

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        # Fail at startup: otherwise the API boots fine and every metrics request answers 500.
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError, OSError):  # OSError: a folder like "America"
            raise ValueError(
                f"Zona horaria desconocida: {value!r}. Usá un nombre IANA como America/Argentina/Buenos_Aires"
            ) from None
        return value

    @field_validator("secret_key")
    @classmethod
    def _secret_key_is_set(cls, value: str) -> str:
        # "SECRET_KEY=" in .env replaces the default with an empty key: every login answered 500.
        # A key of only spaces did sign tokens, but anyone can guess it and forge them.
        if not value.strip():
            raise ValueError("SECRET_KEY está vacía: definí un valor largo y aleatorio")
        return value

    @field_validator("jwt_algorithm")
    @classmethod
    def _supported_jwt_algorithm(cls, value: str) -> str:
        # PyJWT rejects anything else, but only when signing: every login answered 500.
        if value not in JWT_ALGORITHMS:
            options = ", ".join(JWT_ALGORITHMS)
            raise ValueError(f"JWT_ALGORITHM tiene que ser {options} (se recibió {value!r})")
        return value

    @field_validator("bcrypt_rounds")
    @classmethod
    def _valid_bcrypt_rounds(cls, value: int) -> int:
        # bcrypt rejects anything else, but only when hashing: creating users would answer 500.
        if not 4 <= value <= 31:
            raise ValueError(f"BCRYPT_ROUNDS tiene que estar entre 4 y 31 (se recibió {value})")
        return value

    @field_validator("access_token_expire_minutes")
    @classmethod
    def _positive_token_lifetime(cls, value: int) -> int:
        # A token that is already expired when issued: login works and every request answers 401.
        if value < 1:
            raise ValueError(f"ACCESS_TOKEN_EXPIRE_MINUTES tiene que ser mayor que cero (se recibió {value})")
        # A huge lifetime overflowed the expiry date (OverflowError) and every login answered 500.
        if value > MAX_TOKEN_MINUTES:
            raise ValueError(
                f"ACCESS_TOKEN_EXPIRE_MINUTES puede ser como mucho {MAX_TOKEN_MINUTES} (un año); "
                f"se recibió {value}"
            )
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
