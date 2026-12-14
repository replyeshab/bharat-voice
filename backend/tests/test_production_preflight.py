import json
from types import SimpleNamespace

from app.ops.production_preflight import configuration_issues, runtime_model_dependency_issues


def _core_manifest():
    names = ("document_parser", "local_vision", "local_llm", "indictrans2")
    return json.dumps({
        name: {
            "key": f"private/models/{name}.tar.gz",
            "sha256": "a" * 64,
            "max_bytes": 1024,
            "max_unpacked_bytes": 2048,
        }
        for name in names
    })


def production_config(**overrides):
    values = {
        "app_env": "production",
        "secret_key": "a-strong-production-secret-key-with-entropy",
        "allowed_origins": ["https://app.example.com"],
        "allowed_hostnames": ["app.example.com", "api.example.com"],
        "database_url": "postgresql+asyncpg://user:pass@db.example.com:5432/bharat",
        "redis_url": "rediss://redis.example.com:6379/0",
        "storage_backend": "s3",
        "s3_endpoint_url": "https://s3.eu-central-003.backblazeb2.com",
        "s3_region": "eu-central-003",
        "s3_bucket": "bharat-private",
        "s3_access_key_id": "access",
        "s3_secret_access_key": "secret",
        "sarvam_api_key": None,
        "google_cloud_vision_api_key": None,
        "bodhan_api_key": None,
        "math_ocr_enabled": False,
        "local_model_artifacts_json": _core_manifest(),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_production_configuration_passes_static_release_checks_without_paid_ai_keys():
    assert configuration_issues(production_config()) == []


def test_preflight_rejects_weak_secrets_wildcard_hosts_and_local_runtime():
    issues = configuration_issues(production_config(
        secret_key="short",
        allowed_hostnames=["*"],
        database_url="postgresql+asyncpg://user:pass@localhost/db",
        redis_url="redis://localhost:6379/0",
    ))
    assert any("SECRET_KEY" in issue for issue in issues)
    assert any("ALLOWED_HOSTS" in issue for issue in issues)
    assert any("DATABASE_URL" in issue for issue in issues)
    assert any("REDIS_URL" in issue for issue in issues)
    assert not any("STORAGE_BACKEND" in issue for issue in issues)


def test_preflight_accepts_local_storage_without_s3_credentials():
    issues = configuration_issues(production_config(
        storage_backend="local",
        s3_bucket=None,
        s3_access_key_id=None,
        s3_secret_access_key=None,
    ))
    assert not any("STORAGE_BACKEND" in issue or "S3_" in issue or "S3 credentials" in issue for issue in issues)


def test_preflight_requires_all_private_core_model_archives():
    manifest = json.loads(_core_manifest())
    manifest.pop("local_vision")
    issues = configuration_issues(production_config(local_model_artifacts_json=json.dumps(manifest)))
    assert any("local_vision" in issue for issue in issues)


def test_preflight_rejects_public_model_keys_and_invalid_hashes():
    manifest = json.loads(_core_manifest())
    manifest["document_parser"]["key"] = "public/models/document-parser.tar.gz"
    manifest["local_llm"]["sha256"] = "not-a-sha"
    issues = configuration_issues(production_config(local_model_artifacts_json=json.dumps(manifest)))
    assert any("document_parser" in issue and "private" in issue for issue in issues)
    assert any("local_llm" in issue and "SHA-256" in issue for issue in issues)


def test_runtime_preflight_reports_missing_local_model_packages(monkeypatch):
    import app.ops.production_preflight as preflight

    monkeypatch.setattr(
        preflight.importlib.util,
        "find_spec",
        lambda name: None if name == "paddleocr" else object(),
    )
    issues = runtime_model_dependency_issues()
    assert any("paddleocr" in issue for issue in issues)
