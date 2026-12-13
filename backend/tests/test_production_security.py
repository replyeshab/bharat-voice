import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.main import api_documentation_options, readiness_payload


def test_production_disables_every_interactive_api_documentation_route():
    options = api_documentation_options("production")

    assert options == {
        "docs_url": None,
        "redoc_url": None,
        "openapi_url": None,
    }


@pytest.mark.parametrize("app_env", ["development", "test", "staging"])
def test_non_production_keeps_local_api_documentation(app_env):
    options = api_documentation_options(app_env)

    assert options == {
        "docs_url": "/docs",
        "redoc_url": "/redoc",
        "openapi_url": "/openapi.json",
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
        )


def test_production_rejects_local_redis_even_with_remote_database():
    with pytest.raises(ValidationError, match="REDIS_URL"):
        Settings(
            _env_file=None,
            app_env="production",
            secret_key="production-secret-" + "x" * 40,
            database_url="postgresql+asyncpg://app:password@postgres.internal:5432/bharatvoice",
        )


def test_production_accepts_explicit_remote_postgres_and_redis():
    settings = Settings(
        _env_file=None,
        app_env="production",
        secret_key="production-secret-" + "x" * 40,
        database_url="postgresql+asyncpg://app:password@postgres.internal:5432/bharatvoice",
        redis_url="rediss://default:password@redis.internal:6379/0",
    )

    assert settings.database_pool_size == 5
    assert settings.redis_max_connections == 20
