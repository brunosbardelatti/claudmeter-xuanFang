"""Rate-of-change tracker — port of firmware/src/usage_rate.cpp."""

import time

RING_SIZE = 6
MIN_WINDOW_S = 240
RATE_THRESH_NORMAL = 0.10
RATE_THRESH_ACTIVE = 0.20
RATE_THRESH_HEAVY = 0.33


class UsageRateTracker:
    def __init__(self):
        self._ring: list[tuple[float, float]] = []
        self._head = 0

    def sample(self, session_pct: float) -> None:
        now = time.monotonic()

        if self._ring:
            _, latest_pct = self._ring[(self._head - 1) % len(self._ring)]
            if session_pct + 5.0 < latest_pct:
                self._ring.clear()
                self._head = 0

        if len(self._ring) < RING_SIZE:
            self._ring.append((now, session_pct))
            self._head = len(self._ring) % RING_SIZE
        else:
            self._ring[self._head] = (now, session_pct)
            self._head = (self._head + 1) % RING_SIZE

    def sparkline(self) -> list[float]:
        """Return up to RING_SIZE pct values in chronological order for sparkline rendering."""
        if len(self._ring) < 2:
            return []
        ordered = []
        n = len(self._ring)
        start = (self._head + RING_SIZE - n) % max(n, 1)
        for i in range(n):
            _, pct = self._ring[(start + i) % n]
            ordered.append(pct)
        return ordered

    def group(self) -> int:
        if len(self._ring) < 2:
            return 0

        oldest_idx = (self._head + RING_SIZE - len(self._ring)) % max(len(self._ring), 1)
        latest_idx = (self._head - 1) % len(self._ring)

        t_old, p_old = self._ring[oldest_idx]
        t_new, p_new = self._ring[latest_idx]
        dt = t_new - t_old
        if dt < MIN_WINDOW_S:
            return 0

        dp = max(0.0, p_new - p_old)
        rate = dp * 60.0 / dt  # %/min

        if rate < RATE_THRESH_NORMAL:
            return 0
        if rate < RATE_THRESH_ACTIVE:
            return 1
        if rate < RATE_THRESH_HEAVY:
            return 2
        return 3
