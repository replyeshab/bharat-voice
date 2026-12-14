import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.redis import get_arq_redis_settings
from app.main import api_documentation_options, readiness_payload, resolve_client_ip


def test_production_disables_every_interactive_api_documentation_route():
    options = api_documentation_options("production", enabled=True)

    assert options == {
        "docs_url": None,
        "redoc_url": None,
        "openapi_url": None,
    }


@pytest.mark.parametrize("app_env", ["test", "staging", "production"])
def test_non_development_environments_disable_api_documentation(app_env):
    options = api_documentation_options(app_env, enabled=True)

    assert options == {"docs_url": None, "redoc_url": None, "openapi_url": None}


def test_development_keeps_local_api_documentation():
    assert api_documentation_options("development", enabled=True) == {
        "docs_url": "/docs",
        "redoc_url": "/redoc",
        "openapi_url": "/openapi.json",
    }
    assert api_documentation_options("development", enabled=False) == {
        "docs_url": None,
        "redoc_url": None,
        "openapi_url": None,
    }


def test_public_readiness_payload_never_names_internal_dependencies():
    assert readiness_payload(True) == {"status": "ready"}
    assert readiness_payload(False) == {"status": "not_ready"}


def test_production_rejects_default_local_database_and_redis_urls():
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(
            _env_file=None,
            app_env="production",
            secret_key="production-secret-" + "x" * 40,
            storage_backend="s3",
            s3_endpoint_url="https://s3.eu-central-003.backblazeb2.com",
            s3_region="eu-central-003",
            s3_bucket="private-test-bucket",
            s3_access_key_id="test-access-key",
            s3_secret_access_key="test-secret-key",
            cors_origins="https://bharatvoice.live",
            allowed_hosts="bharatvoice.live,api.bharatvoice.live",
        )


def test_production_rejects_local_redis_even_with_remote_database():
    with pytest.raises(ValidationError, match="REDIS_URL"):
        Settings(
            _env_file=None,
            app_env="production",
            secret_key="production-secret-" + "x" * 40,
            storage_backend="s3",
            s3_endpoint_url="https://s3.eu-central-003.backblazeb2.com",
            s3_region="eu-central-003",
            s3_bucket="private-test-bucket",
            s3_access_key_id="test-access-key",
            s3_secret_access_key="test-secret-key",
            cors_origins="https://bharatvoice.live",
            allowed_hosts="bharatvoice.live,api.bharatvoice.live",
            database_url="postgresql+asyncpg://app:password@postgres.internal:5432/bharatvoice",
        )


def test_production_accepts_explicit_remote_postgres_and_redis():
    settings = Settings(
        _env_file=None,
        app_env="production",
        secret_key="production-secret-" + "x" * 40,
            storage_backend="s3",
            s3_endpoint_url="https://s3.eu-central-003.backblazeb2.com",
            s3_region="eu-central-003",
            s3_bucket="private-test-bucket",
            s3_access_key_id="test-access-key",
            s3_secret_access_key="test-secret-key",
        cors_origins="https://bharatvoice.live",
        allowed_hosts="bharatvoice.live,api.bharatvoice.live",
        database_url="postgresql+asyncpg://app:password@postgres.internal:5432/bharatvoice",
        redis_url="rediss://default:password@redis.internal:6379/0",
    )

    assert settings.database_pool_size == 5
    assert settings.redis_max_connections == 20


def test_arq_redis_pool_has_explicit_connection_and_retry_limits():
    redis_settings = get_arq_redis_settings()

    assert redis_settings.max_connections == 20
    assert redis_settings.conn_timeout == 3
    assert redis_settings.conn_retries == 3
    assert redis_settings.retry_on_timeout is True


def test_untrusted_peer_cannot_spoof_forwarded_for():
    assert resolve_client_ip(
        "198.51.100.10",
        "203.0.113.77",
        "10.0.0.0/8",
    ) == "198.51.100.10"


def test_trusted_proxy_chain_resolves_nearest_untrusted_client():
    assert resolve_client_ip(
        "10.0.0.10",
        "203.0.113.77, 10.0.0.9",
        "10.0.0.0/8",
    ) == "203.0.113.77"


def test_invalid_forwarded_ip_values_are_ignored():
    assert resolve_client_ip(
        "10.0.0.10",
        "not-an-ip",
        "10.0.0.0/8",
    ) == "10.0.0.10"


def test_invalid_trusted_proxy_cidr_is_rejected():
    with pytest.raises(ValidationError, match="TRUSTED_PROXY_CIDRS"):
        Settings(_env_file=None, trusted_proxy_cidrs="not-a-network")


def test_empty_trusted_proxy_cidr_list_is_allowed_by_default():
    settings = Settings(_env_file=None, trusted_proxy_cidrs="")

    assert settings.trusted_proxy_cidrs == ""


def test_production_rejects_http_cors_origins():
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(
            _env_file=None,
            app_env="production",
            secret_key="production-secret-" + "x" * 40,
            storage_backend="s3",
            s3_endpoint_url="https://s3.eu-central-003.backblazeb2.com",
            s3_region="eu-central-003",
            s3_bucket="private-test-bucket",
            s3_access_key_id="test-access-key",
            s3_secret_access_key="test-secret-key",
            cors_origins="http://bharatvoice.live",
            allowed_hosts="bharatvoice.live",
            database_url="postgresql+asyncpg://app:password@postgres.internal:5432/bharatvoice",
            redis_url="rediss://default:password@redis.internal:6379/0",
        )


def test_production_rejects_wildcard_allowed_hosts():
    with pytest.raises(ValidationError, match="ALLOWED_HOSTS"):
        Settings(
            _env_file=None,
            app_env="production",
            secret_key="production-secret-" + "x" * 40,
            storage_backend="s3",
            s3_endpoint_url="https://s3.eu-central-003.backblazeb2.com",
            s3_region="eu-central-003",
            s3_bucket="private-test-bucket",
            s3_access_key_id="test-access-key",
            s3_secret_access_key="test-secret-key",
            cors_origins="https://bharatvoice.live",
            allowed_hosts="*",
            database_url="postgresql+asyncpg://app:password@postgres.internal:5432/bharatvoice",
            redis_url="rediss://default:password@redis.internal:6379/0",
        )


def test_database_url_normalizes_common_postgres_schemes():
    settings = Settings(
        _env_file=None,
        database_url=(
            "postgres://user:password@postgres.internal:5432/bharatvoice?sslmode=require"
        ),
    )

    assert settings.async_database_url == (
        "postgresql+asyncpg://user:password@postgres.internal:5432/bharatvoice?ssl=require"
    )


def test_database_url_rejects_conflicting_asyncpg_ssl_options():
    settings = Settings(
        _env_file=None,
        database_url=(
            "postgresql://user:password@postgres.internal:5432/bharatvoice"
            "?sslmode=require&ssl=verify-full"
        ),
    )

    with pytest.raises(ValueError, match="both ssl and sslmode"):
        _ = settings.async_database_url


def test_production_rejects_api_docs_even_when_explicitly_enabled():
    with pytest.raises(ValidationError, match="API_DOCS_ENABLED"):
        Settings(
            _env_file=None,
            app_env="production",
            api_docs_enabled=True,
            secret_key="production-secret-" + "x" * 40,
            storage_backend="s3",
            s3_endpoint_url="https://s3.eu-central-003.backblazeb2.com",
            s3_region="eu-central-003",
            s3_bucket="private-test-bucket",
            s3_access_key_id="test-access-key",
            s3_secret_access_key="test-secret-key",
            cors_origins="https://bharatvoice.live",
            allowed_hosts="bharatvoice.live",
            database_url="postgresql+asyncpg://app:password@postgres.internal:5432/bharatvoice",
            redis_url="rediss://default:password@redis.internal:6379/0",
        )


def test_environment_aliases_are_normalized():
    production = Settings(
        _env_file=None,
        app_env="PROD",
        secret_key="production-secret-" + "x" * 40,
            storage_backend="s3",
            s3_endpoint_url="https://s3.eu-central-003.backblazeb2.com",
            s3_region="eu-central-003",
            s3_bucket="private-test-bucket",
            s3_access_key_id="test-access-key",
            s3_secret_access_key="test-secret-key",
        cors_origins="https://bharatvoice.live",
        allowed_hosts="bharatvoice.live",
        database_url="postgresql+asyncpg://app:password@postgres.internal:5432/bharatvoice",
        redis_url="rediss://default:password@redis.internal:6379/0",
    )
    assert production.app_env == "production"
    assert Settings(_env_file=None, app_env=" dev ").app_env == "development"


def test_unknown_environment_name_is_rejected():
    with pytest.raises(ValidationError, match="APP_ENV"):
        Settings(_env_file=None, app_env="public")



def test_production_accepts_local_storage_without_s3_credentials():
    settings = Settings(
        _env_file=None,
        app_env="production",
        secret_key="production-secret-" + "x" * 40,
        storage_backend="local",
        s3_bucket="",
        s3_access_key_id=None,
        s3_secret_access_key=None,
        cors_origins="https://bharatvoice.live",
        allowed_hosts="bharatvoice.live",
        database_url="postgresql+asyncpg://app:password@postgres.internal:5432/bharatvoice",
        redis_url="rediss://default:password@redis.internal:6379/0",
    )

    assert settings.storage_backend == "local"


def test_production_still_requires_credentials_when_s3_storage_is_selected():
    with pytest.raises(ValidationError, match="S3 storage requires"):
        Settings(
            _env_file=None,
            app_env="production",
            secret_key="production-secret-" + "x" * 40,
            storage_backend="s3",
            s3_endpoint_url="https://s3.eu-central-003.backblazeb2.com",
            s3_region="eu-central-003",
            s3_bucket="private-test-bucket",
            s3_access_key_id=None,
            s3_secret_access_key=None,
            cors_origins="https://bharatvoice.live",
            allowed_hosts="bharatvoice.live",
            database_url="postgresql+asyncpg://app:password@postgres.internal:5432/bharatvoice",
            redis_url="rediss://default:password@redis.internal:6379/0",
        )
