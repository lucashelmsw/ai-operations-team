"""Retry with exponential backoff; give up after N rate limits."""

import logging
import time
from dataclasses import dataclass
from typing import Callable, Dict, Optional

from .log import log_event


class RateLimitError(Exception):
    """HTTP 429 or equivalent."""


class TransientError(Exception):
    """Connection errors, timeouts, 5xx."""


class GaveUp(Exception):
    def __init__(self, reason: str, last: Optional[BaseException] = None):
        super().__init__(reason)
        self.reason = reason
        self.last = last


@dataclass
class RetryConfig:
    max_attempts: int = 4  # total tries for transient errors
    max_rate_limits: int = 3  # give up on the job after this many rate limits
    base_delay_seconds: float = 2.0
    max_delay_seconds: float = 60.0
    factor: float = 2.0

    @classmethod
    def from_dict(cls, data: Optional[Dict]):
        data = data or {}
        unknown = set(data) - set(cls.__dataclass_fields__)
        if unknown:
            raise ValueError(f"unknown retry settings: {sorted(unknown)}")
        return cls(**data)

    def delay(self, n: int) -> float:
        return min(self.max_delay_seconds, self.base_delay_seconds * (self.factor ** n))


def call_with_retry(fn: Callable[[], object], cfg: RetryConfig,
                    sleep: Callable[[float], None] = time.sleep, label: str = "call"):
    attempts = 0
    rate_limits = 0
    while True:
        try:
            return fn()
        except RateLimitError as exc:
            rate_limits += 1
            if rate_limits >= cfg.max_rate_limits:
                raise GaveUp(f"{rate_limits} rate limits", exc) from exc
            wait = cfg.delay(rate_limits - 1)
            log_event(logging.WARNING, "rate_limited", label=label, count=rate_limits, wait_s=wait)
            sleep(wait)
        except TransientError as exc:
            attempts += 1
            if attempts >= cfg.max_attempts:
                raise GaveUp(f"{attempts} transient failures: {exc}", exc) from exc
            wait = cfg.delay(attempts - 1)
            log_event(logging.WARNING, "transient_error", label=label, attempt=attempts,
                      error=str(exc), wait_s=wait)
            sleep(wait)
