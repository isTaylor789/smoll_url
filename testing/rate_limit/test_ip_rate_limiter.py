from unittest.mock import AsyncMock

import pytest

from src.helpers.rate_limit import (
    IPRateLimiter,
    _IP_RATE_LIMIT_MAX_TOKENS,
    _IP_RATE_LIMIT_TTL_SECONDS,
    _IP_RATE_LIMIT_WINDOW_SECONDS,
)


@pytest.mark.asyncio
async def test_ip_rate_limiter_uses_expected_redis_key_and_args():
    redis = AsyncMock()
    redis.eval.return_value = [1, 99, 0, 1]

    limiter = IPRateLimiter(redis=redis)

    result = await limiter.check("203.0.113.10")

    redis.eval.assert_awaited_once()
    args = redis.eval.await_args.args
    assert args[1] == 1
    assert args[2] == "rate_limit:203.0.113.10"
    assert args[4] == _IP_RATE_LIMIT_MAX_TOKENS
    assert args[5] == _IP_RATE_LIMIT_WINDOW_SECONDS
    assert args[6] == _IP_RATE_LIMIT_TTL_SECONDS
    assert result == {"allowed": True, "remaining": 99, "retry_after": 0, "reset": True}


@pytest.mark.asyncio
async def test_ip_rate_limiter_returns_blocked_payload():
    redis = AsyncMock()
    redis.eval.return_value = [0, 0, 37, 0]

    limiter = IPRateLimiter(redis=redis)

    result = await limiter.check("198.51.100.8")

    assert result == {"allowed": False, "remaining": 0, "retry_after": 37, "reset": False}
