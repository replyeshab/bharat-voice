from collections import defaultdict
from contextlib import asynccontextmanager
from time import time

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text as sql_text

from app.api import ai, auth, documents, languages, live_translation, video_learning
from app.core.config import settings
from app.core.database import engine
from app.models import entities  # noqa: F401

structlog.configure(processors=[structlog.processors.TimeStamper(fmt="iso"), structlog.processors.JSONRenderer()])
redis_client: Redis | None = None
local_buckets: dict[str, tuple[int, int]] = defaultdict(lambda: (0, 0))


@asynccontextmanager
async def lifespan(app: FastAPI):
    global redis_client
    redis_client = Redis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)
    yield
    if redis_client:
        await redis_client.aclose()
    await engine.dispose()


app = FastAPI(title=settings.app_name, version="0.1.0", docs_url="/docs", redoc_url="/redoc", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "Idempotency-Key"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hostnames if settings.app_env == "production" else ["*"])


@app.middleware("http")
async def security_and_rate_limit(request: Request, call_next):
    if request.method in {"POST", "DELETE", "PUT", "PATCH"}:
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") not in settings.allowed_origins:
            return JSONResponse(status_code=403, content={"detail": "Request origin is not allowed"})

    path = request.url.path
    is_probe = path in {"/", "/health", "/ready"}
    is_public_docs = path.startswith(("/docs", "/redoc", "/openapi.json"))
    if not (is_probe or is_public_docs):
        ip = request.client.host if request.client else "unknown"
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
        else:
            limit = 120
        window = int(time() // 60)
        key = f"rate:{ip}:{path}:{window}"
        try:
            if redis_client is None:
                raise RedisError("Redis client is not ready")
            count = await redis_client.incr(key)
            if count == 1:
                await redis_client.expire(key, 60)
        except RedisError:
            if settings.app_env == "production":
                return JSONResponse(status_code=503, content={"detail": "Rate limiting service is unavailable"})
            count, old_window = local_buckets[key]
            count = count + 1 if old_window == window else 1
            local_buckets[key] = (count, window)
        if count > limit:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please try again shortly."},
                headers={"Retry-After": "60"},
            )

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "microphone=(self), camera=(self), geolocation=()"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Cross-Origin-Resource-Policy"] = "same-site"
    response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
    if settings.app_env == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.api_route("/", methods=["GET", "HEAD"], tags=["operations"], include_in_schema=False)
async def root():
    return {
        "service": "bharat-voice-api",
        "status": "running",
        "health": "/health",
        "readiness": "/ready",
        "documentation": "/docs",
    }


@app.get("/health", tags=["operations"])
async def health():
    return {"status": "ok", "service": "bharat-voice-api"}


@app.get("/ready", tags=["operations"])
async def ready():
    checks = {"database": False, "redis": False, "worker": False}
    try:
        async with engine.connect() as connection:
            await connection.execute(sql_text("SELECT 1"))
        checks["database"] = True
    except Exception:
        pass
    try:
        if redis_client is not None:
            checks["redis"] = bool(await redis_client.ping())
            checks["worker"] = bool(await redis_client.exists("bharatvoice:arq:worker-health"))
    except RedisError:
        pass
    is_ready = all(checks.values())
    return JSONResponse(status_code=200 if is_ready else 503, content={"ready": is_ready, "checks": checks})


app.include_router(auth.router, prefix=settings.api_v1_prefix)
app.include_router(documents.router, prefix=settings.api_v1_prefix)
app.include_router(ai.router, prefix=settings.api_v1_prefix)
app.include_router(live_translation.router, prefix=settings.api_v1_prefix)
app.include_router(video_learning.router, prefix=settings.api_v1_prefix)
app.include_router(languages.router, prefix=settings.api_v1_prefix)
