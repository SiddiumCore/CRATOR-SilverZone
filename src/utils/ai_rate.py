"""How many AI (Gemini) requests CRATOR sends: the "AI requests at once" limit and a per-minute cap.

"At once" is how many sheets wait for an AI answer at the same time; with an
answer taking about AI_SECONDS_PER_REQUEST seconds, N at once is about
N * 60 / AI_SECONDS_PER_REQUEST requests per minute. The owner's limit is
AI_MAX_PER_MINUTE requests per minute: the setting goes up to the number of
requests at once that sends about that many, and :func:`wait_for_slot` keeps
every process at or under it however fast the answers come (each attempt,
retries included, counts as a request).
"""

from __future__ import annotations

import threading
import time
from collections import deque

AI_MAX_PER_MINUTE = 7000
# Median time of one request with three handwriting boxes (owner-approved test of
# 50 sheets, gemini-3.1-flash-lite, 6 October 2026: 2.30 s).
AI_SECONDS_PER_REQUEST = 2.3
AI_MAX_AT_ONCE = int(AI_MAX_PER_MINUTE * AI_SECONDS_PER_REQUEST / 60)  # 268
AI_DEFAULT_AT_ONCE = 8
# Sheets aligned at the same time while the others wait for an AI answer: each
# holds a whole page and a template copy, so the readers align on a pool of
# this size and only the small crops wait on the network.
ALIGN_THREADS = 24

_lock = threading.Lock()
_started: deque = deque()


def clamp_at_once(value, default: int = AI_DEFAULT_AT_ONCE) -> int:
    """A valid "AI requests at once" value (1 to AI_MAX_AT_ONCE); missing, 0 or not a number: ``default``."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    return max(1, min(AI_MAX_AT_ONCE, number or default))


def per_minute(at_once: int) -> int:
    """About how many requests per minute ``at_once`` requests at the same time send."""
    return min(AI_MAX_PER_MINUTE, int(round(clamp_at_once(at_once) * 60 / AI_SECONDS_PER_REQUEST)))


def wait_for_slot(limit: int = AI_MAX_PER_MINUTE, window: float = 60.0) -> None:
    """Block until one more request keeps this process within ``limit`` per ``window`` seconds."""
    while True:
        with _lock:
            now = time.monotonic()
            while _started and now - _started[0] >= window:
                _started.popleft()
            if len(_started) < limit:
                _started.append(now)
                return
            wait = window - (now - _started[0])
        time.sleep(max(0.01, min(wait, 1.0)))
