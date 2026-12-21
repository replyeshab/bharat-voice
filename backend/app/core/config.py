import ipaddress
from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import field_validator, model_validator
from sqlalchemy.engine import make_url
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    api_docs_enabled: bool = False
    app_name: str = "Bharat Voice API"
    api_v1_prefix: str = "/api/v1"
    secret_key: str = "development-only-placeholder-key-not-for-production"
    access_token_expire_minutes: int = 30
    cors_origins: str = "http://localhost:3000"
    allowed_hosts: str = "localhost,127.0.0.1"
    trusted_proxy_cidrs: str = ""
    database_url: str = "postgresql+asyncpg://bharat:bharat_dev_password@localhost:5432/bharat_voice"
    redis_url: str = "redis://localhost:6379/0"
    redis_max_connections: int = 20
    redis_connect_timeout_seconds: int = 3
    redis_connect_retries: int = 3
    redis_connect_retry_delay_seconds: int = 1
    database_pool_size: int = 5
    database_max_overflow: int = 5
    database_pool_timeout_seconds: int = 10
    database_pool_recycle_seconds: int = 1800
    database_connect_timeout_seconds: int = 10
    database_command_timeout_seconds: int = 60
    database_statement_timeout_ms: int = 60000
    database_idle_transaction_timeout_ms: int = 60000
    storage_backend: str = "local"
    local_storage_path: str = "./var/uploads"
    max_upload_bytes: int = 15 * 1024 * 1024
    ocr_max_pages: int = 30
    ocr_render_dpi: int = 300
    s3_endpoint_url: str | None = None
    s3_region: str = ""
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
    document_parser_model_path: str | None = None
    document_parser_device: str = "cpu"
    document_ocr_engine: str = "paddleocr_vl"
    math_ocr_enabled: bool = True
    math_ocr_device: str = "cpu"
    math_ocr_max_pages: int = 8
    math_ocr_model_path: str | None = None
    # Optional semantic retrieval. Keep disabled until model weights and worker RAM are provisioned.
    retrieval_dense_enabled: bool = False
    retrieval_reranker_enabled: bool = False
    retrieval_embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    retrieval_reranker_model: str = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
    retrieval_bm25_k1: float = 1.5
    retrieval_bm25_b: float = 0.75
    retrieval_bridge_term_weight: float = 0.65
    retrieval_bridge_term_limit: int = 8
    retrieval_rrf_constant: int = 60
    retrieval_lexical_weight: float = 0.55
    retrieval_dense_weight: float = 0.45
    retrieval_dense_min_similarity: float = 0.15
    retrieval_reranker_weight: float = 0.35
    retrieval_candidate_multiplier: int = 4
    tesseract_cmd: str = "/usr/bin/tesseract"
    handwriting_ocr_enabled: bool = True
    handwriting_ocr_model_path: str | None = None
    # Local-only AI4Bharat IndicTrans2 model bundle root; expects en-indic, indic-en and indic-indic subfolders.
    indictrans2_model_root: str | None = None
    local_model_cache_dir: str = "./var/models"
    local_model_artifacts_json: str | None = None
    local_llm_model_path: str | None = None
    local_llm_context_tokens: int = 8192
    local_llm_threads: int = 4
    local_vision_enabled: bool = True
    local_vision_model_path: str | None = None
    local_vision_max_pages: int = 8
    local_vision_max_regions: int = 8
    local_vision_min_ram_gb: float = 32.0
    local_vision_min_vram_gb: float = 16.0
    resend_api_key: str | None = None
    reset_email_from: str | None = None
    frontend_url: str = "http://localhost:3000"

    @field_validator("trusted_proxy_cidrs")
    @classmethod
    def validate_trusted_proxy_cidrs(cls, value: str) -> str:
        for entry in (item.strip() for item in value.split(",")):
            if entry:
                try:
                    ipaddress.ip_network(entry, strict=False)
                except ValueError as exc:
                    raise ValueError("TRUSTED_PROXY_CIDRS must contain valid IP networks") from exc
        return value

    @field_validator("storage_backend")
    @classmethod
    def validate_storage_backend(cls, value: str) -> str:
        if value not in {"local", "s3"}:
            raise ValueError("STORAGE_BACKEND must be 'local' or 's3'")
        return value

    @field_validator("document_ocr_engine")
    @classmethod
    def validate_document_ocr_engine(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"tesseract", "paddleocr_vl"}:
            raise ValueError("DOCUMENT_OCR_ENGINE must be 'tesseract' or 'paddleocr_vl'")
        return normalized

    @field_validator("ocr_max_pages")
    @classmethod
    def validate_ocr_max_pages(cls, value: int) -> int:
        if not 1 <= value <= 30:
            raise ValueError("OCR_MAX_PAGES must be between 1 and 30")
        return value

    @field_validator("ocr_render_dpi")
    @classmethod
    def validate_ocr_render_dpi(cls, value: int) -> int:
        if not 120 <= value <= 300:
            raise ValueError("OCR_RENDER_DPI must be between 120 and 300")
        return value

    @field_validator("retrieval_bm25_k1")
    @classmethod
    def validate_retrieval_bm25_k1(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("RETRIEVAL_BM25_K1 must be positive")
        return value

    @field_validator("retrieval_bm25_b", "retrieval_lexical_weight", "retrieval_dense_weight",
                     "retrieval_dense_min_similarity", "retrieval_reranker_weight")
    @classmethod
    def validate_retrieval_unit_interval(cls, value: float) -> float:
        if not 0 <= value <= 1:
            raise ValueError("Retrieval weights and similarity thresholds must be between 0 and 1")
        return value

    @field_validator("retrieval_bridge_term_weight")
    @classmethod
    def validate_retrieval_bridge_weight(cls, value: float) -> float:
        if value < 0:
            raise ValueError("RETRIEVAL_BRIDGE_TERM_WEIGHT cannot be negative")
        return value

    @field_validator("retrieval_bridge_term_limit")
    @classmethod
    def validate_retrieval_bridge_limit(cls, value: int) -> int:
        if value < 0:
            raise ValueError("RETRIEVAL_BRIDGE_TERM_LIMIT cannot be negative")
        return value

    @field_validator("retrieval_candidate_multiplier", "retrieval_rrf_constant")
    @classmethod
    def validate_retrieval_positive_limits(cls, value: int) -> int:
        if value < 1:
            raise ValueError("Retrieval candidate multiplier and RRF constant must be positive")
        return value

    @field_validator("app_env")
    @classmethod
    def normalize_app_env(cls, value: str) -> str:
        normalized = value.strip().lower()
        aliases = {"dev": "development", "prod": "production"}
        normalized = aliases.get(normalized, normalized)
        if normalized not in {"development", "test", "staging", "production"}:
            raise ValueError("APP_ENV must be development, test, staging or production")
        return normalized

    @field_validator("secret_key")
    @classmethod
    def warn_about_default_secret(cls, value: str) -> str:
        if len(value) < 32 and value != "development-only-placeholder-key-not-for-production":
            raise ValueError("SECRET_KEY must contain at least 32 characters")
        return value

    @field_validator(
        "redis_max_connections",
        "redis_connect_timeout_seconds",
        "redis_connect_retries",
        "redis_connect_retry_delay_seconds",
        "database_pool_size",
        "database_pool_timeout_seconds",
        "database_pool_recycle_seconds",
        "database_connect_timeout_seconds",
        "database_command_timeout_seconds",
        "database_statement_timeout_ms",
        "database_idle_transaction_timeout_ms",
    )
    @classmethod
    def validate_positive_runtime_limits(cls, value: int) -> int:
        if value < 1:
            raise ValueError("Runtime connection and timeout settings must be positive")
        return value

    @field_validator("database_max_overflow")
    @classmethod
    def validate_database_max_overflow(cls, value: int) -> int:
        if value < 0:
            raise ValueError("DATABASE_MAX_OVERFLOW cannot be negative")
        return value

    @staticmethod
    def _is_local_or_unspecified_host(host: str) -> bool:
        normalized = host.strip().lower().rstrip(".")
        if normalized == "localhost" or normalized.endswith(".localhost"):
            return True
        try:
            address = ipaddress.ip_address(normalized)
        except ValueError:
            return False
        return address.is_loopback or address.is_unspecified

    @model_validator(mode="after")
    def production_security(self):
        if self.app_env in {"production", "staging"}:
            if self.api_docs_enabled:
                raise ValueError("API_DOCS_ENABLED must be false outside development")
            if len(self.secret_key) < 32 or self.secret_key == "development-only-placeholder-key-not-for-production":
                raise ValueError("A unique SECRET_KEY of at least 32 characters is required in production")

            if self.storage_backend.lower() == "s3":
                if (
                    not self.s3_bucket
                    or not self.s3_access_key_id
                    or not self.s3_secret_access_key
                ):
                    raise ValueError(
                        "S3 storage requires a bucket and dedicated storage credentials"
                    )
                endpoint = urlsplit((self.s3_endpoint_url or "").strip())
                if (
                    endpoint.scheme != "https"
                    or not endpoint.hostname
                    or endpoint.username is not None
                    or endpoint.password is not None
                    or endpoint.query
                    or endpoint.fragment
                ):
                    raise ValueError(
                        "S3_ENDPOINT_URL must be an absolute HTTPS endpoint in production"
                    )
                if not self.s3_region.strip():
                    raise ValueError("S3_REGION is required when STORAGE_BACKEND=s3")

            origins = self.allowed_origins
            if not origins or any(
                urlsplit(origin).scheme != "https"
                or not urlsplit(origin).hostname
                or bool(urlsplit(origin).path or urlsplit(origin).query or urlsplit(origin).fragment)
                or urlsplit(origin).username is not None
                or urlsplit(origin).password is not None
                or "*" in urlsplit(origin).hostname
                for origin in origins
            ):
                raise ValueError("CORS_ORIGINS must contain explicit HTTPS origins in production")

            hosts = self.allowed_hostnames
            if not hosts or any(
                host == "*" or host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}
                or "*" in host
                for host in hosts
            ):
                raise ValueError("ALLOWED_HOSTS must contain explicit public hostnames in production")

            database = urlsplit(self.database_url)
            database_host = (database.hostname or "").lower()
            if (
                database.scheme not in {"postgresql+asyncpg", "postgresql", "postgres"}
                or not database_host
                or self._is_local_or_unspecified_host(database_host)
                or not database.username
                or not database.password
            ):
                raise ValueError(
                    "DATABASE_URL must include credentials and point to a non-local PostgreSQL service in production"
                )

            redis = urlsplit(self.redis_url)
            redis_host = (redis.hostname or "").lower()
            if (
                redis.scheme not in {"redis", "rediss"}
                or not redis_host
                or self._is_local_or_unspecified_host(redis_host)
                or not redis.password
            ):
                raise ValueError(
                    "REDIS_URL must include authentication and point to a non-local Redis service in production"
                )
        return self

    @model_validator(mode="after")
    def validate_retrieval_weights(self):
        if self.retrieval_lexical_weight + self.retrieval_dense_weight <= 0:
            raise ValueError("At least one retrieval rank weight must be positive")
        return self

    @property
    def async_database_url(self) -> str:
        """Normalize PostgreSQL DSNs and libpq SSL options for asyncpg."""
        url = make_url(self.database_url)
        if url.drivername in {"postgres", "postgresql"}:
            url = url.set(drivername="postgresql+asyncpg")
        query = dict(url.query)
        if "sslmode" in query:
            if "ssl" in query:
                raise ValueError("DATABASE_URL must not set both ssl and sslmode")
            query["ssl"] = query.pop("sslmode")
            url = url.set(query=query)
        return url.render_as_string(hide_password=False)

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
