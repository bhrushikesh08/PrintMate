import time
from collections import defaultdict, deque
from threading import Lock
from typing import Deque, Dict

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class InMemoryRateLimiter:
    def __init__(self) -> None:
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, max_requests: int, window_seconds: int = 60) -> None:
        settings = get_settings()
        if not settings.RATE_LIMIT_ENABLED:
            return
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait a moment and try again.",
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = InMemoryRateLimiter()


def get_client_ip(request: Request) -> str:
    settings = get_settings()
    if settings.TRUST_PROXY_HEADERS:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            first_hop = xff.split(",")[0].strip()
            if first_hop:
                return first_hop
    return request.client.host if request.client else "unknown"


def limit_login(request: Request) -> None:
    settings = get_settings()
    ip = get_client_ip(request)
    rate_limiter.check(f"login:{ip}", settings.RATE_LIMIT_LOGIN_PER_MINUTE, 60)


def limit_upload(request: Request) -> None:
    settings = get_settings()
    ip = get_client_ip(request)
    rate_limiter.check(f"upload:{ip}", settings.RATE_LIMIT_UPLOAD_PER_MINUTE, 60)


def limit_refresh(request: Request) -> None:
    settings = get_settings()
    ip = get_client_ip(request)
    rate_limiter.check(f"refresh:{ip}", settings.RATE_LIMIT_REFRESH_PER_MINUTE, 60)


def limit_agent_register(request: Request) -> None:
    settings = get_settings()
    ip = get_client_ip(request)
    rate_limiter.check(
        f"agent_register:{ip}", settings.RATE_LIMIT_AGENT_REGISTER_PER_MINUTE, 60
    )
