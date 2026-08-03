"""Monitors Claude Code session data written by the statusLine bridge script."""

import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

STATUS_FILE = Path.home() / ".clawdmeter" / "session_status.json"


@dataclass
class SessionData:
    model: str = ""
    cost_usd: float = 0.0
    context_pct: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    valid: bool = False
    updated_at: float = 0.0

    def elapsed_seconds(self) -> float:
        if not self.valid or self.updated_at == 0.0:
            return -1.0
        return time.time() - self.updated_at


class SessionMonitor:
    def __init__(self) -> None:
        self._last_mtime: float = 0.0
        self._data = SessionData()

    def poll(self) -> SessionData:
        """Check if the status file changed and re-parse if so. Cheap (stat only)."""
        if not STATUS_FILE.exists():
            return self._data
        try:
            mtime = STATUS_FILE.stat().st_mtime
        except OSError:
            return self._data

        if mtime == self._last_mtime:
            return self._data
        self._last_mtime = mtime

        try:
            raw = STATUS_FILE.read_text(encoding="utf-8")
            data = json.loads(raw)
            usage = data.get("usage", {})
            self._data = SessionData(
                model=data.get("model", {}).get("display_name", ""),
                cost_usd=data.get("cost", {}).get("total_cost_usd", 0.0),
                context_pct=data.get("context_window", {}).get("used_percentage", 0.0),
                tokens_in=usage.get("input_tokens", 0),
                tokens_out=usage.get("output_tokens", 0),
                valid=True,
                updated_at=time.time(),
            )
        except (json.JSONDecodeError, OSError, KeyError) as e:
            log.warning("Failed to parse session status: %s", e)

        return self._data
