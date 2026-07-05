# Controller Test Spec — URL Shortener

Use this file as the source of truth to generate **controller tests only** for the FastAPI HTTP layer.

## Scope
Create tests for these controllers in `src/url/url_controller.py`:
- `POST /api/v1/shorten`
- `GET /{short_code}`
- `GET /api/v1/shorten/{short_code}`

Do **not** test Redis, DB, repository internals, or UrlService business logic here. These are controller tests only.

## Source files
- Controller: `src/url/url_controller.py`
- DTOs: `src/url/usecases/url_dtos.py`

## Important architecture notes
- The controller imports the dependency like this:
  - `from src.conf.container import container`
- The controller calls:
  - `await container.url_service.create_short_url(request)`
  - `await container.url_service.resolve(short_code)`
  - `await container.url_service.get_stats(short_code)`

### Mocking requirement
Mock `container.url_service` with `AsyncMock`.

Very important:
- Do not restore the original `container.url_service` before the request is executed.
- If a helper like `build_app()` is used, it must leave the mocked service active while `TestClient` performs the request.
- These tests must not hit real Redis or real DB.

## FastAPI routers
From `src/url/url_controller.py`:
- `router = APIRouter(prefix="/api/v1", tags=["URL Shortener"])`
- `redirect_router = APIRouter(tags=["Redirect"])`

That means:
- Create endpoint: `POST /api/v1/shorten`
- Redirect endpoint: `GET /{short_code}`
- Stats endpoint: `GET /api/v1/shorten/{short_code}`

## Validation rules

### `short_code`
Both redirect and stats endpoints use:
- `Path(..., pattern=r"^[0-9a-zA-Z]{7}$")`

So `short_code` must:
- be exactly 7 characters
- be alphanumeric only
- allow uppercase
- allow lowercase
- allow digits

Invalid examples:
- too short
- too long
- dashes
- special characters
- unicode symbols

Note:
- Depending on FastAPI/TestClient behavior, invalid path pattern cases may return `404` or `422`.
- For those tests, allow `assert response.status_code in {404, 422}` when appropriate.

### `POST /api/v1/shorten` request body
`CreateShortUrlRequest`:
- `long_url: AnyHttpUrl`
- `ttl_hours: int | None = None`

`ttl_hours` validation:
- Uses min/max from `src.url.domain.utils`
- If outside allowed range, Pydantic validation should fail

### `POST /api/v1/shorten` response shape
Controller returns:
- `to_created_response(data=result, message="Short URL created successfully")`

Expected high-level behavior:
- HTTP `201`
- success wrapper response
- message exactly: `"Short URL created successfully"`

The wrapped payload should contain:
- `short_code`
- `long_url`
- `created_at`
- `expires_at`

## Redirect endpoint behavior
Controller code:
- `long_url = await container.url_service.resolve(short_code)`
- `return RedirectResponse(url=long_url, status_code=302)`

Expected behavior:
- HTTP `302`
- `Location` header equals the returned URL
- no JSON success wrapper here
- body should be empty or effectively empty
- service method called as:
  - `resolve(short_code)`

For not found / expired cases:
- service may raise `HTTPException(status_code=404, detail="Short URL not found or expired")`
- endpoint should return `404`

## Stats endpoint behavior
Controller code:
- `return await container.url_service.get_stats(short_code)`

Expected behavior:
- HTTP `200`
- response model is `ShortUrlStatsResponse`
- returned JSON should contain:
  - `short_code`
  - `long_url`
  - `click_count`
  - `created_at`
  - `expires_at`

For not found / expired cases:
- service may raise `HTTPException(status_code=404, detail="Short URL not found or expired")`
- endpoint should return `404`

## Test design requirements
Generate controller tests grouped by endpoint and by behavior.

Recommended structure:
- `TestCreateShortUrlHappyPath`
- `TestCreateShortUrlValidation`
- `TestCreateShortUrlErrors`
- `TestRedirectHappyPath`
- `TestRedirectInvalidPattern`
- `TestRedirectNotFound`
- `TestRedirectEdgeCases`
- `TestStatsHappyPath`
- `TestStatsInvalidPattern`
- `TestStatsNotFound`

## Required assertions

### Create endpoint
Test at least:
1. valid request returns `201`
2. wrapper message is `"Short URL created successfully"`
3. `container.url_service.create_short_url` awaited once
4. request with invalid URL fails validation
5. request with invalid `ttl_hours` fails validation
6. response includes `short_code`, `long_url`, `created_at`, `expires_at`

### Redirect endpoint
Test at least:
1. valid short code returns `302`
2. `Location` header matches mocked long URL
3. mixed-case short code is accepted
4. numeric short code is accepted
5. nonexistent or expired short code returns `404`
6. invalid path pattern cases do not call the service
7. redirect is `302`, not `301`
8. response is not JSON-wrapped

### Stats endpoint
Test at least:
1. valid short code returns `200`
2. response includes `short_code`, `long_url`, `click_count`, `created_at`, `expires_at`
3. service method `get_stats(short_code)` awaited once
4. nonexistent or expired short code returns `404`
5. invalid path pattern cases do not call the service

## What not to test here
Do not test these controller-level tests for:
- cache hit vs cache miss internals
- Redis click increment internals
- repository calls
- DB fallback
- service algorithm details

Those belong to service/repository tests, not controller tests.

## Suggested helper
Use a helper similar to this idea:

- patch `src.conf.container.container.url_service`
- create a minimal `FastAPI()` app
- include `router` and/or `redirect_router`
- return the app with the mock still active for the request lifecycle

## Final instruction for the model generating tests
Generate clean pytest tests using:
- `pytest`
- `fastapi.testclient.TestClient`
- `unittest.mock.AsyncMock`

Keep the tests isolated, deterministic, and free of real infrastructure dependencies.
