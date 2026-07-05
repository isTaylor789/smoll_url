from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from src.helpers.rate_limit import IPRateLimiter
from src.helpers.logger import log


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Aplica rate limit por IP a requests públicos."""

    EXEMPT_PATHS = {"/health", "/openapi.json"}
    EXEMPT_PREFIXES = ("/docs", "/redoc")

    def __init__(self, app, rate_limiter: IPRateLimiter) -> None:
        super().__init__(app)
        self._rate_limiter = rate_limiter

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        if request.method == "OPTIONS" or self._is_exempt(path):
            return await call_next(request)

        ip = request.client.host if request.client else "unknown"
        result = await self._rate_limiter.check(ip)

        if not result["allowed"]:
            log.warning("Rate limit | IP={} | path={}", ip, path)
            return JSONResponse(
                status_code=429,
                content={
                    "success": False,
                    "status": 429,
                    "error_code": "TOO_MANY_REQUESTS",
                    "message": "Rate limit exceeded",
                    "details": [
                        {
                            "property": "ip",
                            "constraints": (
                                f"Too many requests from '{ip}'. "
                                f"Retry in {result['retry_after']}s."
                            ),
                            "value": ip,
                        }
                    ],
                },
                headers={
                    "Retry-After": str(result["retry_after"]),
                    "X-RateLimit-Remaining": "0",
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Remaining"] = str(result["remaining"])
        return response

    def _is_exempt(self, path: str) -> bool:
        return path in self.EXEMPT_PATHS or path.startswith(self.EXEMPT_PREFIXES)
