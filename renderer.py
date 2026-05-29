"""Pillow-based UI renderer for the Clawdmeter Turing Smart Screen edition.

Renders three screens (splash, usage, status) as 480×320 PIL Images.
Ported from firmware/src/ui.cpp layout and theme.
"""

import logging
import random
import time

from PIL import Image, ImageDraw, ImageFont

import theme
from api_poller import UsageData

log = logging.getLogger(__name__)

# Spinner frames — UTF-8 decoded from firmware/src/ui.cpp:138-141
SPINNER_FRAMES = ["·", "✻", "✽", "✶", "✳", "✢"]
SPINNER_MS = [260, 130, 130, 130, 130, 260]
SPINNER_PHASES = 2 * (len(SPINNER_FRAMES) - 1)

ANIM_MESSAGES = [
    "Accomplishing", "Elucidating", "Perusing",
    "Actioning", "Enchanting", "Philosophising",
    "Actualizing", "Envisioning", "Pondering",
    "Baking", "Finagling", "Pontificating",
    "Booping", "Flibbertigibbeting", "Processing",
    "Brewing", "Forging", "Puttering",
    "Calculating", "Forming", "Puzzling",
    "Cerebrating", "Frolicking", "Reticulating",
    "Channelling", "Generating", "Ruminating",
    "Churning", "Germinating", "Scheming",
    "Clauding", "Hatching", "Schlepping",
    "Coalescing", "Herding", "Shimmying",
    "Cogitating", "Honking", "Shucking",
    "Combobulating", "Hustling", "Simmering",
    "Computing", "Ideating", "Smooshing",
    "Concocting", "Imagining", "Spelunking",
    "Conjuring", "Incubating", "Spinning",
    "Considering", "Inferring", "Stewing",
    "Contemplating", "Jiving", "Sussing",
    "Cooking", "Manifesting", "Synthesizing",
    "Crafting", "Marinating", "Thinking",
    "Creating", "Meandering", "Tinkering",
    "Crunching", "Moseying", "Transmuting",
    "Deciphering", "Mulling", "Unfurling",
    "Deliberating", "Mustering", "Unravelling",
    "Determining", "Musing", "Vibing",
    "Discombobulating", "Noodling", "Wandering",
    "Divining", "Percolating", "Whirring",
    "Doing", "Wibbling",
    "Effecting", "Wizarding",
    "Working", "Wrangling",
]

ANIM_MSG_INTERVAL = 4.0  # seconds between verb changes


def _pct_color(pct: float) -> tuple[int, int, int]:
    if pct >= 80.0:
        return theme.RED
    if pct >= 50.0:
        return theme.AMBER
    return theme.GREEN


def _format_reset_time(mins: int) -> str:
    if mins < 0:
        return "---"
    if mins < 60:
        return f"Resets in {mins}m"
    if mins < 1440:
        return f"Resets in {mins // 60}h {mins % 60}m"
    return f"Resets in {mins // 1440}d {(mins % 1440) // 60}h"


class Renderer:
    def __init__(self):
        self._load_fonts()
        self._load_logo()

        self._spinner_phase = 0
        self._spinner_last = time.monotonic()
        self._msg_idx = random.randint(0, len(ANIM_MESSAGES) - 1)
        self._msg_last = time.monotonic()

    def _load_fonts(self) -> None:
        try:
            self.font_title = ImageFont.truetype(theme.FONT_TIEMPOS, theme.FONT_TITLE)
            self.font_pct = ImageFont.truetype(theme.FONT_STYRENE, theme.FONT_PCT)
            self.font_pill = ImageFont.truetype(theme.FONT_STYRENE, theme.FONT_PILL)
            self.font_reset = ImageFont.truetype(theme.FONT_STYRENE, theme.FONT_RESET)
            self.font_spinner = ImageFont.truetype(theme.FONT_MONO, theme.FONT_SPINNER)
            self.font_label = ImageFont.truetype(theme.FONT_STYRENE, theme.FONT_LABEL)
            self.font_credit = ImageFont.truetype(theme.FONT_STYRENE, theme.FONT_CREDIT)
        except OSError as e:
            log.warning("Font load error (falling back to default): %s", e)
            default = ImageFont.load_default()
            self.font_title = default
            self.font_pct = default
            self.font_pill = default
            self.font_reset = default
            self.font_spinner = default
            self.font_label = default
            self.font_credit = default

    def _load_logo(self) -> None:
        logo_path = theme.PROJECT_ROOT / "assets" / "logo_80.png"
        try:
            self._logo = Image.open(logo_path).convert("RGBA")
            self._logo = self._logo.resize(
                (theme.LOGO_SIZE, theme.LOGO_SIZE), Image.LANCZOS
            )
        except OSError:
            self._logo = None
            log.warning("Logo not found at %s", logo_path)

    def _tick_spinner(self) -> str:
        now = time.monotonic()
        idx = self._spinner_phase
        if idx >= len(SPINNER_FRAMES):
            idx = SPINNER_PHASES - idx
        hold = SPINNER_MS[idx] / 1000.0
        if now - self._spinner_last >= hold:
            self._spinner_phase = (self._spinner_phase + 1) % SPINNER_PHASES
            self._spinner_last = now

        if now - self._msg_last >= ANIM_MSG_INTERVAL:
            self._msg_idx = random.randint(0, len(ANIM_MESSAGES) - 1)
            self._msg_last = now

        frame_idx = self._spinner_phase
        if frame_idx >= len(SPINNER_FRAMES):
            frame_idx = SPINNER_PHASES - frame_idx
        symbol = SPINNER_FRAMES[frame_idx]
        verb = ANIM_MESSAGES[self._msg_idx]
        return f"{symbol} {verb}…"

    def _draw_logo(self, img: Image.Image) -> None:
        if self._logo:
            img.paste(
                self._logo,
                (theme.MARGIN, theme.TITLE_Y),
                self._logo,
            )

    def _draw_panel(
        self,
        draw: ImageDraw.ImageDraw,
        y: int,
        label: str,
        pct: float,
        reset_mins: int,
        width: int = 0,
        panel_h: int = 0,
    ) -> None:
        W = width or theme.SCREEN_W
        M = theme.MARGIN
        panel_x = M
        panel_w = W - 2 * M
        panel_h = panel_h or theme.PANEL_H

        draw.rounded_rectangle(
            [panel_x, y, panel_x + panel_w, y + panel_h],
            radius=theme.PANEL_RADIUS,
            fill=theme.PANEL,
        )

        color = _pct_color(pct)
        pct_text = f"{int(round(pct))}%"
        draw.text(
            (panel_x + theme.PANEL_PAD_X, y + theme.PCT_Y_OFFSET),
            pct_text,
            fill=color,
            font=self.font_pct,
        )

        pill_text = label
        pill_bbox = self.font_pill.getbbox(pill_text)
        pill_w = pill_bbox[2] - pill_bbox[0] + 16
        pill_h = pill_bbox[3] - pill_bbox[1] + 8
        pill_x = panel_x + panel_w - theme.PANEL_PAD_X - pill_w
        pill_y = y + theme.PILL_Y_OFFSET
        draw.rounded_rectangle(
            [pill_x, pill_y, pill_x + pill_w, pill_y + pill_h],
            radius=pill_h // 2,
            fill=theme.BAR_BG,
        )
        draw.text(
            (pill_x + 8, pill_y + 4),
            pill_text,
            fill=theme.DIM,
            font=self.font_pill,
        )

        bar_x = panel_x + theme.PANEL_PAD_X
        bar_y = y + theme.BAR_Y_OFFSET
        bar_w = panel_w - 2 * theme.PANEL_PAD_X
        bar_h = theme.BAR_H

        draw.rounded_rectangle(
            [bar_x, bar_y, bar_x + bar_w, bar_y + bar_h],
            radius=theme.BAR_RADIUS,
            fill=theme.BAR_BG,
        )

        fill_w = max(0, int(bar_w * min(pct, 100.0) / 100.0))
        if fill_w > 0:
            draw.rounded_rectangle(
                [bar_x, bar_y, bar_x + fill_w, bar_y + bar_h],
                radius=theme.BAR_RADIUS,
                fill=color,
            )

        reset_text = _format_reset_time(reset_mins)
        draw.text(
            (bar_x, y + theme.RESET_Y_OFFSET),
            reset_text,
            fill=theme.DIM,
            font=self.font_reset,
        )

    def render_usage(
        self, data: UsageData,
        width: int = 0, height: int = 0,
    ) -> Image.Image:
        W = width or theme.SCREEN_W
        H = height or theme.SCREEN_H
        img = Image.new("RGB", (W, H), theme.BG)
        draw = ImageDraw.Draw(img)

        self._draw_logo(img)

        title = "Usage"
        title_bbox = self.font_title.getbbox(title)
        title_w = title_bbox[2] - title_bbox[0]
        draw.text(
            ((W - title_w) // 2, theme.TITLE_Y),
            title,
            fill=theme.TEXT,
            font=self.font_title,
        )

        portrait = H > W
        if portrait:
            panel_h = 120
            gap = 16
            content_y = 70
        else:
            panel_h = theme.PANEL_H
            gap = theme.PANEL_GAP
            content_y = theme.CONTENT_Y

        y1 = content_y
        self._draw_panel(
            draw, y1, "Current",
            data.session_pct, data.session_reset_mins,
            width=W, panel_h=panel_h,
        )

        y2 = y1 + panel_h + gap
        self._draw_panel(
            draw, y2, "Weekly",
            data.weekly_pct, data.weekly_reset_mins,
            width=W, panel_h=panel_h,
        )

        spinner_text = self._tick_spinner()
        draw.text(
            (theme.MARGIN + 4, H - 24),
            spinner_text,
            fill=theme.ACCENT,
            font=self.font_spinner,
        )

        return img

    def render_splash(self, anim_frame: Image.Image) -> Image.Image:
        return anim_frame

    def render_status(
        self,
        display_connected: bool,
        port: str,
        last_poll_time: float | None,
        data: UsageData | None,
        error: str | None = None,
        width: int = 0,
        height: int = 0,
    ) -> Image.Image:
        W = width or theme.SCREEN_W
        H = height or theme.SCREEN_H
        img = Image.new("RGB", (W, H), theme.BG)
        draw = ImageDraw.Draw(img)

        self._draw_logo(img)

        title = "Status"
        title_bbox = self.font_title.getbbox(title)
        title_w = title_bbox[2] - title_bbox[0]
        draw.text(
            ((W - title_w) // 2, theme.TITLE_Y),
            title,
            fill=theme.TEXT,
            font=self.font_title,
        )

        panel_x = theme.MARGIN
        panel_w = W - 2 * theme.MARGIN
        panel_y = theme.CONTENT_Y
        panel_h = 140
        draw.rounded_rectangle(
            [panel_x, panel_y, panel_x + panel_w, panel_y + panel_h],
            radius=theme.PANEL_RADIUS,
            fill=theme.PANEL,
        )

        lx = panel_x + theme.PANEL_PAD_X
        ly = panel_y + 12

        disp_status = "Connected" if display_connected else "Disconnected"
        disp_color = theme.GREEN if display_connected else theme.RED
        draw.text((lx, ly), "Display:", fill=theme.DIM, font=self.font_label)
        draw.text((lx + 70, ly), disp_status, fill=disp_color, font=self.font_label)
        ly += 22

        draw.text((lx, ly), "Port:", fill=theme.DIM, font=self.font_label)
        draw.text((lx + 70, ly), port, fill=theme.TEXT, font=self.font_label)
        ly += 22

        if last_poll_time:
            t = time.strftime("%H:%M:%S", time.localtime(last_poll_time))
            draw.text((lx, ly), "Last poll:", fill=theme.DIM, font=self.font_label)
            draw.text((lx + 70, ly), t, fill=theme.TEXT, font=self.font_label)
        ly += 22

        if data and data.valid:
            draw.text((lx, ly), "Session:", fill=theme.DIM, font=self.font_label)
            sc = _pct_color(data.session_pct)
            draw.text(
                (lx + 70, ly),
                f"{int(round(data.session_pct))}%",
                fill=sc, font=self.font_label,
            )
            draw.text((lx + 130, ly), "Weekly:", fill=theme.DIM, font=self.font_label)
            wc = _pct_color(data.weekly_pct)
            draw.text(
                (lx + 200, ly),
                f"{int(round(data.weekly_pct))}%",
                fill=wc, font=self.font_label,
            )
        elif error:
            draw.text((lx, ly), error, fill=theme.RED, font=self.font_label)
        else:
            draw.text((lx, ly), "Waiting for data...", fill=theme.DIM, font=self.font_label)

        credit_y = H - 40
        draw.text(
            (theme.MARGIN, credit_y),
            "Built by @hermannbjorgvin",
            fill=theme.DIM,
            font=self.font_credit,
        )
        draw.text(
            (theme.MARGIN, credit_y + 16),
            "Clawd animation by @amaanbuilds",
            fill=theme.DIM,
            font=self.font_credit,
        )

        return img
