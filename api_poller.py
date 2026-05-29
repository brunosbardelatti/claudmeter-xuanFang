"""Anthropic API poller — reads Claude Code OAuth token and extracts usage
from rate-limit response headers.

Ported from daemon/claude_usage_daemon.py (sync, no BLE).
"""

import json
import logging
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx

log = logging.getLogger(__name__)

CREDENTIALS_PATH = Path.home() / ".claude" / ".credentials.json"

API_URL = "https://api.anthropic.com/v1/messages"
API_HEADERS_BASE = {
    "anthropic-version": "2023-06-01",
    "anthropic-beta": "oauth-2025-04-20",
    "Content-Type": "application/json",
    "User-Agent": "clawdmeter-screen/1.0",
}
API_BODY = {
    "model": "claude-haiku-4-5-20251001",
    "max_tokens": 1,
    "messages": [{"role": "user", "content": "hi"}],
}


@dataclass
class UsageData:
    session_pct: float = 0.0
    session_reset_mins: int = -1
    weekly_pct: float = 0.0
    weekly_reset_mins: int = -1
    status: str = "unknown"
    ok: bool = False
    valid: bool = False
    polled_at: float = field(default_factory=time.time)


def _extract_access_token(blob: str) -> str | None:
    """Pull accessToken from a credentials blob.

    Handles direct {"accessToken": "..."}, nested
    {"claudeAiOauth": {"accessToken": "..."}}, regex fallback,
    and raw token strings.
    """
    blob = blob.strip()
    if not blob:
        return None
    try:
        data = json.loads(blob)
    except json.JSONDecodeError:
        data = None
    if isinstance(data, dict):
        if isinstance(data.get("accessToken"), str):
            return data["accessToken"]
        for v in data.values():
            if isinstance(v, dict) and isinstance(v.get("accessToken"), str):
                return v["accessToken"]
    m = re.search(r'"accessToken"\s*:\s*"([^"]+)"', blob)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_\-.~+/=]{20,}", blob):
        return blob
    return None


def read_token() -> str | None:
    """Read the Claude Code OAuth token from the local credentials file."""
    if sys.platform == "darwin":
        return _read_token_keychain()
    return _read_token_file()


def _read_token_file() -> str | None:
    try:
        raw = CREDENTIALS_PATH.read_text(encoding="utf-8")
    except OSError as e:
        log.warning("Cannot read credentials: %s", e)
        return None
    return _extract_access_token(raw)


def _read_token_keychain() -> str | None:
    import getpass
    import subprocess
    try:
        out = subprocess.run(
            [
                "security", "find-generic-password",
                "-s", "Claude Code-credentials",
                "-a", getpass.getuser(),
                "-w",
            ],
            check=True, capture_output=True, text=True, timeout=10,
        )
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as e:
        log.warning("Keychain read failed: %s", e)
        return None
    return _extract_access_token(out.stdout)


def poll_usage(token: str) -> UsageData | None:
    """Make a minimal API call and extract rate-limit headers.

    Supports both consumer (5h/7d) and enterprise (overage) header schemes.
    """
    headers = dict(API_HEADERS_BASE)
    headers["Authorization"] = f"Bearer {token}"
    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(API_URL, headers=headers, json=API_BODY)
    except httpx.HTTPError as e:
        log.warning("API call failed: %s", e)
        return None

    if resp.status_code >= 400:
        log.warning("API HTTP %d: %s", resp.status_code, resp.text[:200])
        return None

    def hdr(name: str, default: str = "0") -> str:
        return resp.headers.get(name, default)

    now = time.time()

    def reset_minutes(reset_ts: str) -> int:
        try:
            r = float(reset_ts)
        except ValueError:
            return -1
        mins = (r - now) / 60.0
        return max(0, int(round(mins)))

    def pct(util: str) -> float:
        try:
            return round(float(util) * 100, 1)
        except ValueError:
            return 0.0

    claim = hdr("anthropic-ratelimit-unified-representative-claim", "")

    if claim == "overage":
        session = pct(hdr("anthropic-ratelimit-unified-overage-utilization"))
        session_reset = reset_minutes(hdr("anthropic-ratelimit-unified-overage-reset"))
        status = hdr("anthropic-ratelimit-unified-overage-status", "unknown")
        weekly = pct(hdr("anthropic-ratelimit-unified-7d-utilization"))
        weekly_reset = reset_minutes(hdr("anthropic-ratelimit-unified-7d-reset"))
        if weekly == 0.0 and hdr("anthropic-ratelimit-unified-7d-utilization") == "0":
            weekly = session
            weekly_reset = session_reset
    else:
        session = pct(hdr("anthropic-ratelimit-unified-5h-utilization"))
        session_reset = reset_minutes(hdr("anthropic-ratelimit-unified-5h-reset"))
        status = hdr("anthropic-ratelimit-unified-5h-status", "unknown")
        weekly = pct(hdr("anthropic-ratelimit-unified-7d-utilization"))
        weekly_reset = reset_minutes(hdr("anthropic-ratelimit-unified-7d-reset"))

    if session == 0.0 and weekly == 0.0:
        gen_util = hdr("anthropic-ratelimit-unified-utilization")
        gen_reset = hdr("anthropic-ratelimit-unified-reset")
        if gen_util != "0":
            session = pct(gen_util)
            session_reset = reset_minutes(gen_reset)
            status = hdr("anthropic-ratelimit-unified-status", status)

    return UsageData(
        session_pct=session,
        session_reset_mins=session_reset,
        weekly_pct=weekly,
        weekly_reset_mins=weekly_reset,
        status=status,
        ok=True,
        valid=True,
        polled_at=now,
    )
