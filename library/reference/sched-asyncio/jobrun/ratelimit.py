"""Token-bucket rate limiting."""
from dataclasses import dataclass

EPSILON = 1e-9


@dataclass(frozen=True)
class RateLimit:
    """At most `burst` attempts at once, refilled at `rate` tokens per second."""
    rate: float
    burst: int = 1

    def __post_init__(self):
        if self.rate <= 0:
            raise ValueError("rate must be > 0")
        if not isinstance(self.burst, int) or self.burst < 1:
            raise ValueError("burst must be an int >= 1")


class TokenBucket:
    """A bucket of up to `burst` tokens that refills continuously at `rate` tokens per second.

    The bucket starts full. Time is passed in explicitly (`now`), so the bucket works with any clock.
    """

    def __init__(self, rate: float, burst: int):
        self.rate = float(rate)
        self.burst = burst
        self._tokens = float(burst)
        self._last = None

    def _refill(self, now: float) -> None:
        if self._last is not None and now > self._last:
            self._tokens = min(float(self.burst), self._tokens + (now - self._last) * self.rate)
        self._last = now

    def tokens(self, now: float) -> float:
        """Tokens available at time `now` (never more than `burst`)."""
        self._refill(now)
        return min(self._tokens, float(self.burst))

    def wait_time(self, now: float) -> float:
        """Seconds until one token is available (0.0 if one is available now)."""
        self._refill(now)
        missing = 1.0 - self._tokens
        if missing <= EPSILON:
            return 0.0
        return missing / self.rate

    def take(self, now: float) -> None:
        """Remove one token. Call only when wait_time(now) == 0."""
        self._refill(now)
        if self._tokens < 1.0 - EPSILON:
            raise RuntimeError("TokenBucket.take() without an available token")
        self._tokens = max(0.0, self._tokens - 1.0)
