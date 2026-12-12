from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_name: str = "Bharat Voice API"
    api_v1_prefix: str = "/api/v1"
    secret_key: str = "development-only-change-me"
    access_token_expire_minutes: int = 30
    cors_origins: str = "http://localhost:3000"
    allowed_hosts: str = "localhost,127.0.0.1"
    database_url: str = "postgresql+asyncpg://bharat:bharat_dev_password@localhost:5432/bharat_voice"
    redis_url: str = "redis://localhost:6379/0"
    storage_backend: str = "local"
    local_storage_path: str = "./var/uploads"
    max_upload_bytes: int = 15 * 1024 * 1024
    s3_endpoint_url: str | None = None
    s3_region: str = "auto"
    s3_bucket: str = "bharat-voice-private"
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_use_path_style: bool = True
    sarvam_api_key: str | None = None
    sarvam_api_base_url: str = "https://api.sarvam.ai"
    google_cloud_vision_api_key: str | None = None
    google_cloud_project_id: str | None = None
    google_cloud_location: str = "global"
    bodhan_api_key: str | None = None
    bodhan_api_base_url: str = "https://api.bodhan.ai/v1"
    bodhan_tts_voice: str = "auto"
    sravaani_space_id: str = "ARTPARK-IISc/SraVaani-Multilingual-ASR"
    huggingface_token: str | None = None
    sarvam_chat_model: str = "sarvam-105b"
    sarvam_conversation_model: str = "sarvam-105b-conversations"
    sarvam_vision_model: str = "glm5.3-flash"
    sarvam_vision_max_regions: int = 6
    math_ocr_enabled: bool = False
    math_ocr_device: str = "cpu"
    math_ocr_max_pages: int = 8
    tesseract_cmd: str = "/usr/bin/tesseract"
    resend_api_key: str | None = None
    reset_email_from: str | None = None
    frontend_url: str = "http://localhost:3000"

    @field_validator("storage_backend")
    @classmethod
    def validate_storage_backend(cls, value: str) -> str:
        if value not in {"local", "s3"}:
            raise ValueError("STORAGE_BACKEND must be 'local' or 's3'")
        return value

    @field_validator("secret_key")
    @classmethod
    def warn_about_default_secret(cls, value: str) -> str:
        if len(value) < 32 and value != "development-only-change-me":
            raise ValueError("SECRET_KEY must contain at least 32 characters")
        return value

    @model_validator(mode="after")
    def production_security(self):
        if self.app_env == "production" and (
            len(self.secret_key) < 32 or self.secret_key == "development-only-change-me"
        ):
            raise ValueError("A strong SECRET_KEY of at least 32 characters is required in production")
        return self

    @property
    def allowed_hostnames(self) -> list[str]:
        return [host.strip() for host in self.allowed_hosts.split(",") if host.strip()]

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def sarvam_ready(self) -> bool:
        return bool(self.sarvam_api_key)

    @property
    def google_vision_ready(self) -> bool:
        return bool(self.google_cloud_vision_api_key)

    @property
    def password_reset_email_ready(self) -> bool:
        return bool(self.resend_api_key and self.reset_email_from)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
