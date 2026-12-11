"""Unit tests for backend startup configuration validation."""

from pydantic import SecretStr, ValidationError
import pytest

from Application.Backend.app.config import Settings, validate_startup_config


_SETTINGS_ENV_VARS = (
    "CORS_ORIGINS",
    "SUPABASE_URL",
    "SUPABASE_PUBLISHABLE_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "E002_EXPECTED_SHA256",
    "INFERENCE_TIMEOUT_SECONDS",
    "RATE_LIMIT_READ_REQUESTS",
)


def test_default_settings_pass_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in _SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None)
    validated = validate_startup_config(settings)
    assert validated == settings
    assert validated.supabase_url == ""


def test_valid_remote_supabase_config_passes() -> None:
    settings = Settings(
        _env_file=None,
        supabase_url="https://example.supabase.co",
        supabase_publishable_key=SecretStr("sb_publishable_test_key"),
        supabase_service_role_key=SecretStr("sb_service_role_test_key"),
    )
    validated = validate_startup_config(settings)
    assert validated.supabase_url == "https://example.supabase.co"


@pytest.mark.parametrize(
    "bad_url",
    [
        "ftp://example.supabase.co",
        "not-a-url",
        "https://",
        "http://example.com:99999",
    ],
)
def test_invalid_supabase_url_fails_fast(bad_url: str) -> None:
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, supabase_url=bad_url)
    assert "supabase_url" in str(exc_info.value)


def test_invalid_cors_origin_fails_fast() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, cors_origins=["ftp://localhost:5173"])
    assert "cors_origins" in str(exc_info.value)


def test_invalid_expected_sha256_fails_fast() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, e002_expected_sha256="not-a-sha256")
    assert "e002_expected_sha256" in str(exc_info.value)


def test_negative_timeout_and_rate_limit_fail_fast() -> None:
    with pytest.raises(ValidationError) as timeout_exc:
        Settings(_env_file=None, inference_timeout_seconds=-5.0)
    assert "inference_timeout_seconds" in str(timeout_exc.value)

    with pytest.raises(ValidationError) as rate_exc:
        Settings(_env_file=None, rate_limit_read_requests=0)
    assert "rate_limit_read_requests" in str(rate_exc.value)


def test_supabase_key_from_environment_is_not_echoed_in_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_value = "env-service-role-secret-98765"
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", secret_value)
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)
    assert secret_value not in str(exc_info.value)


def test_supabase_key_without_url_fails_without_leaking_secret() -> None:
    secret_value = "super-secret-service-role-token-12345"
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            supabase_url="",
            supabase_service_role_key=SecretStr(secret_value),
        )
    message = str(exc_info.value)
    assert "supabase_url" in message
    assert secret_value not in message


def test_cors_origin_with_path_fails_fast() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, cors_origins=["http://localhost:5173/api"])
    assert "cors_origins" in str(exc_info.value)


def test_validate_startup_config_catches_unvalidated_settings() -> None:
    unvalidated = Settings.model_construct(
        supabase_url="ftp://bad.example.com",
        cors_origins=["http://localhost:5173"],
        supabase_publishable_key=SecretStr(""),
        supabase_service_role_key=SecretStr(""),
        e002_expected_sha256="",
    )
    with pytest.raises(ValueError, match="supabase_url"):
        validate_startup_config(unvalidated)

    bad_rate = Settings.model_construct(rate_limit_read_requests=0)
    with pytest.raises(ValidationError, match="rate_limit_read_requests"):
        validate_startup_config(bad_rate)
