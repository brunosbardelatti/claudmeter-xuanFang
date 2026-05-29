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
GREEN   = (0x78, 0x8C, 0x5D)
AMBER   = (0xD9, 0x77, 0x57)
RED     = (0xC0, 0x39, 0x2B)
BAR_BG  = (0x2A, 0x2A, 0x28)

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
TITLE_Y      = 16
CONTENT_Y    = 64
PANEL_H      = 100
PANEL_GAP    = 12
BAR_H        = 14
BAR_RADIUS   = 7
PANEL_RADIUS = 8
PANEL_PAD_X  = 14
PANEL_PAD_Y  = 10

# Offsets inside each usage panel
PCT_Y_OFFSET    = 8
PILL_Y_OFFSET   = 10
BAR_Y_OFFSET    = 44
RESET_Y_OFFSET  = 68

# Font sizes
FONT_TITLE   = 28
FONT_PCT     = 24
FONT_PILL    = 13
FONT_RESET   = 14
FONT_SPINNER = 16
FONT_LABEL   = 14
FONT_CREDIT  = 12

# Logo
LOGO_SIZE = 40

# ---------------------------------------------------------------------------
# Animation data path
# ---------------------------------------------------------------------------
ANIM_DATA_DIR = PROJECT_ROOT / "tools" / "claudepix_data"
