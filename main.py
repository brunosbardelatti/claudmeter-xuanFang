"""Clawdmeter for Turing Smart Screen 3.5" — main entry point.

Polls Anthropic API for Claude usage data and renders it on a XuanFang/Turing
Smart Screen 3.5" USB LCD display via serial.

Usage:
    python screen/main.py [--port COM3] [--brightness 80] [--poll-interval 60]
"""

import argparse
import logging
import sys
import threading
import time

import theme
from version import VERSION
from animations import AnimationEngine
from api_poller import UsageData, poll_usage, read_token
from display import TuringDisplay, auto_detect_display, list_serial_ports
from renderer import Renderer
from session_monitor import SessionMonitor
from usage_rate import UsageRateTracker

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("clawdmeter")

SCREEN_SPLASH  = 0
SCREEN_USAGE   = 1
SCREEN_STATUS  = 2
SCREEN_SESSION = 3
SCREEN_COUNT   = 4


class AppState:
    def __init__(self):
        self.running = True
        self.screen = SCREEN_USAGE
        self._last_non_splash = SCREEN_USAGE
        self.usage_data = UsageData()
        self.error: str | None = None
        self.last_poll_time: float | None = None
        self.force_full_redraw = True
        self.rotation = 0  # 0, 90, 180, 270
        self.rotation_changed = False
        self._lock = threading.Lock()

    def set_usage(self, data: UsageData) -> None:
        with self._lock:
            self.usage_data = data
            self.last_poll_time = data.polled_at
            self.error = None
            self.force_full_redraw = True

    def set_error(self, msg: str) -> None:
        with self._lock:
            self.error = msg

    def get_usage(self) -> UsageData:
        with self._lock:
            return self.usage_data

    def toggle_splash(self) -> None:
        if self.screen == SCREEN_SPLASH:
            self.screen = self._last_non_splash
        else:
            self._last_non_splash = self.screen
            self.screen = SCREEN_SPLASH
        self.force_full_redraw = True

    def cycle_screen(self) -> None:
        non_splash = [SCREEN_USAGE, SCREEN_STATUS, SCREEN_SESSION]
        if self.screen == SCREEN_SPLASH:
            self.screen = self._last_non_splash
        else:
            idx = non_splash.index(self.screen) if self.screen in non_splash else 0
            self.screen = non_splash[(idx + 1) % len(non_splash)]
        self._last_non_splash = self.screen
        self.force_full_redraw = True

    def rotate(self) -> None:
        self.rotation = (self.rotation + 90) % 360
        self.rotation_changed = True
        self.force_full_redraw = True


def poller_thread(state: AppState, interval: int) -> None:
    """Background thread that polls the Anthropic API periodically."""
    log.info("Poller started (interval=%ds)", interval)
    while state.running:
        token = read_token()
        if not token:
            state.set_error("No Claude Code token found")
            log.warning("No token in credentials file")
        else:
            result = poll_usage(token)
            if result:
                state.set_usage(result)
                log.info(
                    "Poll OK: session=%.1f%% weekly=%.1f%%",
                    result.session_pct, result.weekly_pct,
                )
            else:
                state.set_error("API poll failed")

        for _ in range(interval * 10):
            if not state.running:
                return
            time.sleep(0.1)


def keyboard_thread(state: AppState, anim_engine: AnimationEngine, rate_tracker: UsageRateTracker) -> None:
    """Background thread for non-blocking keyboard input (Windows: msvcrt)."""
    try:
        import msvcrt
    except ImportError:
        log.info("msvcrt not available (non-Windows), keyboard disabled")
        return

    _SCREEN_NAMES = ["SPLASH", "USAGE", "STATUS", "SESSION"]
    log.info("Keyboard: Space=toggle, Tab=cycle, R=rotate, N=next anim, Q=quit")
    while state.running:
        if msvcrt.kbhit():
            key = msvcrt.getch()
            if key in (b"\xe0", b"\x00"):
                msvcrt.getch()
                continue
            if key in (b" ", b"\r"):
                state.toggle_splash()
                log.info("Screen: %s", _SCREEN_NAMES[state.screen])
            elif key == b"\t":
                state.cycle_screen()
                log.info("Screen: %s", _SCREEN_NAMES[state.screen])
            elif key in (b"r", b"R"):
                state.rotate()
                log.info("Rotation: %d°", state.rotation)
            elif key in (b"n", b"N"):
                if state.screen == SCREEN_SPLASH and anim_engine.has_animations:
                    anim_engine.pick_for_group(rate_tracker.group())
                    state.force_full_redraw = True
                    log.info("Next animation: %s", anim_engine.current_name)
            elif key in (b"q", b"Q", b"\x03"):
                state.running = False
        time.sleep(0.05)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Clawdmeter — Claude usage monitor for Turing Smart Screen 3.5\""
    )
    parser.add_argument("--port", default="auto", help="Serial port or 'auto' to detect (default: auto)")
    parser.add_argument("--brightness", type=int, default=80, help="Display brightness 0-100")
    parser.add_argument("--poll-interval", type=int, default=60, help="API poll interval in seconds")
    parser.add_argument("--gui", action="store_true", help="Launch GUI with system tray (auto-enabled in .exe)")
    args = parser.parse_args()

    if getattr(sys, "frozen", False):
        args.gui = True

    if args.gui:
        from gui import ClawdmeterApp

        app = ClawdmeterApp(
            port=args.port,
            brightness=args.brightness,
            poll_interval=args.poll_interval,
        )
        app.run()
        return

    if args.port.lower() == "auto":
        log.info("Auto-detecting display...")
        display = auto_detect_display(brightness=args.brightness)
        if not display:
            log.error("No display found. Available ports: %s", ", ".join(list_serial_ports()) or "none")
            display = TuringDisplay(port="COM3", brightness=args.brightness, auto_connect=False)
        else:
            args.port = display.port
    else:
        display = TuringDisplay(port=args.port, brightness=args.brightness)

    log.info("Clawdmeter v%s starting on %s (brightness=%d%%)", VERSION, args.port, args.brightness)
    if display.connected:
        display.clear()

    renderer = Renderer()
    anim_engine = AnimationEngine(data_dir=theme.ANIM_DATA_DIR)
    rate_tracker = UsageRateTracker()
    session_monitor = SessionMonitor()
    state = AppState()

    poll_t = threading.Thread(
        target=poller_thread,
        args=(state, args.poll_interval),
        daemon=True,
    )
    poll_t.start()

    kb_t = threading.Thread(
        target=keyboard_thread,
        args=(state, anim_engine, rate_tracker),
        daemon=True,
    )
    kb_t.start()

    log.info("Main loop started")
    last_screen = -1
    reconnect_at = 0.0

    try:
        while state.running:
            now = time.monotonic()

            if not display.connected and now >= reconnect_at:
                log.info("Attempting display reconnect...")
                display.reconnect()
                if display.connected:
                    state.force_full_redraw = True
                else:
                    reconnect_at = now + 5.0

            if state.rotation_changed:
                display.set_rotation(state.rotation)
                state.rotation_changed = False

            screen_changed = state.screen != last_screen
            if screen_changed:
                state.force_full_redraw = True
                last_screen = state.screen

            scr_w, scr_h = display.logical_size
            data = state.get_usage()
            session = session_monitor.poll()

            if data.valid:
                rate_tracker.sample(data.session_pct)
                if state.screen == SCREEN_SPLASH and anim_engine.should_auto_rotate():
                    anim_engine.pick_for_group(rate_tracker.group())
                    state.force_full_redraw = True

            sparkline = rate_tracker.sparkline()

            if state.screen == SCREEN_SPLASH:
                frame_changed = anim_engine.tick()
                if state.force_full_redraw or frame_changed:
                    frame = anim_engine.render(scr_w, scr_h)
                    img = renderer.render_splash(frame)
                    if display.connected:
                        if state.force_full_redraw:
                            display.send_image(img, 0, 0)
                        else:
                            for rect in anim_engine.changed_cells(scr_w, scr_h):
                                x0, y0, x1, y1 = rect
                                region = img.crop((x0, y0, x1, y1))
                                display.send_image(region, x0, y0)
                    state.force_full_redraw = False

            elif state.screen == SCREEN_USAGE:
                img = renderer.render_usage(
                    data, scr_w, scr_h, session=session,
                    sparkline_session=sparkline,
                )
                if display.connected:
                    display.send_image(img, 0, 0)

            elif state.screen == SCREEN_STATUS:
                img = renderer.render_status(
                    display_connected=display.connected,
                    port=args.port,
                    last_poll_time=state.last_poll_time,
                    data=data if data.valid else None,
                    error=state.error,
                    width=scr_w, height=scr_h,
                )
                if display.connected:
                    display.send_image(img, 0, 0)

            elif state.screen == SCREEN_SESSION:
                img = renderer.render_session(
                    session=session,
                    data=data if data.valid else None,
                    width=scr_w, height=scr_h,
                )
                if display.connected:
                    display.send_image(img, 0, 0)

            time.sleep(0.1)

    except KeyboardInterrupt:
        log.info("Interrupted")
    finally:
        state.running = False
        display.close()
        log.info("Clawdmeter stopped")


if __name__ == "__main__":
    main()
