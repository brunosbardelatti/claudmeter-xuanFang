#!/usr/bin/env python3
"""StatusLine bridge: reads Claude Code JSON from stdin, saves for Clawdmeter,
and outputs a formatted status line back to Claude Code."""

import json
import sys
from pathlib import Path

STATUS_FILE = Path.home() / ".clawdmeter" / "session_status.json"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raw = sys.stdin.buffer.read().decode("utf-8-sig").strip()

    STATUS_FILE.parent.mkdir(exist_ok=True)
    STATUS_FILE.write_text(raw, encoding="utf-8")

    try:
        data = json.loads(raw)
        model = data.get("model", {}).get("display_name", "?")
        cost = data.get("cost", {}).get("total_cost_usd", 0)
        ctx = data.get("context_window", {}).get("used_percentage", 0)
        tokens_in = data.get("context_window", {}).get("input_tokens", 0)
        tokens_out = data.get("context_window", {}).get("output_tokens", 0)

        # Inject token counts so session_monitor can read them
        if "usage" not in data:
            data["usage"] = {}
        data["usage"].setdefault("input_tokens", tokens_in)
        data["usage"].setdefault("output_tokens", tokens_out)
        STATUS_FILE.write_text(json.dumps(data), encoding="utf-8")

        bar_len = 10
        filled = int(ctx / 100 * bar_len)
        bar = "█" * filled + "░" * (bar_len - filled)
        print(f"{model} | ${cost:.2f} | [{bar}] {ctx:.0f}%")
    except Exception:
        print(raw.strip())


if __name__ == "__main__":
    main()
