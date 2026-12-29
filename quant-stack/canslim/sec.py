"""One door to SEC for the whole scan: under 10 requests a second, and a "too busy" answer is waited out.

SEC answers 429 (sometimes 5xx) when an address asks too fast. ``get`` waits as long as SEC's
``Retry-After`` says, or 2, 4, 8, 16 seconds without one, and holds every other SEC request back
meanwhile. When it still fails the caller gets an exception, and ``why_unread`` says whether the
document exists but could not be read: that is never the same as "the company reports nothing".
"""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx

MIN_GAP = 0.12       # seconds between requests: about 8 a second, SEC allows 10
TRIES = 5
BACKOFF = 2.0
MAX_WAIT = 60.0      # the longest single wait
GIVE_UP_AFTER = 3    # documents failing in a row before the rest get a single try each

_lock = threading.Lock()
_next_at = 0.0       # no request to SEC before this moment (time.monotonic)
_failed = 0          # documents that failed in a row


def _turn() -> None:
    """Wait for this request's turn."""
    global _next_at  # noqa: PLW0603
    with _lock:
        wait = _next_at - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _next_at = max(_next_at, time.monotonic()) + MIN_GAP


def _hold(seconds: float) -> None:
    """No request to SEC for this long."""
    global _next_at  # noqa: PLW0603
    with _lock:
        _next_at = max(_next_at, time.monotonic() + seconds)


def _retry_after(r: httpx.Response) -> float | None:
    """``Retry-After`` in seconds: SEC may send a number or a date."""
    v = r.headers.get("Retry-After")
    if not v:
        return None
    try:
        return max(0.0, float(v))
    except ValueError:
        pass
    try:
        return max(0.0, (parsedate_to_datetime(v) - datetime.now(UTC)).total_seconds())
    except (TypeError, ValueError):
        return None


def get(http: httpx.Client, url: str) -> httpx.Response:
    """GET with waits and retries on 429, 5xx and network errors. Raises an ``httpx.HTTPError``."""
    global _failed  # noqa: PLW0603
    tries = TRIES if _failed < GIVE_UP_AFTER else 1
    for n in range(tries):
        _turn()
        after = None
        try:
            r = http.get(url)
            r.raise_for_status()
        except httpx.HTTPStatusError as e:
            if e.response.status_code != 429 and e.response.status_code < 500:
                raise  # a real answer (not found, not allowed): asking again changes nothing
            err: httpx.HTTPError = e
            after = _retry_after(e.response)
        except httpx.TransportError as e:
            err = e
        else:
            _failed = 0
            return r
        if n < tries - 1:
            _hold(min(MAX_WAIT, BACKOFF * 2**n if after is None else after))
    _failed += 1
    raise err


def why_unread(e: Exception) -> str:
    """Why a document that exists could not be read ("" when SEC says there is no such document)."""
    if isinstance(e, httpx.HTTPStatusError):
        code = e.response.status_code
        return "" if code in (404, 410) else f"HTTP {code}"
    return "network error" if isinstance(e, httpx.TransportError) else f"error: {e}"[:80]
