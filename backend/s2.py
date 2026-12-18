"""One small Semantic Scholar client shared by every S2 call in Rezno.

What it guarantees (these are the promises the API key request form asks for):
  * the key goes in the `x-api-key` header, read from S2_API_KEY (or SEMANTIC_SCHOLAR_API_KEY);
  * requests from every thread are spaced at least 1.05s apart (the key's limit is 1 request/second);
  * HTTP 429 and 5xx are retried with exponential backoff plus jitter (1s, 2s, 4s, 8s ...), honoring
    a Retry-After header when the server sends one;
  * identical requests are cached in memory for an hour, so a repeated question does not spend quota;
  * only the fields a caller asks for are requested (callers pass `fields`).
"""

import json
import logging
import os
import random
import threading
import time
from typing import Any

import requests

logger = logging.getLogger(__name__)

GRAPH = "https://api.semanticscholar.org/graph/v1"
RECOMMENDATIONS = "https://api.semanticscholar.org/recommendations/v1"
MAX_ATTEMPTS = 5          # with an API key
KEYLESS_ATTEMPTS = 2      # the shared unauthenticated pool is saturated; retrying hard only slows searches
BACKOFF_CAP_S = 30.0
MIN_INTERVAL_S = 1.05     # the key allows 1 request/second across ALL endpoints; stay just under it
CACHE_TTL_S = 3600
CACHE_MAX = 256
USER_AGENT = {"User-Agent": "Rezno/0.3 (research agent)"}

_cache: dict[str, tuple[float, Any]] = {}
_lock = threading.Lock()
_pace_lock = threading.Lock()
_last_call = 0.0


class S2Error(Exception):
    """A Semantic Scholar call that failed after its retries."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def api_key() -> str | None:
    return os.environ.get("S2_API_KEY") or os.environ.get("SEMANTIC_SCHOLAR_API_KEY") or None


def _headers() -> dict[str, str]:
    headers = dict(USER_AGENT)
    if api_key():
        headers["x-api-key"] = api_key()  # type: ignore[assignment]
    return headers


def _pace() -> None:
    """Block until at least MIN_INTERVAL_S has passed since the previous request (any thread).

    Search runs its sources in parallel threads, so without this two Semantic Scholar calls could land
    in the same second and the second would be rejected. Only applies with a key (1 req/s plan).
    """
    global _last_call
    if not api_key():
        return
    with _pace_lock:
        wait = _last_call + MIN_INTERVAL_S - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()


def _delay(attempt: int, retry_after: str | None) -> float:
    """Exponential backoff: 1, 2, 4, 8 ... seconds (capped), plus a little jitter."""
    if retry_after:
        try:
            return min(BACKOFF_CAP_S, max(0.0, float(retry_after)))
        except ValueError:
            pass
    return min(BACKOFF_CAP_S, 2.0**attempt) + random.uniform(0, 0.5)


def request(method: str, url: str, *, params: dict | None = None, json_body: Any = None, cache: bool = True, timeout: int = 20) -> Any:
    """Call Semantic Scholar with retries and caching. Raises S2Error when it still fails."""
    key = json.dumps([method, url, params, json_body], sort_keys=True, default=str)
    if cache:
        with _lock:
            hit = _cache.get(key)
            if hit and time.time() - hit[0] < CACHE_TTL_S:
                return hit[1]

    attempts = MAX_ATTEMPTS if api_key() else KEYLESS_ATTEMPTS
    last = "unknown error"
    status: int | None = None
    for attempt in range(attempts):
        _pace()
        try:
            resp = requests.request(method, url, params=params, json=json_body, headers=_headers(), timeout=timeout)
        except requests.RequestException as exc:
            last, status = f"network error: {exc.__class__.__name__}", None
        else:
            status = resp.status_code
            if status == 200:
                data = resp.json()
                if cache:
                    with _lock:
                        if len(_cache) >= CACHE_MAX:
                            _cache.pop(next(iter(_cache)))
                        _cache[key] = (time.time(), data)
                return data
            retryable = status == 429 or status >= 500
            last = "rate limited" + ("" if api_key() else " (set S2_API_KEY for a higher limit)") if status == 429 else f"HTTP {status}"
            if not retryable:
                raise S2Error(last, status)
            wait = _delay(attempt, resp.headers.get("Retry-After"))
            if attempt < attempts - 1:
                logger.info("semantic scholar %s, retrying in %.1fs (attempt %d/%d)", last, wait, attempt + 1, attempts)
                time.sleep(wait)
            continue
        if attempt < attempts - 1:
            time.sleep(_delay(attempt, None))
    raise S2Error(last, status)


def get(path: str, params: dict | None = None, **kw: Any) -> Any:
    """GET on the Academic Graph API, e.g. get("/paper/search", {"query": ..., "fields": ...})."""
    return request("GET", f"{GRAPH}{path}", params=params, **kw)


def post(path: str, params: dict | None = None, json_body: Any = None, **kw: Any) -> Any:
    return request("POST", f"{GRAPH}{path}", params=params, json_body=json_body, **kw)


def clear_cache() -> None:
    with _lock:
        _cache.clear()
