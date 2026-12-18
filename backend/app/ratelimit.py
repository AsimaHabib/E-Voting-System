"""Small in-memory sliding-window rate limiter (per client IP + rule name).

NOTE: state is per-process. With several workers/instances use a shared store (e.g. Redis)
or enforce limits at the reverse proxy as well. Run uvicorn with ``--proxy-headers`` behind
a trusted proxy so ``request.client.host`` is the real client address.
"""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from .config import get_settings

_lock = threading.Lock()
_hits: dict[str, deque] = defaultdict(deque)


def reset() -> None:
    with _lock:
        _hits.clear()


def rate_limit(name: str, limit: int, window_seconds: int):
    """FastAPI dependency factory: at most ``limit`` calls per ``window_seconds`` per client."""

    def dependency(request: Request) -> None:
        if not get_settings().rate_limit_enabled:
            return
        ip = request.client.host if request.client else "unknown"
        key = f"{name}:{ip}"
        now = time.monotonic()
        with _lock:
            q = _hits[key]
            while q and now - q[0] > window_seconds:
                q.popleft()
            if len(q) >= limit:
                retry = max(1, int(window_seconds - (now - q[0])))
                raise HTTPException(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    "Too many requests. Please slow down and try again shortly.",
                    headers={"Retry-After": str(retry)},
                )
            q.append(now)

    return dependency
