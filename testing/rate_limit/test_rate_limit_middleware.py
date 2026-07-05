from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from src.middlewares.rate_limit_middleware import RateLimitMiddleware


def build_app(rate_limiter: AsyncMock) -> FastAPI:
    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, rate_limiter=rate_limiter)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/limited")
    async def limited():
        return {"ok": True}

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


def test_middleware_adds_remaining_header_on_success():
    limiter = AsyncMock()
    limiter.check.return_value = {"allowed": True, "remaining": 42, "retry_after": 0, "reset": False}
    client = TestClient(build_app(limiter))

    response = client.get("/limited")

    assert response.status_code == 200
    assert response.headers["X-RateLimit-Remaining"] == "42"
    limiter.check.assert_awaited_once_with("testclient")


def test_middleware_returns_429_with_retry_headers():
    limiter = AsyncMock()
    limiter.check.return_value = {"allowed": False, "remaining": 0, "retry_after": 19, "reset": False}
    client = TestClient(build_app(limiter))

    response = client.get("/limited", headers={"Origin": "https://example.com"})

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "19"
    assert response.headers["X-RateLimit-Remaining"] == "0"
    assert response.headers["access-control-allow-origin"] == "*"
    assert response.json()["error_code"] == "TOO_MANY_REQUESTS"


def test_middleware_skips_exempt_paths():
    limiter = AsyncMock()
    client = TestClient(build_app(limiter))

    response = client.get("/health")

    assert response.status_code == 200
    limiter.check.assert_not_awaited()


def test_middleware_skips_options_requests():
    limiter = AsyncMock()
    client = TestClient(build_app(limiter))

    response = client.options("/limited")

    assert response.status_code in {200, 405}
    limiter.check.assert_not_awaited()
