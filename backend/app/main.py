import hashlib
import hmac
import ipaddress
from collections import defaultdict
from contextlib import asynccontextmanager
from time import time
from uuid import uuid4

import structlog
from arq.connections import ArqRedis
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import text as sql_text

from app.api import ai, auth, documents, languages, live_translation, video_learning
from app.core.config import settings
from app.core.database import engine
from app.core.redis import close_redis_pool, open_redis_pool
from app.models import entities  # noqa: F401

structlog.configure(processors=[structlog.processors.TimeStamper(fmt="iso"), structlog.processors.JSONRenderer()])
logger = structlog.get_logger(__name__)
redis_client: ArqRedis | None = None
local_buckets: dict[str, tuple[int, int]] = defaultdict(lambda: (0, 0))

RATE_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


def resolve_client_ip(
    peer_host: str | None,
    forwarded_for: str | None,
    trusted_proxy_cidrs: str,
) -> str:
    """Resolve a client address without trusting arbitrary forwarded headers."""
    try:
        peer = ipaddress.ip_address(peer_host or "")
    except ValueError:
        return "unknown"

    networks = [
        ipaddress.ip_network(item.strip(), strict=False)
        for item in trusted_proxy_cidrs.split(",")
        if item.strip()
    ]

    def is_trusted(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
        return any(
            address.version == network.version and address in network
            for network in networks
        )

    if not is_trusted(peer):
        return str(peer)

    chain = [
        item.strip()
        for item in (forwarded_for or "").split(",")
        if item.strip()
    ]
    chain.append(str(peer))
    for item in reversed(chain):
        try:
            address = ipaddress.ip_address(item)
        except ValueError:
            continue
        if not is_trusted(address):
            return str(address)
    return str(peer)


def api_documentation_options(app_env: str, enabled: bool = False) -> dict[str, str | None]:
    """Expose interactive API discovery only by explicit development opt-in."""
    if app_env.lower() != "development" or not enabled:
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {
        "docs_url": "/docs",
        "redoc_url": "/redoc",
        "openapi_url": "/openapi.json",
    }


def readiness_payload(is_ready: bool) -> dict[str, str]:
    """Public probes report aggregate state only, never dependency-level diagnostics."""
    return {"status": "ready" if is_ready else "not_ready"}


def response_cache_control(
    method: str,
    path: str,
    status_code: int,
    api_v1_prefix: str = "/api/v1",
) -> str:
    """Cache only the anonymous, configuration-derived language catalogue."""
    if (
        method.upper() == "GET"
        and path == f"{api_v1_prefix}/languages"
        and status_code == 200
    ):
        return "public, max-age=300, s-maxage=900, stale-while-revalidate=3600"
    return "no-store"


def apply_security_headers(response: Response) -> Response:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "microphone=(self), camera=(self), geolocation=()"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Cross-Origin-Resource-Policy"] = "same-site"
    response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
    if settings.app_env in {"production", "staging"}:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Cache-Control"] = "no-store"
    return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    global redis_client
    redis_client = await open_redis_pool()
    try:
        yield
    finally:
        try:
            await close_redis_pool()
        finally:
            redis_client = None
            await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
    debug=settings.app_env.lower() == "development" and settings.api_docs_enabled,
    **api_documentation_options(settings.app_env, settings.api_docs_enabled),
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "Idempotency-Key"],
)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=settings.allowed_hostnames if settings.app_env in {"production", "staging"} else ["*"],
)


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    error_id = uuid4().hex
    logger.error(
        "unhandled_application_error",
        error_id=error_id,
        error_type=type(exc).__name__,
    )
    return apply_security_headers(
        JSONResponse(
            status_code=500,
            content={
                "detail": "An unexpected server error occurred.",
                "error_id": error_id,
            },
        )
    )


@app.middleware("http")
async def security_and_rate_limit(request: Request, call_next):
    if request.method in {"POST", "DELETE", "PUT", "PATCH"}:
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") not in settings.allowed_origins:
            return apply_security_headers(
                JSONResponse(status_code=403, content={"detail": "Request origin is not allowed"})
            )

    path = request.url.path
    is_probe = path in {"/", "/health"}
    is_public_docs = (
        settings.app_env == "development"
        and settings.api_docs_enabled
        and path.startswith(("/docs", "/redoc", "/openapi.json"))
    )
    if not (is_probe or is_public_docs):
        peer_host = request.client.host if request.client else None
        ip = resolve_client_ip(
            peer_host,
            request.headers.get("x-forwarded-for"),
            settings.trusted_proxy_cidrs,
        )
        if path.endswith(("/auth/login", "/auth/register", "/auth/forgot-password")):
            limit = 8
        elif path.endswith("/auth/reset-password"):
            limit = 10
        elif path.endswith("/ai/video-dubbing") and request.method == "POST":
            limit = 3
        elif path.endswith("/documents") and request.method == "POST":
            limit = 12
        elif path.endswith("/ai/translate"):
            limit = 15
        elif path.endswith("/ai/detect-language"):
            limit = 30
        elif path == "/ready":
            limit = 10
        else:
            limit = 120
        window = int(time() // 60)
        rate_subject = f"{ip}:{request.method}:{path}"
        rate_digest = hmac.new(
            settings.secret_key.encode("utf-8"),
            rate_subject.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()[:32]
        key = f"rate:{rate_digest}:{window}"
        try:
            if redis_client is None:
                raise RedisError("Redis client is not ready")
            count = int(await redis_client.eval(RATE_LIMIT_SCRIPT, 1, key, 60))
        except RedisError:
            if settings.app_env in {"production", "staging"}:
                return apply_security_headers(
                    JSONResponse(
                        status_code=503,
                        content={"detail": "Request protection is temporarily unavailable"},
                    )
                )
            count, old_window = local_buckets[key]
            count = count + 1 if old_window == window else 1
            local_buckets[key] = (count, window)
        if count > limit:
            return apply_security_headers(
                JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests. Please try again shortly."},
                    headers={"Retry-After": "60"},
                )
            )

    response = await call_next(request)
    response = apply_security_headers(response)
    response.headers["Cache-Control"] = response_cache_control(
        request.method, path, response.status_code, settings.api_v1_prefix
    )
    return response


@app.api_route("/", methods=["GET", "HEAD"], tags=["operations"], include_in_schema=False)
async def root():
    return {"status": "ok"}


@app.get("/health", include_in_schema=False)
async def health():
    return {"status": "ok"}


@app.get("/ready", include_in_schema=False)
async def ready():
    checks = {"database": False, "redis": False, "worker": False}
    try:
        async with engine.connect() as connection:
            await connection.execute(sql_text("SELECT 1"))
        checks["database"] = True
    except Exception as exc:
        logger.warning(
            "readiness_dependency_check_failed",
            dependency="database",
            error_type=type(exc).__name__,
        )
    try:
        if redis_client is not None:
            checks["redis"] = bool(await redis_client.ping())
            checks["worker"] = bool(await redis_client.exists("bharatvoice:arq:worker-health"))
        else:
            logger.warning(
                "readiness_dependency_check_failed",
                dependency="redis",
                error_type="client_unavailable",
            )
    except RedisError as exc:
        logger.warning(
            "readiness_dependency_check_failed",
            dependency="redis",
            error_type=type(exc).__name__,
        )
    is_ready = all(checks.values())
    return JSONResponse(
        status_code=200 if is_ready else 503,
        content=readiness_payload(is_ready),
    )


app.include_router(auth.router, prefix=settings.api_v1_prefix)
app.include_router(documents.router, prefix=settings.api_v1_prefix)
app.include_router(ai.router, prefix=settings.api_v1_prefix)
app.include_router(live_translation.router, prefix=settings.api_v1_prefix)
app.include_router(video_learning.router, prefix=settings.api_v1_prefix)
app.include_router(languages.router, prefix=settings.api_v1_prefix)
