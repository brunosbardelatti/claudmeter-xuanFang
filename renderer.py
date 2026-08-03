"""Pillow-based UI renderer for the Clawdmeter Turing Smart Screen edition.

Renders four screens (usage, session, status, splash) as PIL Images.
"""

import logging
import random
import time

from PIL import Image, ImageDraw, ImageFont

import theme
from api_poller import UsageData
from session_monitor import SessionData

log = logging.getLogger(__name__)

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

ANIM_MSG_INTERVAL = 4.0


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


def _format_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.0f}k"
    return str(n)


def _fresh_color(elapsed: float) -> tuple[int, int, int]:
    if elapsed < 0:
        return theme.DIM
    if elapsed < theme.FRESH_MAX_AGE_OK:
        return theme.GREEN
    if elapsed < theme.FRESH_MAX_AGE_WARN:
        return theme.AMBER
    return theme.RED


def _format_elapsed(elapsed: float) -> str:
    if elapsed < 0:
        return ""
    s = int(elapsed)
    if s < 60:
        return f"{s}s ago"
    if s < 3600:
        return f"{s // 60}m ago"
    return f"{s // 3600}h ago"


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
            self.font_title   = ImageFont.truetype(theme.FONT_TIEMPOS, theme.FONT_TITLE)
            self.font_pct     = ImageFont.truetype(theme.FONT_STYRENE, theme.FONT_PCT)
            self.font_pill    = ImageFont.truetype(theme.FONT_STYRENE, theme.FONT_PILL)
            self.font_reset   = ImageFont.truetype(theme.FONT_STYRENE, theme.FONT_RESET)
            self.font_spinner = ImageFont.truetype(theme.FONT_MONO,    theme.FONT_SPINNER)
            self.font_label   = ImageFont.truetype(theme.FONT_STYRENE, theme.FONT_LABEL)
            self.font_credit  = ImageFont.truetype(theme.FONT_STYRENE, theme.FONT_CREDIT)
            self.font_session = ImageFont.truetype(theme.FONT_STYRENE, theme.FONT_SESSION)
        except OSError as e:
            log.warning("Font load error (falling back to default): %s", e)
            default = ImageFont.load_default()
            for attr in ("font_title", "font_pct", "font_pill", "font_reset",
                         "font_spinner", "font_label", "font_credit", "font_session"):
                setattr(self, attr, default)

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

    # ------------------------------------------------------------------
    # Shared header: logo + title + freshness dot
    # ------------------------------------------------------------------
    def _draw_header(
        self,
        img: Image.Image,
        draw: ImageDraw.ImageDraw,
        title: str,
        width: int,
        elapsed: float = -1.0,
    ) -> None:
        if self._logo:
            img.paste(self._logo, (theme.MARGIN, theme.TITLE_Y), self._logo)

        title_bbox = self.font_title.getbbox(title)
        title_w = title_bbox[2] - title_bbox[0]
        draw.text(
            ((width - title_w) // 2, theme.TITLE_Y),
            title,
            fill=theme.TEXT,
            font=self.font_title,
        )

        # Freshness dot + elapsed text (top-right)
        if elapsed >= 0:
            dot_color = _fresh_color(elapsed)
            elapsed_str = _format_elapsed(elapsed)
            fresh_text = f"• {elapsed_str}" if elapsed_str else "•"
            draw.text(
                (width - theme.MARGIN - self.font_session.getbbox(fresh_text)[2], theme.TITLE_Y + 6),
                fresh_text,
                fill=dot_color,
                font=self.font_session,
            )

    # ------------------------------------------------------------------
    # Session card (compact row below header, properly anchored)
    # ------------------------------------------------------------------
    def _draw_session_card(
        self,
        draw: ImageDraw.ImageDraw,
        session: SessionData,
        width: int,
    ) -> None:
        M = theme.MARGIN
        y = theme.SESSION_CARD_Y
        card_h = theme.SESSION_CARD_H
        card_w = width - 2 * M

        draw.rounded_rectangle(
            [M, y, M + card_w, y + card_h],
            radius=4,
            fill=theme.PANEL,
        )

        px = M + 8
        py = y + (card_h - self.font_session.getbbox("A")[3]) // 2

        model = session.model or "---"
        draw.text((px, py), model, fill=theme.DIM, font=self.font_session)
        model_w = self.font_session.getbbox(model)[2]
        px += model_w + 10

        # Separator
        draw.text((px, py), "|", fill=theme.BAR_BG, font=self.font_session)
        px += self.font_session.getbbox("|")[2] + 10

        # Cost
        cost_text = f"${session.cost_usd:.2f}"
        draw.text((px, py), cost_text, fill=theme.ACCENT, font=self.font_session)

        # Context bar — right-aligned
        ctx_bar_w = theme.SESSION_CTX_W
        ctx_bar_h = theme.SESSION_CTX_H
        ctx_x = M + card_w - 8 - ctx_bar_w - 24
        ctx_y = y + (card_h - ctx_bar_h) // 2
        draw.rounded_rectangle(
            [ctx_x, ctx_y, ctx_x + ctx_bar_w, ctx_y + ctx_bar_h],
            radius=ctx_bar_h // 2,
            fill=theme.BAR_BG,
        )
        fill_w = max(0, int(ctx_bar_w * min(session.context_pct, 100.0) / 100.0))
        if fill_w > 0:
            draw.rounded_rectangle(
                [ctx_x, ctx_y, ctx_x + fill_w, ctx_y + ctx_bar_h],
                radius=ctx_bar_h // 2,
                fill=_pct_color(session.context_pct),
            )
        ctx_pct_text = f"{int(round(session.context_pct))}%"
        draw.text(
            (ctx_x + ctx_bar_w + 4, py),
            ctx_pct_text,
            fill=theme.DIM,
            font=self.font_session,
        )

    # ------------------------------------------------------------------
    # Usage panel with sparkline
    # ------------------------------------------------------------------
    def _draw_panel(
        self,
        draw: ImageDraw.ImageDraw,
        y: int,
        label: str,
        pct: float,
        reset_mins: int,
        sparkline_pts: list[float] | None,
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

        # Sparkline — right-aligned in the reset row
        if sparkline_pts and len(sparkline_pts) >= 2:
            self._draw_sparkline(
                draw,
                pts=sparkline_pts,
                x=panel_x + panel_w - theme.PANEL_PAD_X - 36,
                y=y + theme.SPARKLINE_Y_OFFSET,
                w=36,
                h=12,
                color=color,
            )

    def _draw_sparkline(
        self,
        draw: ImageDraw.ImageDraw,
        pts: list[float],
        x: int,
        y: int,
        w: int,
        h: int,
        color: tuple[int, int, int],
    ) -> None:
        if len(pts) < 2:
            return
        mn = min(pts)
        mx = max(pts)
        span = mx - mn if mx != mn else 1.0
        bar_w = max(2, (w - (len(pts) - 1)) // len(pts))
        gap = 1
        dim_color = tuple(max(0, int(c * 0.35)) for c in color)
        for i, v in enumerate(pts):
            norm = (v - mn) / span
            bh = max(2, int(norm * h))
            bx = x + i * (bar_w + gap)
            by = y + h - bh
            c = color if i == len(pts) - 1 else dim_color
            draw.rectangle([bx, by, bx + bar_w - 1, y + h], fill=c)

    # ------------------------------------------------------------------
    # render_usage
    # ------------------------------------------------------------------
    def render_usage(
        self,
        data: UsageData,
        width: int = 0,
        height: int = 0,
        session: SessionData | None = None,
        sparkline_session: list[float] | None = None,
        sparkline_weekly: list[float] | None = None,
    ) -> Image.Image:
        W = width or theme.SCREEN_W
        H = height or theme.SCREEN_H
        img = Image.new("RGB", (W, H), theme.BG)
        draw = ImageDraw.Draw(img)

        elapsed = session.elapsed_seconds() if (session and session.valid) else -1.0
        self._draw_header(img, draw, "Usage", W, elapsed=elapsed)

        has_session = session is not None and session.valid
        if has_session:
            self._draw_session_card(draw, session, W)

        portrait = H > W
        if portrait:
            panel_h = 120
            gap = 16
            content_y = theme.CONTENT_Y + 8
        else:
            panel_h = theme.PANEL_H
            gap = theme.PANEL_GAP
            content_y = theme.CONTENT_Y

        y1 = content_y
        self._draw_panel(
            draw, y1, "Current",
            data.session_pct, data.session_reset_mins,
            sparkline_pts=sparkline_session,
            width=W, panel_h=panel_h,
        )

        y2 = y1 + panel_h + gap
        self._draw_panel(
            draw, y2, "Weekly",
            data.weekly_pct, data.weekly_reset_mins,
            sparkline_pts=sparkline_weekly,
            width=W, panel_h=panel_h,
        )

        spinner_text = self._tick_spinner()
        draw.text(
            (theme.MARGIN + 4, H - 22),
            spinner_text,
            fill=theme.ACCENT,
            font=self.font_spinner,
        )

        return img

    # ------------------------------------------------------------------
    # render_session — new 4th screen
    # ------------------------------------------------------------------
    def render_session(
        self,
        session: SessionData,
        data: UsageData | None,
        width: int = 0,
        height: int = 0,
    ) -> Image.Image:
        W = width or theme.SCREEN_W
        H = height or theme.SCREEN_H
        img = Image.new("RGB", (W, H), theme.BG)
        draw = ImageDraw.Draw(img)

        elapsed = session.elapsed_seconds() if session.valid else -1.0
        self._draw_header(img, draw, "Session", W, elapsed=elapsed)

        if not session.valid:
            draw.text(
                (theme.MARGIN, theme.CONTENT_Y),
                "No active session.\nConfigure statusLine in Claude Code.",
                fill=theme.DIM,
                font=self.font_label,
            )
            return img

        M = theme.MARGIN
        # Model name
        draw.text((M, 46), session.model or "---", fill=theme.DIM, font=self.font_session)

        # Cost — hero number, right side
        cost_text = f"${session.cost_usd:.2f}"
        cost_bbox = self.font_pct.getbbox(cost_text)
        cost_x = W - M - (cost_bbox[2] - cost_bbox[0])
        draw.text((cost_x, 40), cost_text, fill=theme.ACCENT, font=self.font_pct)
        draw.text(
            (cost_x, 40 + (cost_bbox[3] - cost_bbox[1]) + 2),
            "session cost",
            fill=theme.DIM,
            font=self.font_credit,
        )

        # Context bar — full width, tall
        ctx_label = "Context Window"
        ctx_pct_str = f"{int(round(session.context_pct))}%"
        draw.text((M, 84), ctx_label, fill=theme.DIM, font=self.font_reset)
        ctx_pct_bbox = self.font_reset.getbbox(ctx_pct_str)
        draw.text(
            (W - M - (ctx_pct_bbox[2] - ctx_pct_bbox[0]), 84),
            ctx_pct_str,
            fill=_pct_color(session.context_pct),
            font=self.font_reset,
        )

        ctx_bar_y = 102
        ctx_bar_h = 16
        ctx_bar_w = W - 2 * M
        draw.rounded_rectangle(
            [M, ctx_bar_y, M + ctx_bar_w, ctx_bar_y + ctx_bar_h],
            radius=ctx_bar_h // 2,
            fill=theme.BAR_BG,
        )
        fill_w = max(0, int(ctx_bar_w * min(session.context_pct, 100.0) / 100.0))
        if fill_w > 0:
            draw.rounded_rectangle(
                [M, ctx_bar_y, M + fill_w, ctx_bar_y + ctx_bar_h],
                radius=ctx_bar_h // 2,
                fill=_pct_color(session.context_pct),
            )

        # Divider
        divider_y = ctx_bar_y + ctx_bar_h + 14
        draw.line([(M, divider_y), (W - M, divider_y)], fill=theme.PANEL, width=1)

        # Stats row
        stats_y = divider_y + 12
        stats = [
            (_format_tokens(session.tokens_in),  "tokens in"),
            (_format_tokens(session.tokens_out), "tokens out"),
        ]
        if data and data.valid:
            stats.append((f"{int(round(data.session_pct))}%", "rate limit"))

        cell_w = (W - 2 * M) // len(stats)
        for i, (val, lbl) in enumerate(stats):
            cx = M + i * cell_w
            cy = stats_y
            draw.rounded_rectangle(
                [cx + 2, cy, cx + cell_w - 2, cy + 50],
                radius=6,
                fill=theme.PANEL,
            )
            val_bbox = self.font_pct.getbbox(val)
            draw.text(
                (cx + 2 + (cell_w - 4 - (val_bbox[2] - val_bbox[0])) // 2, cy + 8),
                val,
                fill=theme.TEXT,
                font=self.font_pct,
            )
            lbl_bbox = self.font_credit.getbbox(lbl)
            draw.text(
                (cx + 2 + (cell_w - 4 - (lbl_bbox[2] - lbl_bbox[0])) // 2, cy + 34),
                lbl,
                fill=theme.DIM,
                font=self.font_credit,
            )

        # Spinner
        spinner_text = self._tick_spinner()
        draw.text(
            (theme.MARGIN + 4, H - 22),
            spinner_text,
            fill=theme.ACCENT,
            font=self.font_spinner,
        )

        return img

    # ------------------------------------------------------------------
    # render_splash
    # ------------------------------------------------------------------
    def render_splash(self, anim_frame: Image.Image) -> Image.Image:
        return anim_frame

    # ------------------------------------------------------------------
    # render_status — redesigned 2×2 grid
    # ------------------------------------------------------------------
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

        poll_elapsed = (time.time() - last_poll_time) if last_poll_time else -1.0
        self._draw_header(img, draw, "Status", W, elapsed=poll_elapsed)

        M = theme.MARGIN
        grid_y = 52
        grid_h = H - grid_y - 36
        cell_w = (W - 2 * M - 8) // 2
        cell_h = (grid_h - 8) // 2

        def draw_card(col: int, row: int, heading: str, value: str, value_color, sub: str = "",
                      bar_pct: float = -1.0, bar_color=None) -> None:
            cx = M + col * (cell_w + 8)
            cy = grid_y + row * (cell_h + 8)
            draw.rounded_rectangle(
                [cx, cy, cx + cell_w, cy + cell_h],
                radius=theme.PANEL_RADIUS,
                fill=theme.PANEL,
            )
            draw.text((cx + 10, cy + 8), heading, fill=theme.DIM, font=self.font_credit)
            draw.text((cx + 10, cy + 22), value, fill=value_color, font=self.font_label)
            if sub:
                draw.text((cx + 10, cy + 38), sub, fill=theme.DIM, font=self.font_credit)
            if bar_pct >= 0:
                bx = cx + 10
                by = cy + cell_h - 14
                bw = cell_w - 20
                bh = 6
                draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=3, fill=theme.BAR_BG)
                fw = max(0, int(bw * min(bar_pct, 100.0) / 100.0))
                if fw > 0:
                    draw.rounded_rectangle(
                        [bx, by, bx + fw, by + bh],
                        radius=3,
                        fill=bar_color or _pct_color(bar_pct),
                    )

        # Card 0,0 — Display connection
        conn_color = theme.GREEN if display_connected else theme.RED
        conn_text = "Connected" if display_connected else "Disconnected"
        port_str = port if port else "---"
        draw_card(0, 0, "Display", conn_text, conn_color, sub=port_str)

        # Card 1,0 — Last poll
        if last_poll_time:
            poll_time_str = time.strftime("%H:%M:%S", time.localtime(last_poll_time))
            poll_sub = _format_elapsed(poll_elapsed)
        else:
            poll_time_str = "---"
            poll_sub = ""
        draw_card(1, 0, "Last Poll", poll_time_str, theme.TEXT, sub=poll_sub)

        # Card 0,1 — Session usage
        if data and data.valid:
            draw_card(0, 1, "Session", f"{int(round(data.session_pct))}%",
                      _pct_color(data.session_pct),
                      sub=_format_reset_time(data.session_reset_mins),
                      bar_pct=data.session_pct)
        elif error:
            draw_card(0, 1, "Session", "Error", theme.RED, sub=error[:20])
        else:
            draw_card(0, 1, "Session", "---", theme.DIM, sub="Waiting…")

        # Card 1,1 — Weekly usage
        if data and data.valid:
            draw_card(1, 1, "Weekly", f"{int(round(data.weekly_pct))}%",
                      _pct_color(data.weekly_pct),
                      sub=_format_reset_time(data.weekly_reset_mins),
                      bar_pct=data.weekly_pct)
        else:
            draw_card(1, 1, "Weekly", "---", theme.DIM)

        # Footer credits
        draw.text(
            (M, H - 26),
            "Built by @hermannbjorgvin  ·  Clawd by @amaanbuilds",
            fill=theme.DIM,
            font=self.font_credit,
        )

        return img
