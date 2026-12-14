"""Verify production configuration and runtime dependencies before a release.

Run from backend/: python -m app.ops.production_preflight
Use --probe-storage to perform a temporary put/get/delete against the configured
private storage bucket. No provider API calls are made by default.
"""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from alembic.config import Config
from alembic.script import ScriptDirectory
from redis.asyncio import Redis
from sqlalchemy import text as sql_text

from app.core.config import settings
from app.core.database import engine
from app.services.model_artifacts import core_model_manifest_issues


def configuration_issues(config: Any) -> list[str]:
    issues: list[str] = []
    if str(getattr(config, "app_env", "")).lower() != "production":
        issues.append("APP_ENV must be production for this release preflight.")
    secret = str(getattr(config, "secret_key", "") or "")
    if len(secret) < 32 or secret == "development-only-change-me":
        issues.append("SECRET_KEY must be a unique value with at least 32 characters.")
    origins = list(getattr(config, "allowed_origins", []) or [])
    hosts = list(getattr(config, "allowed_hostnames", []) or [])
    if not origins or any(not origin.startswith("https://") for origin in origins):
        issues.append("CORS_ORIGINS must contain only explicit HTTPS origins.")
    if not hosts or "*" in hosts or "0.0.0.0" in hosts:
        issues.append("ALLOWED_HOSTS must contain explicit hostnames and no wildcard.")
    database_url = str(getattr(config, "database_url", "") or "")
    database_host = urlsplit(database_url).hostname if database_url else None
    if (
        not database_url.startswith(("postgresql+asyncpg://", "postgresql://", "postgres://"))
        or not database_host
        or database_host in {"localhost", "127.0.0.1", "::1"}
    ):
        issues.append("DATABASE_URL must point to a reachable non-local PostgreSQL service.")
    redis_url = str(getattr(config, "redis_url", "") or "")
    if not redis_url.startswith(("redis://", "rediss://")) or "localhost" in redis_url or "127.0.0.1" in redis_url:
        issues.append("REDIS_URL must point to a reachable non-local Redis service.")
    storage_backend = getattr(config, "storage_backend", None)
    if storage_backend not in {"local", "s3"}:
        issues.append("STORAGE_BACKEND must be either local or s3.")
    elif storage_backend == "s3":
        if not getattr(config, "s3_bucket", None):
            issues.append("S3_BUCKET is required when STORAGE_BACKEND=s3.")
        if not getattr(config, "s3_access_key_id", None) or not getattr(config, "s3_secret_access_key", None):
            issues.append("S3 credentials are required when STORAGE_BACKEND=s3.")
        endpoint = urlsplit(str(getattr(config, "s3_endpoint_url", "") or "").strip())
        if (
            endpoint.scheme != "https"
            or not endpoint.hostname
            or endpoint.username is not None
            or endpoint.password is not None
            or endpoint.query
            or endpoint.fragment
        ):
            issues.append("S3_ENDPOINT_URL must be an absolute HTTPS endpoint when STORAGE_BACKEND=s3.")
        if not str(getattr(config, "s3_region", "") or "").strip():
            issues.append("S3_REGION is required when STORAGE_BACKEND=s3.")
    # Document intelligence is fully offline. Hosted OCR/chat/translation keys are
    # not deployment prerequisites and are never used as a fallback.
    issues.extend(core_model_manifest_issues(config))
    return issues



def runtime_model_dependency_issues() -> list[str]:
    """Ensure every required local inference runtime is installed in this image."""
    required = {
        "paddleocr": "paddleocr (document parser)",
        "paddle": "paddlepaddle (document parser runtime)",
        "torch": "torch (local vision/translation runtime)",
        "transformers": "transformers (local vision/translation runtime)",
        "qwen_vl_utils": "qwen-vl-utils (local visual parsing)",
        "llama_cpp": "llama-cpp-python (local GGUF tutor)",
        "IndicTransToolkit": "IndicTransToolkit (local translation)",
        "lingua": "lingua-language-detector (local language identification)",
    }
    issues = []
    for module, label in required.items():
        try:
            available = importlib.util.find_spec(module) is not None
        except (ImportError, ModuleNotFoundError, ValueError):
            available = False
        if not available:
            issues.append(f"Required offline model dependency is missing: {label}.")
    return issues


def _migration_head() -> str:
    backend_root = Path(__file__).resolve().parents[2]
    alembic_config = Config(str(backend_root / "alembic.ini"))
    script = ScriptDirectory.from_config(alembic_config)
    head = script.get_current_head()
    if not head:
        raise RuntimeError("Alembic has no single current head.")
    return head


async def run_preflight(*, probe_storage: bool = False) -> dict[str, Any]:
    results: dict[str, Any] = {
        "configuration": {"ok": False, "issues": []},
        "models": {"ok": False, "issues": []},
        "database": {"ok": False},
        "migration": {"ok": False},
        "redis": {"ok": False},
        "worker": {"ok": False},
        "storage": {"ok": not probe_storage, "probed": probe_storage},
    }
    issues = configuration_issues(settings)
    results["configuration"] = {"ok": not issues, "issues": issues}
    model_issues = runtime_model_dependency_issues()
    results["models"] = {"ok": not model_issues, "issues": model_issues}
    if issues or model_issues:
        results["ready"] = False
        return results

    try:
        async with engine.connect() as connection:
            await connection.execute(sql_text("SELECT 1"))
            results["database"] = {"ok": True}
            try:
                current = await connection.scalar(sql_text("SELECT version_num FROM alembic_version"))
                expected = _migration_head()
                results["migration"] = {
                    "ok": current == expected,
                    "current": current,
                    "expected": expected,
                }
            except Exception as exc:
                results["migration"] = {"ok": False, "error": type(exc).__name__}
    except Exception as exc:
        results["database"] = {"ok": False, "error": type(exc).__name__}

    redis_client = Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        max_connections=settings.redis_max_connections,
        socket_connect_timeout=settings.redis_connect_timeout_seconds,
        socket_timeout=settings.redis_connect_timeout_seconds,
        socket_keepalive=True,
        health_check_interval=30,
    )
    try:
        results["redis"] = {"ok": bool(await redis_client.ping())}
        results["worker"] = {
            "ok": bool(await redis_client.exists("bharatvoice:arq:worker-health"))
        }
    except Exception as exc:
        results["redis"] = {"ok": False, "error": type(exc).__name__}
        results["worker"] = {"ok": False, "error": "Redis unavailable"}
    finally:
        await redis_client.aclose()

    if probe_storage:
        from app.services.storage import get_storage

        storage = get_storage()
        key = None
        payload = b"bharatvoice-production-preflight-v1"
        try:
            key = await storage.put(payload, ".preflight")
            restored = await storage.get(key)
            if restored != payload:
                raise RuntimeError("Storage round-trip content mismatch.")
            results["storage"] = {"ok": True, "probed": True}
        except Exception as exc:
            results["storage"] = {"ok": False, "probed": True, "error": type(exc).__name__}
        finally:
            if key:
                try:
                    await storage.delete(key)
                except Exception:
                    results["storage"]["ok"] = False
                    results["storage"]["cleanup_ok"] = False

    results["ready"] = all(
        results[name]["ok"]
        for name in ("configuration", "models", "database", "migration", "redis", "worker", "storage")
    )
    return results


async def _main() -> int:
    parser = argparse.ArgumentParser(description="Run BharatVoice production preflight checks.")
    parser.add_argument(
        "--probe-storage",
        action="store_true",
        help="Perform a temporary put/get/delete check using the configured storage backend.",
    )
    args = parser.parse_args()
    report = await run_preflight(probe_storage=args.probe_storage)
    print(json.dumps(report, indent=2))
    await engine.dispose()
    return 0 if report.get("ready") else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
