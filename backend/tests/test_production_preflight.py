from types import SimpleNamespace

from app.ops.production_preflight import configuration_issues


def production_config(**overrides):
    values = {
        "app_env": "production",
        "secret_key": "a-strong-production-secret-key-with-entropy",
        "allowed_origins": ["https://app.example.com"],
        "allowed_hostnames": ["app.example.com", "api.example.com"],
        "database_url": "postgresql+asyncpg://user:pass@db.example.com:5432/bharat",
        "redis_url": "rediss://redis.example.com:6379/0",
        "storage_backend": "s3",
        "postgres_storage_max_file_bytes": 10 * 1024 * 1024,
        "s3_bucket": "bharat-private",
        "s3_access_key_id": "access",
        "s3_secret_access_key": "secret",
        "sarvam_api_key": "sarvam",
        "google_cloud_vision_api_key": "vision",
        "bodhan_api_key": None,
        "math_ocr_enabled": False,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_production_configuration_passes_static_release_checks():
    assert configuration_issues(production_config()) == []


def test_preflight_rejects_weak_secrets_wildcard_hosts_and_local_runtime():
    issues = configuration_issues(production_config(
        secret_key="short",
        allowed_hostnames=["*"],
        database_url="postgresql+asyncpg://user:pass@localhost/db",
        redis_url="redis://localhost:6379/0",
        storage_backend="local",
    ))
    assert any("SECRET_KEY" in issue for issue in issues)
    assert any("ALLOWED_HOSTS" in issue for issue in issues)
    assert any("DATABASE_URL" in issue for issue in issues)
    assert any("REDIS_URL" in issue for issue in issues)
    assert any("STORAGE_BACKEND" in issue for issue in issues)


def test_preflight_requires_provider_and_storage_credentials():
    issues = configuration_issues(production_config(
        sarvam_api_key=None,
        google_cloud_vision_api_key=None,
        bodhan_api_key=None,
        s3_secret_access_key=None,
    ))
    assert any("SARVAM_API_KEY" in issue for issue in issues)
    assert any("cloud OCR" in issue for issue in issues)
    assert any("S3 credentials" in issue for issue in issues)



def test_preflight_accepts_postgres_storage_without_s3_credentials():
    issues = configuration_issues(production_config(
        storage_backend="postgres",
        s3_bucket=None,
        s3_access_key_id=None,
        s3_secret_access_key=None,
    ))
    assert not any("STORAGE_BACKEND" in issue for issue in issues)
    assert not any("S3" in issue for issue in issues)


def test_preflight_rejects_invalid_postgres_storage_limit():
    issues = configuration_issues(production_config(
        storage_backend="postgres",
        postgres_storage_max_file_bytes=0,
    ))
    assert any("POSTGRES_STORAGE_MAX_FILE_BYTES" in issue for issue in issues)
