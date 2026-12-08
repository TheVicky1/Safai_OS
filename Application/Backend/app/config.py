"""Safe runtime configuration for the SafaiOS backend."""

from pathlib import Path
import re
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_WEIGHTS = (
    REPOSITORY_ROOT
    / "runs/detect/runs/detect/runs/safaios/safaios_yolo11s_v10k_img768/weights/best.pt"
)
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def _validate_http_url(value: str, setting_name: str) -> str:
    trimmed = value.strip()
    parsed = urlsplit(trimmed)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(
            f"{setting_name} must be a valid http:// or https:// URL with a hostname."
        )
    try:
        _ = parsed.port
    except ValueError as exc:
        raise ValueError(f"{setting_name} contains an invalid port number.") from exc
    return trimmed


class Settings(BaseSettings):
    """Read server settings without ever serializing secrets to clients."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_version: str = "0.1.0"
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://localhost:5174",
            "http://localhost:5175",
            "http://127.0.0.1:5173",
            "http://127.0.0.1:5174",
            "http://127.0.0.1:5175",
        ]
    )
    supabase_url: str = ""
    supabase_publishable_key: SecretStr = SecretStr("")
    supabase_service_role_key: SecretStr = SecretStr("")
    e002_weights_path: Path = DEFAULT_WEIGHTS
    e002_expected_sha256: str = (
        "8bd30b05a0b4a84d95c5e71f213b967d255144a8fe57791ef110b920fc86d073"
    )
    e002_confidence: float = Field(default=0.25, ge=0.0, le=1.0, allow_inf_nan=False)
    e002_iou: float = Field(default=0.60, ge=0.0, le=1.0, allow_inf_nan=False)
    e002_imgsz: int = Field(default=768, ge=32, le=4096)
    e002_device: str = "0"
    e002_half: bool = False
    inference_timeout_seconds: float = Field(
        default=20.0, gt=0.0, le=120.0, allow_inf_nan=False
    )
    inference_max_concurrency: int = Field(default=1, ge=1, le=8)
    signed_url_ttl_seconds: int = Field(default=300, ge=30, le=3600)
    reward_amount: int | None = Field(default=None, gt=0)
    rate_limit_read_requests: int = Field(default=120, ge=1, le=10000)
    rate_limit_mutation_requests: int = Field(default=30, ge=1, le=10000)
    rate_limit_analysis_requests: int = Field(default=8, ge=1, le=10000)
    rate_limit_window_seconds: float = Field(default=60.0, gt=0, le=3600)
    verification_expiry_worker_enabled: bool = False
    verification_expiry_interval_seconds: float = Field(default=300.0, ge=5.0)

    @field_validator("supabase_url")
    @classmethod
    def _validate_supabase_url(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            return ""
        return _validate_http_url(trimmed, "supabase_url")

    @field_validator("cors_origins")
    @classmethod
    def _validate_cors_origins(cls, origins: list[str]) -> list[str]:
        validated: list[str] = []
        for origin in origins:
            validated.append(_validate_http_url(origin, "cors_origins"))
        return validated

    @field_validator("e002_expected_sha256")
    @classmethod
    def _validate_expected_sha256(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            return ""
        if not _SHA256_RE.fullmatch(trimmed):
            raise ValueError(
                "e002_expected_sha256 must be a 64-character hexadecimal SHA-256 digest."
            )
        return trimmed.lower()

    @model_validator(mode="after")
    def _validate_supabase_mode_consistency(self) -> "Settings":
        has_publishable = bool(self.supabase_publishable_key.get_secret_value().strip())
        has_service_role = bool(self.supabase_service_role_key.get_secret_value().strip())
        if (has_publishable or has_service_role) and not self.supabase_url:
            raise ValueError(
                "supabase_url must be configured when supabase_publishable_key or "
                "supabase_service_role_key is set."
            )
        return self


def validate_startup_config(settings: Settings | None = None) -> Settings:
    """Validate runtime settings at startup and raise ValueError on misconfiguration."""
    resolved = settings if settings is not None else Settings()
    if resolved.supabase_url:
        _validate_http_url(resolved.supabase_url, "supabase_url")
    for origin in resolved.cors_origins:
        _validate_http_url(origin, "cors_origins")
    if resolved.e002_expected_sha256 and not _SHA256_RE.fullmatch(
        resolved.e002_expected_sha256
    ):
        raise ValueError(
            "e002_expected_sha256 must be a 64-character hexadecimal SHA-256 digest."
        )
    has_publishable = bool(resolved.supabase_publishable_key.get_secret_value().strip())
    has_service_role = bool(resolved.supabase_service_role_key.get_secret_value().strip())
    if (has_publishable or has_service_role) and not resolved.supabase_url:
        raise ValueError(
            "supabase_url must be configured when supabase_publishable_key or "
            "supabase_service_role_key is set."
        )
    return resolved
