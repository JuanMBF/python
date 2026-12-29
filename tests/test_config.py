import pytest
from pydantic import ValidationError

from app.core.config import JWT_ALGORITHMS, MAX_TOKEN_MINUTES, Settings
from app.core.security import create_access_token, decode_access_token


def test_default_timezone_is_valid() -> None:
    assert Settings(_env_file=None).timezone == "America/Argentina/Buenos_Aires"


@pytest.mark.parametrize("timezone", ["Buenos Aires", "America", "", "../../etc/passwd"])
def test_unknown_timezone_fails_at_startup(timezone: str) -> None:
    # It used to be accepted and every request to /stats/overview answered 500.
    with pytest.raises(ValidationError, match="Zona horaria desconocida"):
        Settings(_env_file=None, timezone=timezone)


@pytest.mark.parametrize("rounds", [0, 3, 32])
def test_bcrypt_rounds_out_of_range_fail_at_startup(rounds: int) -> None:
    # They used to be accepted and creating a user or changing a password answered 500.
    with pytest.raises(ValidationError, match="BCRYPT_ROUNDS tiene que estar entre 4 y 31"):
        Settings(_env_file=None, bcrypt_rounds=rounds)


@pytest.mark.parametrize("minutes", [0, -5])
def test_non_positive_token_lifetime_fails_at_startup(minutes: int) -> None:
    # Tokens came out already expired: the login worked and every following request answered 401.
    with pytest.raises(ValidationError, match="ACCESS_TOKEN_EXPIRE_MINUTES tiene que ser mayor"):
        Settings(_env_file=None, access_token_expire_minutes=minutes)


@pytest.mark.parametrize("minutes", [MAX_TOKEN_MINUTES + 1, 10**10])
def test_huge_token_lifetime_fails_at_startup(minutes: int) -> None:
    # The expiry date overflowed (OverflowError) and every login answered 500.
    with pytest.raises(ValidationError, match="ACCESS_TOKEN_EXPIRE_MINUTES puede ser como mucho"):
        Settings(_env_file=None, access_token_expire_minutes=minutes)


@pytest.mark.parametrize("secret_key", ["", "   "])
def test_blank_secret_key_fails_at_startup(secret_key: str) -> None:
    # An empty key made every login answer 500, and one of only spaces signed tokens anyone could forge.
    with pytest.raises(ValidationError, match="SECRET_KEY está vacía"):
        Settings(_env_file=None, secret_key=secret_key)


@pytest.mark.parametrize("algorithm", ["", "HS999", "hs256", "none", "RS256"])
def test_unsupported_jwt_algorithm_fails_at_startup(algorithm: str) -> None:
    # They used to be accepted and every login answered 500 when signing the token.
    with pytest.raises(ValidationError, match="JWT_ALGORITHM tiene que ser HS256, HS384, HS512"):
        Settings(_env_file=None, jwt_algorithm=algorithm)


@pytest.mark.parametrize("algorithm", JWT_ALGORITHMS)
def test_supported_jwt_algorithms_sign_and_verify_tokens(
    monkeypatch: pytest.MonkeyPatch, algorithm: str
) -> None:
    configured = Settings(_env_file=None, jwt_algorithm=algorithm, secret_key="k" * 64)
    monkeypatch.setattr("app.core.security.settings", configured)

    assert decode_access_token(create_access_token(7))["sub"] == "7"


def test_security_settings_limits_are_accepted() -> None:
    assert Settings(_env_file=None, bcrypt_rounds=4, access_token_expire_minutes=1).bcrypt_rounds == 4
    assert Settings(_env_file=None, bcrypt_rounds=31).bcrypt_rounds == 31
    longest = Settings(_env_file=None, access_token_expire_minutes=MAX_TOKEN_MINUTES)
    assert create_access_token(1, expires_minutes=longest.access_token_expire_minutes)
