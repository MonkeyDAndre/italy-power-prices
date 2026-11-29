"""HTTP session with retries, and a generic retry helper for client libraries."""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENT = "italy-power/0.1 (personal research project)"
TRANSIENT_STATUS = frozenset({429, 500, 502, 503, 504})


def make_session() -> requests.Session:
    retry = Retry(
        total=5,
        backoff_factor=1.0,
        status_forcelist=sorted(TRANSIENT_STATUS),
        allowed_methods=("GET",),
    )
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def download(url: str, session: requests.Session | None = None, timeout: float = 60) -> bytes:
    response = (session or make_session()).get(url, timeout=timeout)
    response.raise_for_status()
    return response.content


def is_transient(exc: BaseException) -> bool:
    if isinstance(exc, requests.ConnectionError | requests.Timeout):
        return True
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return exc.response.status_code in TRANSIENT_STATUS
    return False


def with_retries[T](
    fn: Callable[[], T],
    attempts: int = 5,
    base_delay: float = 2.0,
    is_retryable: Callable[[BaseException], bool] = is_transient,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Call `fn`, retrying transient failures with exponential backoff."""
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except Exception as exc:
            if attempt == attempts or not is_retryable(exc):
                raise
            sleep(base_delay * 2 ** (attempt - 1))
    raise AssertionError("unreachable")


class RateLimiter:
    """Thread-safe sliding-window limiter: at most `max_calls` acquisitions per `period` seconds."""

    def __init__(
        self,
        max_calls: int,
        period: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if max_calls < 1:
            raise ValueError("max_calls must be at least 1")
        self._max_calls = max_calls
        self._period = period
        self._clock = clock
        self._sleep = sleep
        self._slots: deque[float] = deque()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        """Block until a call is allowed, then reserve its slot."""
        with self._lock:
            now = self._clock()
            while self._slots and self._slots[0] <= now - self._period:
                self._slots.popleft()
            if len(self._slots) < self._max_calls:
                self._slots.append(now)
                return
            # The window is full: take the slot of the oldest call once it expires.
            slot = self._slots.popleft() + self._period
            self._slots.append(slot)
        self._sleep(max(0.0, slot - now))
