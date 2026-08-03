from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent

# ---------------------------------------------------------------------------
# Colors (RGB tuples) — ported from firmware/src/theme.h
# ---------------------------------------------------------------------------
BG      = (0x00, 0x00, 0x00)
PANEL   = (0x1F, 0x1F, 0x1E)
TEXT    = (0xFA, 0xF9, 0xF5)
DIM     = (0xB0, 0xAE, 0xA5)
ACCENT  = (0xD9, 0x77, 0x57)
GREEN   = (0x7A, 0x91, 0x60)
AMBER   = (0xC4, 0x94, 0x3A)
RED     = (0xB8, 0x3B, 0x2E)
BAR_BG  = (0x25, 0x23, 0x20)

# ---------------------------------------------------------------------------
# Display geometry — Turing Smart Screen 3.5" landscape
# ---------------------------------------------------------------------------
SCREEN_W = 480
SCREEN_H = 320

# ---------------------------------------------------------------------------
# Font paths
# ---------------------------------------------------------------------------
FONT_STYRENE = str(PROJECT_ROOT / "assets" / "StyreneB-Regular.otf")
FONT_TIEMPOS = str(PROJECT_ROOT / "assets" / "TiemposText-400-Regular.otf")
FONT_MONO    = str(PROJECT_ROOT / "assets" / "DejaVuSansMono.ttf")

# ---------------------------------------------------------------------------
# Layout constants — "mini" breakpoint adapted for 480×320
# ---------------------------------------------------------------------------
MARGIN       = 16
TITLE_Y      = 12
CONTENT_Y    = 76   # pushed down to accommodate session card (was 64)
PANEL_H      = 106
PANEL_GAP    = 10
BAR_H        = 16
BAR_RADIUS   = 8
PANEL_RADIUS = 8
PANEL_PAD_X  = 14
PANEL_PAD_Y  = 10

# Offsets inside each usage panel
PCT_Y_OFFSET    = 6
PILL_Y_OFFSET   = 8
BAR_Y_OFFSET    = 44
RESET_Y_OFFSET  = 72
SPARKLINE_Y_OFFSET = 70  # right-side of reset row

# Font sizes
FONT_TITLE   = 26
FONT_PCT     = 26
FONT_PILL    = 12
FONT_RESET   = 13
FONT_SPINNER = 15
FONT_LABEL   = 14
FONT_CREDIT  = 12
FONT_SESSION = 11

# Session card (replaces inline session bar — now a proper card below header)
SESSION_CARD_H   = 20
SESSION_CARD_Y   = 44   # anchored below logo/title, never overlapping
SESSION_CTX_W    = 48
SESSION_CTX_H    = 7

# Logo
LOGO_SIZE = 30

# Freshness indicator
FRESH_MAX_AGE_OK   = 120   # seconds — show green dot
FRESH_MAX_AGE_WARN = 300   # seconds — show amber dot

# ---------------------------------------------------------------------------
# Animation data path
# ---------------------------------------------------------------------------
ANIM_DATA_DIR = PROJECT_ROOT / "tools" / "claudepix_data"
