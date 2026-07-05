from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from src.conf.container import container
from src.url.domain.utils import MAX_TTL_HOURS, MIN_TTL_HOURS
from src.url.url_controller import redirect_router, router
from src.url.usecases.url_dtos import (
    CreateShortUrlRequest,
    CreateShortUrlResponse,
    ShortUrlStatsResponse,
)


def build_app() -> FastAPI:
    app = FastAPI()
    app.include_router(router)
    app.include_router(redirect_router)
    return app


def isoformat_z(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


@pytest.fixture
def url_service_mock(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    service = AsyncMock()
    monkeypatch.setattr(container, "url_service", service)
    return service


@pytest.fixture
def client(url_service_mock: AsyncMock) -> TestClient:
    return TestClient(build_app())


class TestCreateShortUrlHappyPath:
    def test_returns_201_with_success_wrapper_and_payload(
        self, client: TestClient, url_service_mock: AsyncMock
    ):
        created_at = datetime(2026, 6, 29, 12, 0, tzinfo=timezone.utc)
        expires_at = created_at + timedelta(hours=24)
        url_service_mock.create_short_url.return_value = CreateShortUrlResponse(
            short_code="AbC1234",
            long_url="https://example.com/some/path",
            created_at=created_at,
            expires_at=expires_at,
        )

        response = client.post(
            "/api/v1/shorten",
            json={
                "long_url": "https://example.com/some/path",
                "ttl_hours": 24,
            },
        )

        assert response.status_code == 201
        body = response.json()

        assert body["success"] is True
        assert body["status"] == 201
        assert body["message"] == "Short URL created successfully"
        assert body["data"]["short_code"] == "AbC1234"
        assert body["data"]["long_url"] == "https://example.com/some/path"
        assert body["data"]["created_at"] == isoformat_z(created_at)
        assert body["data"]["expires_at"] == isoformat_z(expires_at)
        assert "timestamp" in body

        url_service_mock.create_short_url.assert_awaited_once()
        request_arg = url_service_mock.create_short_url.await_args.args[0]
        assert isinstance(request_arg, CreateShortUrlRequest)
        assert str(request_arg.long_url) == "https://example.com/some/path"
        assert request_arg.ttl_hours == 24

    def test_allows_omitting_ttl_hours(
        self, client: TestClient, url_service_mock: AsyncMock
    ):
        created_at = datetime(2026, 6, 29, 12, 0, tzinfo=timezone.utc)
        expires_at = created_at + timedelta(days=30)
        url_service_mock.create_short_url.return_value = CreateShortUrlResponse(
            short_code="XYZ9876",
            long_url="https://example.org",
            created_at=created_at,
            expires_at=expires_at,
        )

        response = client.post(
            "/api/v1/shorten",
            json={"long_url": "https://example.org"},
        )

        assert response.status_code == 201
        url_service_mock.create_short_url.assert_awaited_once()
        request_arg = url_service_mock.create_short_url.await_args.args[0]
        assert request_arg.ttl_hours is None


class TestCreateShortUrlValidation:
    @pytest.mark.parametrize(
        "payload",
        [
            {"long_url": "notaurl", "ttl_hours": 24},
            {"long_url": "ftp://example.com", "ttl_hours": 24},
            {"ttl_hours": 24},
        ],
    )
    def test_rejects_invalid_url_payloads(
        self, client: TestClient, url_service_mock: AsyncMock, payload: dict
    ):
        response = client.post("/api/v1/shorten", json=payload)

        assert response.status_code == 422
        url_service_mock.create_short_url.assert_not_awaited()

    @pytest.mark.parametrize(
        "ttl_hours",
        [MIN_TTL_HOURS - 1, MAX_TTL_HOURS + 1],
    )
    def test_rejects_ttl_out_of_range(
        self, client: TestClient, url_service_mock: AsyncMock, ttl_hours: int
    ):
        response = client.post(
            "/api/v1/shorten",
            json={
                "long_url": "https://example.com",
                "ttl_hours": ttl_hours,
            },
        )

        assert response.status_code == 422
        url_service_mock.create_short_url.assert_not_awaited()


class TestCreateShortUrlErrors:
    def test_propagates_service_http_errors(
        self, client: TestClient, url_service_mock: AsyncMock
    ):
        url_service_mock.create_short_url.side_effect = HTTPException(
            status_code=409,
            detail="Short URL already exists",
        )

        response = client.post(
            "/api/v1/shorten",
            json={
                "long_url": "https://example.com",
                "ttl_hours": 8,
            },
        )

        assert response.status_code == 409
        assert response.json()["detail"] == "Short URL already exists"
        url_service_mock.create_short_url.assert_awaited_once()


class TestRedirectHappyPath:
    def test_returns_302_and_location_header(
        self, client: TestClient, url_service_mock: AsyncMock
    ):
        url_service_mock.resolve.return_value = "https://example.com/landing"

        response = client.get("/AbC1234", follow_redirects=False)

        assert response.status_code == 302
        assert response.headers["location"] == "https://example.com/landing"
        assert response.content == b""
        url_service_mock.resolve.assert_awaited_once_with("AbC1234")

    @pytest.mark.parametrize("short_code", ["AbC1234", "a1B2c3D"])
    def test_accepts_mixed_case_short_codes(
        self, client: TestClient, url_service_mock: AsyncMock, short_code: str
    ):
        url_service_mock.resolve.return_value = "https://example.com/mixed"

        response = client.get(f"/{short_code}", follow_redirects=False)

        assert response.status_code == 302
        assert response.headers["location"] == "https://example.com/mixed"
        url_service_mock.resolve.assert_awaited_once_with(short_code)

    def test_accepts_numeric_short_code(
        self, client: TestClient, url_service_mock: AsyncMock
    ):
        url_service_mock.resolve.return_value = "https://example.com/numeric"

        response = client.get("/1234567", follow_redirects=False)

        assert response.status_code == 302
        assert response.headers["location"] == "https://example.com/numeric"
        url_service_mock.resolve.assert_awaited_once_with("1234567")

    def test_response_is_not_json_wrapped(
        self, client: TestClient, url_service_mock: AsyncMock
    ):
        url_service_mock.resolve.return_value = "https://example.com/raw"

        response = client.get("/ZXCV123", follow_redirects=False)

        assert response.status_code == 302
        assert response.headers.get("content-type", "") != "application/json"
        assert "Short URL created successfully" not in response.text


class TestRedirectInvalidPattern:
    @pytest.mark.parametrize(
        "short_code",
        ["abc123", "abcdefgh", "abc-123", "abc$123", "ábc1234"],
    )
    def test_invalid_short_codes_do_not_call_service(
        self, client: TestClient, url_service_mock: AsyncMock, short_code: str
    ):
        response = client.get(f"/{short_code}", follow_redirects=False)

        assert response.status_code in {404, 422}
        url_service_mock.resolve.assert_not_awaited()


class TestRedirectNotFound:
    def test_returns_404_for_nonexistent_or_expired_code(
        self, client: TestClient, url_service_mock: AsyncMock
    ):
        url_service_mock.resolve.side_effect = HTTPException(
            status_code=404,
            detail="Short URL not found or expired",
        )

        response = client.get("/Nope404", follow_redirects=False)

        assert response.status_code == 404
        assert response.json()["detail"] == "Short URL not found or expired"
        url_service_mock.resolve.assert_awaited_once_with("Nope404")


class TestStatsHappyPath:
    def test_returns_200_with_expected_fields(
        self, client: TestClient, url_service_mock: AsyncMock
    ):
        created_at = datetime(2026, 6, 29, 12, 0, tzinfo=timezone.utc)
        expires_at = created_at + timedelta(hours=48)
        url_service_mock.get_stats.return_value = ShortUrlStatsResponse(
            short_code="StA1234",
            long_url="https://example.com/stats",
            click_count=17,
            created_at=created_at,
            expires_at=expires_at,
        )

        response = client.get("/api/v1/shorten/StA1234")

        assert response.status_code == 200
        assert response.json() == {
            "short_code": "StA1234",
            "long_url": "https://example.com/stats",
            "click_count": 17,
            "created_at": isoformat_z(created_at),
            "expires_at": isoformat_z(expires_at),
        }
        url_service_mock.get_stats.assert_awaited_once_with("StA1234")


class TestStatsInvalidPattern:
    @pytest.mark.parametrize(
        "short_code",
        ["abc123", "abcdefgh", "abc-123", "abc$123", "中bc1234"],
    )
    def test_invalid_short_codes_do_not_call_service(
        self, client: TestClient, url_service_mock: AsyncMock, short_code: str
    ):
        response = client.get(f"/api/v1/shorten/{short_code}")

        assert response.status_code in {404, 422}
        url_service_mock.get_stats.assert_not_awaited()


class TestStatsNotFound:
    def test_returns_404_for_nonexistent_or_expired_code(
        self, client: TestClient, url_service_mock: AsyncMock
    ):
        url_service_mock.get_stats.side_effect = HTTPException(
            status_code=404,
            detail="Short URL not found or expired",
        )

        response = client.get("/api/v1/shorten/Miss404")

        assert response.status_code == 404
        assert response.json()["detail"] == "Short URL not found or expired"
        url_service_mock.get_stats.assert_awaited_once_with("Miss404")
