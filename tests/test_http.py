import pytest
import requests

from italy_power.http import RateLimiter, is_transient, with_retries


def _http_error(status: int) -> requests.HTTPError:
    response = requests.Response()
    response.status_code = status
    return requests.HTTPError(response=response)


def test_is_transient() -> None:
    assert is_transient(requests.ConnectionError())
    assert is_transient(_http_error(429))
    assert is_transient(_http_error(503))
    assert not is_transient(_http_error(400))
    assert not is_transient(ValueError())


def test_with_retries_retries_transient_then_succeeds() -> None:
    calls, waits = [], []

    def flaky() -> str:
        calls.append(1)
        if len(calls) < 3:
            raise requests.ConnectionError()
        return "ok"

    assert with_retries(flaky, base_delay=1.0, sleep=waits.append) == "ok"
    assert waits == [1.0, 2.0]


def test_with_retries_does_not_retry_permanent_errors() -> None:
    def bad() -> None:
        raise _http_error(400)

    with pytest.raises(requests.HTTPError):
        with_retries(bad, sleep=lambda _: None)


def test_with_retries_gives_up_after_attempts() -> None:
    def always_down() -> None:
        raise requests.ConnectionError()

    with pytest.raises(requests.ConnectionError):
        with_retries(always_down, attempts=3, sleep=lambda _: None)


def test_rate_limiter_allows_burst_then_waits_for_window() -> None:
    now = [0.0]
    waits: list[float] = []

    def sleep(seconds: float) -> None:
        waits.append(seconds)
        now[0] += seconds

    limiter = RateLimiter(max_calls=3, period=60.0, clock=lambda: now[0], sleep=sleep)
    for _ in range(3):
        limiter.acquire()
    assert waits == []
    limiter.acquire()  # fourth call within the window must wait for the first to expire
    assert waits == [60.0]
    assert now[0] == 60.0


def test_rate_limiter_never_exceeds_limit_in_any_window() -> None:
    now = [0.0]
    stamps: list[float] = []

    def sleep(seconds: float) -> None:
        now[0] += seconds

    limiter = RateLimiter(max_calls=5, period=10.0, clock=lambda: now[0], sleep=sleep)
    for _ in range(40):
        limiter.acquire()
        stamps.append(now[0])
    for i, start in enumerate(stamps):
        assert sum(start <= s < start + 10.0 for s in stamps[i:]) <= 5


def test_rate_limiter_rejects_invalid_limits() -> None:
    with pytest.raises(ValueError, match="max_calls"):
        RateLimiter(max_calls=0)
