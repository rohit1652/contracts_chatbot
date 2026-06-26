"""
Rate limiting module for API calls.
Implements token bucket algorithm with exponential backoff.
"""
import time
import logging
from typing import Optional, Dict, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from functools import wraps
import threading

from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type
)

from src.config import Config

logger = logging.getLogger(__name__)


@dataclass
class RateLimitConfig:
    """Configuration for rate limiting."""
    requests_per_minute: int = 100
    requests_per_hour: int = 1000
    burst_size: int = 10
    enable_rate_limiting: bool = True


@dataclass
class TokenBucket:
    """Token bucket for rate limiting."""
    capacity: int
    tokens: float
    rate: float  # tokens per second
    last_update: float = field(default_factory=time.time)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def consume(self, tokens: int = 1) -> bool:
        """
        Try to consume tokens from the bucket.

        Args:
            tokens: Number of tokens to consume

        Returns:
            True if tokens were consumed, False if rate limited
        """
        with self._lock:
            now = time.time()
            elapsed = now - self.last_update

            # Add tokens based on elapsed time
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
            self.last_update = now

            if self.tokens >= tokens:
                self.tokens -= tokens
                return True
            return False

    def get_wait_time(self, tokens: int = 1) -> float:
        """
        Get time to wait for tokens to be available.

        Args:
            tokens: Number of tokens needed

        Returns:
            Wait time in seconds
        """
        with self._lock:
            now = time.time()
            elapsed = now - self.last_update
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
            self.last_update = now

            if self.tokens >= tokens:
                return 0.0

            needed = tokens - self.tokens
            return needed / self.rate


class RateLimiter:
    """
    Rate limiter using token bucket algorithm.
    """

    def __init__(self, config: Optional[RateLimitConfig] = None):
        """
        Initialize rate limiter.

        Args:
            config: Rate limit configuration
        """
        self.config = config or RateLimitConfig()
        self.minute_bucket = TokenBucket(
            capacity=self.config.burst_size,
            tokens=self.config.burst_size,
            rate=self.config.requests_per_minute / 60.0
        )
        self.hour_bucket = TokenBucket(
            capacity=self.config.requests_per_hour / 60,  # Allow bursts over an hour
            tokens=self.config.requests_per_hour / 60,
            rate=self.config.requests_per_hour / 3600.0
        )
        self._request_count = 0
        self._limited_count = 0

    def can_make_request(self) -> tuple[bool, Optional[float]]:
        """
        Check if a request can be made.

        Returns:
            Tuple of (allowed, wait_time_seconds)
        """
        if not self.config.enable_rate_limiting:
            return True, None

        # Check minute bucket
        if not self.minute_bucket.consume(1):
            wait_time = self.minute_bucket.get_wait_time(1)
            return False, wait_time

        # Check hour bucket
        if not self.hour_bucket.consume(1):
            wait_time = self.hour_bucket.get_wait_time(1)
            # Return token to minute bucket since hour bucket failed
            self.minute_bucket.tokens = min(
                self.minute_bucket.capacity,
                self.minute_bucket.tokens + 1
            )
            return False, wait_time

        self._request_count += 1
        return True, None

    def record_limit(self):
        """Record a rate limit event."""
        self._limited_count += 1

    def get_stats(self) -> Dict[str, Any]:
        """Get rate limiter statistics."""
        return {
            "requests_made": self._request_count,
            "requests_limited": self._limited_count,
            "minute_tokens_remaining": self.minute_bucket.tokens,
            "hour_tokens_remaining": self.hour_bucket.tokens,
            "rate_limiting_enabled": self.config.enable_rate_limiting
        }

    def reset_stats(self):
        """Reset statistics."""
        self._request_count = 0
        self._limited_count = 0


class APIRateLimiter:
    """
    High-level API rate limiter with retry logic.
    """

    # OpenAI rate limits (as of 2024)
    OPENAI_RATE_LIMITS = {
        "gpt-4o-mini": RateLimitConfig(
            requests_per_minute=80,
            requests_per_hour=3000,
            burst_size=20
        ),
        "gpt-4o": RateLimitConfig(
            requests_per_minute=40,
            requests_per_hour=1500,
            burst_size=10
        ),
        "gpt-4-turbo": RateLimitConfig(
            requests_per_minute=40,
            requests_per_hour=1500,
            burst_size=10
        ),
        "text-embedding-3-small": RateLimitConfig(
            requests_per_minute=200,
            requests_per_hour=3000,
            burst_size=50
        ),
    }

    def __init__(self, model: str = None):
        """
        Initialize API rate limiter.

        Args:
            model: Model name for rate limit configuration
        """
        config = self.OPENAI_RATE_LIMITS.get(model, RateLimitConfig())
        self.rate_limiter = RateLimiter(config)
        self.model = model or "default"

    def wait_if_needed(self) -> float:
        """
        Wait if rate limit is reached.

        Returns:
            Wait time in seconds (0 if no wait needed)
        """
        can_proceed, wait_time = self.rate_limiter.can_make_request()

        if not can_proceed:
            self.rate_limiter.record_limit()
            logger.warning(
                f"Rate limit reached for {self.model}. Waiting {wait_time:.2f} seconds..."
            )
            time.sleep(wait_time)
            return wait_time

        return 0.0

    def get_stats(self) -> Dict[str, Any]:
        """Get rate limiter statistics."""
        return {
            "model": self.model,
            **self.rate_limiter.get_stats()
        }


def with_rate_limit(model: str = None):
    """
    Decorator to add rate limiting to a function.

    Args:
        model: Model name for rate limit configuration

    Example:
        @with_rate_limit("gpt-4o-mini")
        def make_api_call():
            return client.chat.completions.create(...)
    """
    limiter = APIRateLimiter(model)

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Wait if rate limited
            limiter.wait_if_needed()

            # Try the function call
            try:
                return func(*args, **kwargs)
            except Exception as e:
                # Check if it's a rate limit error
                error_str = str(e).lower()
                if "rate_limit" in error_str or "429" in error_str:
                    logger.warning(f"API rate limit error: {e}")
                    # Exponential backoff is handled by tenacity if used
                raise

        return wrapper
    return decorator


# Global rate limiter instances
_rate_limiters: Dict[str, APIRateLimiter] = {}
_rate_limiter_lock = threading.Lock()


def get_rate_limiter(model: str = None) -> APIRateLimiter:
    """
    Get or create a rate limiter for the specified model.

    Args:
        model: Model name

    Returns:
        APIRateLimiter instance
    """
    model = model or Config.OPENAI_LLM_MODEL

    with _rate_limiter_lock:
        if model not in _rate_limiters:
            _rate_limiters[model] = APIRateLimiter(model)
        return _rate_limiters[model]


def get_all_rate_limiter_stats() -> Dict[str, Dict[str, Any]]:
    """Get statistics for all rate limiters."""
    with _rate_limiter_lock:
        return {
            model: limiter.get_stats()
            for model, limiter in _rate_limiters.items()
        }
