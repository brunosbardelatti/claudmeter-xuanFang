"""Clawdmeter GUI — tkinter window + system tray for Windows.

Provides the same functionality as the console main.py but with:
- A tkinter window showing current state and accepting keyboard shortcuts
- A system tray icon that keeps the app running when the window is closed
- No console window when built with PyInstaller --noconsole
"""

import logging
import sys
import threading
import time
import tkinter as tk
from pathlib import Path

# PyInstaller asset path fixup — MUST run before other screen module imports
if getattr(sys, "_MEIPASS", None):
    _bundle = Path(sys._MEIPASS)
    import theme

    theme.PROJECT_ROOT = _bundle
    theme.FONT_STYRENE = str(_bundle / "assets" / "StyreneB-Regular.otf")
    theme.FONT_TIEMPOS = str(_bundle / "assets" / "TiemposText-400-Regular.otf")
    theme.FONT_MONO = str(_bundle / "assets" / "DejaVuSansMono.ttf")
    theme.ANIM_DATA_DIR = _bundle / "tools" / "claudepix_data"

import pystray
from PIL import Image as PILImage
from PIL import ImageTk

import theme
from version import VERSION
from animations import AnimationEngine
from api_poller import UsageData
from display import TuringDisplay
from main import (
    SCREEN_SPLASH,
    SCREEN_STATUS,
    SCREEN_SESSION,
    SCREEN_USAGE,
    AppState,
    poller_thread,
)
from display import auto_detect_display, list_serial_ports
from renderer import Renderer
from session_monitor import SessionMonitor
from usage_rate import UsageRateTracker

log = logging.getLogger("clawdmeter.gui")

SCREEN_NAMES = {SCREEN_SPLASH: "Splash", SCREEN_USAGE: "Usage", SCREEN_STATUS: "Status", SCREEN_SESSION: "Session"}

_DARK_BG = "#1a1a1a"
_LABEL_FG = "#B0AEA5"
_TITLE_FG = "#FAF9F5"
_SEP_COLOR = "#333333"


class ClawdmeterApp:
    def __init__(self, port: str, brightness: int, poll_interval: int):
        self.brightness = brightness
        self.poll_interval = poll_interval

        self._setup_logging()

        if port.lower() == "auto":
            log.info("Auto-detecting display...")
            self.display = auto_detect_display(brightness=brightness)
            if self.display:
                self.port = self.display.port
            else:
                self.port = ""
                self.display = TuringDisplay(port="COM3", brightness=brightness, auto_connect=False)
        else:
            self.port = port
            self.display = TuringDisplay(port=port, brightness=brightness)

        if self.display.connected:
            self.display.clear()

        self.renderer = Renderer()
        self.anim_engine = AnimationEngine(data_dir=theme.ANIM_DATA_DIR)
        self.rate_tracker = UsageRateTracker()
        self.session_monitor = SessionMonitor()
        self.state = AppState()

        self._last_screen = -1
        self._reconnect_at = 0.0

        self._build_window()
        self._setup_keybindings()
        self._setup_tray()
        self._start_poller()

        self.root.after(100, self._render_tick)

    def _setup_logging(self) -> None:
        log_dir = Path.home() / ".clawdmeter"
        log_dir.mkdir(exist_ok=True)
        handler = logging.FileHandler(log_dir / "clawdmeter.log", encoding="utf-8")
        handler.setFormatter(
            logging.Formatter("[%(asctime)s] %(levelname)s %(name)s: %(message)s", datefmt="%H:%M:%S")
        )
        logging.getLogger().addHandler(handler)
        logging.getLogger().setLevel(logging.INFO)

    def _build_window(self) -> None:
        self.root = tk.Tk()
        self.root.title(f"Clawdmeter v{VERSION}")
        self.root.configure(bg=_DARK_BG)
        self.root.geometry("280x660")
        self.root.resizable(False, False)

        try:
            logo_path = theme.PROJECT_ROOT / "assets" / "logo_80.png"
            logo_img = PILImage.open(logo_path)
            self._icon_photo = ImageTk.PhotoImage(logo_img)
            self.root.iconphoto(True, self._icon_photo)
        except Exception:
            pass

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        tk.Label(
            self.root, text="Clawdmeter", font=("Segoe UI", 18, "bold"), fg=_TITLE_FG, bg=_DARK_BG
        ).pack(pady=(12, 2))
        tk.Label(
            self.root, text="Claude Usage Monitor", font=("Segoe UI", 10), fg=_LABEL_FG, bg=_DARK_BG
        ).pack()

        port_frame = tk.Frame(self.root, bg=_DARK_BG)
        port_frame.pack(fill="x", padx=20, pady=(8, 0))

        tk.Label(port_frame, text="Port:", font=("Consolas", 10), fg=_LABEL_FG, bg=_DARK_BG).pack(side="left")

        self._sv_port = tk.StringVar(value=self.port or "auto")
        self._port_combo = tk.OptionMenu(port_frame, self._sv_port, "auto")
        self._port_combo.config(
            font=("Consolas", 10), bg="#2a2a2a", fg=_TITLE_FG,
            activebackground="#333", activeforeground=_TITLE_FG,
            highlightthickness=0, bd=0, width=8,
        )
        self._port_combo["menu"].config(bg="#2a2a2a", fg=_TITLE_FG, font=("Consolas", 10))
        self._port_combo.pack(side="left", padx=(4, 4))

        self._refresh_port_list()

        connect_btn = tk.Button(
            port_frame, text="Connect", font=("Consolas", 9),
            bg="#333", fg=_TITLE_FG, activebackground="#444", activeforeground=_TITLE_FG,
            bd=0, padx=8, pady=2, command=self._on_connect_click,
        )
        connect_btn.pack(side="left", padx=4)

        refresh_btn = tk.Button(
            port_frame, text="↻", font=("Segoe UI", 11),
            bg="#333", fg=_LABEL_FG, activebackground="#444", activeforeground=_TITLE_FG,
            bd=0, padx=4, pady=0, command=self._refresh_port_list,
        )
        refresh_btn.pack(side="left")

        tk.Frame(self.root, height=1, bg=_SEP_COLOR).pack(fill="x", padx=16, pady=8)

        # Live preview canvas — 240×160 (50% of 480×320)
        preview_frame = tk.Frame(self.root, bg="#000", bd=1, relief="flat")
        preview_frame.pack(padx=20, pady=(0, 6))
        self._preview_canvas = tk.Canvas(
            preview_frame, width=240, height=160,
            bg="#000", highlightthickness=0,
        )
        self._preview_canvas.pack()
        self._preview_img_ref = None  # hold reference to avoid GC

        # Status chips row (replaces plain display StringVar)
        chips_frame = tk.Frame(self.root, bg=_DARK_BG)
        chips_frame.pack(fill="x", padx=20, pady=(0, 4))
        self._chip_display = tk.Label(
            chips_frame, text="● ---", font=("Consolas", 10),
            fg="#666", bg="#1e1e1e", padx=8, pady=2,
        )
        self._chip_display.pack(side="left", padx=(0, 4))
        self._chip_screen = tk.Label(
            chips_frame, text="Usage", font=("Consolas", 10),
            fg="#D97757", bg="#2a1f18", padx=8, pady=2,
        )
        self._chip_screen.pack(side="left", padx=(0, 4))
        self._chip_poll = tk.Label(
            chips_frame, text="---", font=("Consolas", 10),
            fg="#666", bg="#1a1a1a", padx=8, pady=2,
        )
        self._chip_poll.pack(side="left")

        tk.Frame(self.root, height=1, bg=_SEP_COLOR).pack(fill="x", padx=16, pady=6)

        info = tk.Frame(self.root, bg=_DARK_BG)
        info.pack(fill="x", padx=20, pady=2)

        self._sv_display = tk.StringVar(value="Display: Connecting...")
        self._sv_screen = tk.StringVar(value="Screen:  Usage")
        self._sv_rotation = tk.StringVar(value="Rotation: 0°")
        self._sv_poll = tk.StringVar(value="Last poll: ---")
        self._sv_session = tk.StringVar(value="Session: ---%")
        self._sv_weekly = tk.StringVar(value="Weekly:  ---%")
        self._sv_model = tk.StringVar(value="Model:   ---")
        self._sv_cost = tk.StringVar(value="Cost:    ---")
        self._sv_context = tk.StringVar(value="Context: ---")
        self._sv_anim = tk.StringVar(value="")

        for sv in [
            self._sv_display,
            self._sv_screen,
            self._sv_rotation,
            self._sv_poll,
            self._sv_session,
            self._sv_weekly,
            self._sv_model,
            self._sv_cost,
            self._sv_context,
            self._sv_anim,
        ]:
            tk.Label(info, textvariable=sv, font=("Consolas", 11), fg=_LABEL_FG, bg=_DARK_BG, anchor="w").pack(
                fill="x", pady=1
            )

        tk.Frame(self.root, height=1, bg=_SEP_COLOR).pack(fill="x", padx=16, pady=8)

        btn_style = dict(
            font=("Consolas", 9), bg="#2a2a2a", fg=_LABEL_FG,
            activebackground="#444", activeforeground=_TITLE_FG,
            bd=0, pady=4, padx=6, cursor="hand2",
        )

        row1 = tk.Frame(self.root, bg=_DARK_BG)
        row1.pack(fill="x", padx=16, pady=(0, 2))
        tk.Button(row1, text="Splash", command=self._action_toggle, **btn_style).pack(side="left", expand=True, fill="x", padx=2)
        tk.Button(row1, text="Cycle Screen", command=lambda: self.state.cycle_screen(), **btn_style).pack(side="left", expand=True, fill="x", padx=2)
        tk.Button(row1, text="Rotate", command=self._action_rotate, **btn_style).pack(side="left", expand=True, fill="x", padx=2)

        row2 = tk.Frame(self.root, bg=_DARK_BG)
        row2.pack(fill="x", padx=16, pady=(0, 4))
        tk.Button(row2, text="Next Anim", command=self._action_next_anim, **btn_style).pack(side="left", expand=True, fill="x", padx=2)
        tk.Button(row2, text="Minimize", command=self._on_close, **btn_style).pack(side="left", expand=True, fill="x", padx=2)
        tk.Button(row2, text="Quit", command=self._on_quit, bg="#3a2020", fg="#c0392b", activebackground="#4a2020", activeforeground="#e74c3c", font=("Consolas", 9), bd=0, pady=4, padx=6, cursor="hand2").pack(side="left", expand=True, fill="x", padx=2)

    def _refresh_port_list(self) -> None:
        """Refresh the COM port dropdown with currently available ports."""
        menu = self._port_combo["menu"]
        menu.delete(0, "end")
        menu.add_command(label="auto", command=lambda: self._sv_port.set("auto"))
        for port in list_serial_ports():
            menu.add_command(label=port, command=lambda p=port: self._sv_port.set(p))

    def _on_connect_click(self) -> None:
        """Connect to the selected port or auto-detect."""
        selection = self._sv_port.get()
        self.display.close()

        if selection == "auto":
            log.info("Auto-detecting display...")
            new_disp = auto_detect_display(brightness=self.brightness)
            if new_disp:
                self.display = new_disp
                self.port = new_disp.port
                self._sv_port.set(new_disp.port)
                self.display.clear()
                self.state.force_full_redraw = True
                log.info("Connected to %s", self.port)
            else:
                self.display = TuringDisplay(port="COM3", brightness=self.brightness, auto_connect=False)
                self.port = ""
                log.warning("No display found")
        else:
            self.port = selection
            self.display = TuringDisplay(port=selection, brightness=self.brightness)
            if self.display.connected:
                self.display.clear()
                self.state.force_full_redraw = True
                log.info("Connected to %s", self.port)

    def _setup_keybindings(self) -> None:
        self.root.bind("<space>", lambda e: self._action_toggle())
        self.root.bind("<Return>", lambda e: self._action_toggle())
        self.root.bind("<Tab>", self._action_cycle)
        self.root.bind("r", lambda e: self._action_rotate())
        self.root.bind("R", lambda e: self._action_rotate())
        self.root.bind("n", lambda e: self._action_next_anim())
        self.root.bind("N", lambda e: self._action_next_anim())
        self.root.bind("q", lambda e: self._on_quit())
        self.root.bind("Q", lambda e: self._on_quit())

    def _action_toggle(self) -> None:
        self.state.toggle_splash()

    def _action_cycle(self, event) -> str:
        self.state.cycle_screen()
        return "break"

    def _action_rotate(self) -> None:
        self.state.rotate()

    def _action_next_anim(self) -> None:
        if self.state.screen == SCREEN_SPLASH and self.anim_engine.has_animations:
            self.anim_engine.pick_for_group(self.rate_tracker.group())
            self.state.force_full_redraw = True

    def _setup_tray(self) -> None:
        try:
            tray_img = PILImage.open(theme.PROJECT_ROOT / "assets" / "logo_80.png").convert("RGBA")
        except Exception:
            tray_img = PILImage.new("RGBA", (64, 64), (217, 119, 87, 255))

        menu = pystray.Menu(
            pystray.MenuItem("Show", self._tray_show, default=True),
            pystray.MenuItem("Quit", self._tray_quit),
        )
        self.tray_icon = pystray.Icon("clawdmeter", tray_img, "Clawdmeter", menu)
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _start_poller(self) -> None:
        threading.Thread(target=poller_thread, args=(self.state, self.poll_interval), daemon=True).start()

    def _render_tick(self) -> None:
        if not self.state.running:
            self.root.quit()
            return

        now = time.monotonic()

        if not self.display.connected and now >= self._reconnect_at:
            self.display.reconnect()
            if self.display.connected:
                self.state.force_full_redraw = True
            else:
                self._reconnect_at = now + 5.0

        if self.state.rotation_changed:
            self.display.set_rotation(self.state.rotation)
            self.state.rotation_changed = False

        if self.state.screen != self._last_screen:
            self.state.force_full_redraw = True
            self._last_screen = self.state.screen

        scr_w, scr_h = self.display.logical_size
        data = self.state.get_usage()
        session = self.session_monitor.poll()

        if data.valid:
            self.rate_tracker.sample(data.session_pct)
            if self.state.screen == SCREEN_SPLASH and self.anim_engine.should_auto_rotate():
                self.anim_engine.pick_for_group(self.rate_tracker.group())
                self.state.force_full_redraw = True

        sparkline = self.rate_tracker.sparkline()
        rendered_img = None  # track the last rendered PIL image for preview

        if self.state.screen == SCREEN_SPLASH:
            frame_changed = self.anim_engine.tick()
            if self.state.force_full_redraw or frame_changed:
                frame = self.anim_engine.render(scr_w, scr_h)
                rendered_img = self.renderer.render_splash(frame)
                if self.display.connected:
                    if self.state.force_full_redraw:
                        self.display.send_image(rendered_img, 0, 0)
                    else:
                        for rect in self.anim_engine.changed_cells(scr_w, scr_h):
                            x0, y0, x1, y1 = rect
                            region = rendered_img.crop((x0, y0, x1, y1))
                            self.display.send_image(region, x0, y0)
                self.state.force_full_redraw = False

        elif self.state.screen == SCREEN_USAGE:
            rendered_img = self.renderer.render_usage(
                data, scr_w, scr_h, session=session,
                sparkline_session=sparkline,
            )
            if self.display.connected:
                self.display.send_image(rendered_img, 0, 0)

        elif self.state.screen == SCREEN_STATUS:
            rendered_img = self.renderer.render_status(
                display_connected=self.display.connected,
                port=self.port,
                last_poll_time=self.state.last_poll_time,
                data=data if data.valid else None,
                error=self.state.error,
                width=scr_w,
                height=scr_h,
            )
            if self.display.connected:
                self.display.send_image(rendered_img, 0, 0)

        elif self.state.screen == SCREEN_SESSION:
            rendered_img = self.renderer.render_session(
                session=session,
                data=data if data.valid else None,
                width=scr_w, height=scr_h,
            )
            if self.display.connected:
                self.display.send_image(rendered_img, 0, 0)

        # Update preview canvas
        if rendered_img is not None:
            self._update_preview(rendered_img)

        self._update_labels(data, session)
        self.root.after(100, self._render_tick)

    def _update_preview(self, img: PILImage.Image) -> None:
        try:
            thumb = img.resize((240, 160), PILImage.LANCZOS)
            photo = ImageTk.PhotoImage(thumb)
            self._preview_canvas.delete("all")
            self._preview_canvas.create_image(0, 0, anchor="nw", image=photo)
            self._preview_img_ref = photo  # prevent GC
        except Exception:
            pass

    def _update_labels(self, data: UsageData, session=None) -> None:
        # Update status chips
        if self.display.connected:
            self._chip_display.config(text=f"● {self.port or 'auto'}", fg="#7A9160", bg="#1a2016")
        else:
            self._chip_display.config(text="● disconnected", fg="#B83B2E", bg="#231513")

        screen_name = SCREEN_NAMES.get(self.state.screen, "?")
        self._chip_screen.config(text=screen_name)

        if self.state.last_poll_time:
            elapsed = int(time.time() - self.state.last_poll_time)
            if elapsed < 60:
                poll_str = f"{elapsed}s ago"
            elif elapsed < 3600:
                poll_str = f"{elapsed // 60}m ago"
            else:
                poll_str = f"{elapsed // 3600}h ago"
            poll_color = "#7A9160" if elapsed < 120 else "#C4943A" if elapsed < 300 else "#B83B2E"
            self._chip_poll.config(text=poll_str, fg=poll_color)

        ds = "Connected" if self.display.connected else "Disconnected"
        self._sv_display.set(f"Display: {ds} ({self.port})")
        self._sv_screen.set(f"Screen:  {SCREEN_NAMES.get(self.state.screen, '?')}")
        self._sv_rotation.set(f"Rotation: {self.state.rotation}°")

        if self.state.last_poll_time:
            t = time.strftime("%H:%M:%S", time.localtime(self.state.last_poll_time))
            self._sv_poll.set(f"Last poll: {t}")

        if data.valid:
            self._sv_session.set(f"Session: {int(round(data.session_pct))}%")
            self._sv_weekly.set(f"Weekly:  {int(round(data.weekly_pct))}%")
        elif self.state.error:
            self._sv_session.set(f"Error: {self.state.error}")
            self._sv_weekly.set("")

        if session and session.valid:
            self._sv_model.set(f"Model:   {session.model}")
            self._sv_cost.set(f"Cost:    ${session.cost_usd:.2f}")
            self._sv_context.set(f"Context: {int(round(session.context_pct))}%")
        else:
            self._sv_model.set("Model:   ---")
            self._sv_cost.set("Cost:    ---")
            self._sv_context.set("Context: ---")

        if self.state.screen == SCREEN_SPLASH and self.anim_engine.has_animations:
            self._sv_anim.set(f"Animation: {self.anim_engine.current_name}")
        else:
            self._sv_anim.set("")

    def _on_close(self) -> None:
        self.root.withdraw()

    def _tray_show(self, icon=None, item=None) -> None:
        self.root.after(0, self._do_restore)

    def _do_restore(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _tray_quit(self, icon=None, item=None) -> None:
        self.root.after(0, self._on_quit)

    def _on_quit(self) -> None:
        self.state.running = False
        try:
            self.tray_icon.stop()
        except Exception:
            pass
        self.display.close()
        self.root.quit()

    def run(self) -> None:
        log.info("GUI mode started on %s", self.port)
        self.root.mainloop()
        self.state.running = False
        self.display.close()
