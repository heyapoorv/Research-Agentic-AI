"""
Redis-backed rate limiting middleware.
"""
from fastapi import Request, HTTPException, status
import redis.asyncio as redis
import time
import uuid
from typing import Optional

from app.core.config import settings

_redis_client: Optional[redis.Redis] = None

async def get_redis_client() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client

class RateLimiter:
    def __init__(self, requests: int, window_seconds: int):
        self.requests = requests
        self.window_seconds = window_seconds

    async def __call__(self, request: Request):
        client = await get_redis_client()
        # Use client IP as fallback, but ideally use user ID if authenticated
        identifier = request.client.host if request.client else "unknown"
        
        # If user is attached to request state (from auth dependency), use their ID
        if hasattr(request.state, "user_id"):
            identifier = request.state.user_id
            
        key = f"rate_limit:{request.url.path}:{identifier}"
        
        current_time = int(time.time())
        window_start = current_time - self.window_seconds
        
        # Clean up old requests outside the window
        await client.zremrangebyscore(key, 0, window_start)
        
        # Count requests in the current window
        request_count = await client.zcard(key)
        
        if request_count >= self.requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded",
                headers={"Retry-After": str(self.window_seconds)}
            )
            
        # Add current request with a unique member ID so multiple requests in the same second count
        await client.zadd(key, {f"{current_time}:{uuid.uuid4().hex[:8]}": current_time})
        await client.expire(key, self.window_seconds)

# Pre-configured limiters
auth_rate_limit = RateLimiter(requests=10, window_seconds=60) # 10 requests per minute
creation_rate_limit = RateLimiter(requests=5, window_seconds=60) # 5 requests per minute
