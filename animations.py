"""Pixel-art animation engine — loads JSON data from tools/claudepix_data/
and renders 20×20 grid frames to PIL Images.

Ported from firmware/src/splash.cpp.
"""

import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw

import theme

log = logging.getLogger(__name__)

GRID = 20
SPLASH_ROTATE_INTERVAL_S = 5.0

GROUP_NAMES: list[list[str]] = [
    ["expression sleep", "idle breathe", "idle blink", "expression wink"],
    ["idle look around", "work think", "work coding"],
    ["dance sway", "expression surprise", "dance bounce"],
    ["dance bounce dj", "dance sway dj", "dance djmix"],
]


def _parse_color(hex_str: str) -> tuple[int, int, int]:
    """Parse '#RRGGBB' or '#RGB' to an RGB tuple. 'transparent' → black."""
    if hex_str == "transparent":
        return theme.BG
    h = hex_str.lstrip("#")
    if len(h) == 3:
        h = h[0] * 2 + h[1] * 2 + h[2] * 2
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


@dataclass
class Animation:
    name: str
    palette: list[tuple[int, int, int]]
    frames: list[list[list[int]]]
    holds: list[float]


@dataclass
class AnimationEngine:
    data_dir: Path
    anims: list[Animation] = field(default_factory=list)
    _groups: list[list[int]] = field(default_factory=list)
    _group_rotation: list[int] = field(default_factory=list)
    _cur_anim: int = 0
    _cur_frame: int = 0
    _frame_started: float = 0.0
    _last_pick: float = 0.0
    _prev_grid: list[list[int]] | None = None

    def __post_init__(self) -> None:
        self._load_all()
        self._resolve_groups()
        if self.anims:
            self._frame_started = time.monotonic()
            self._last_pick = self._frame_started

    def _load_all(self) -> None:
        data_dir = self.data_dir
        if not data_dir.is_dir():
            log.warning("Animation data dir not found: %s", data_dir)
            return
        for path in sorted(data_dir.glob("*.json")):
            if path.name.startswith("_"):
                continue
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                palette = [_parse_color(c) for c in raw["palette"]]
                while len(palette) < 10:
                    palette.append(theme.BG)
                frames = [f["grid"] for f in raw["frames"]]
                holds = [f["hold"] / 1000.0 for f in raw["frames"]]
                self.anims.append(Animation(
                    name=raw["name"],
                    palette=palette,
                    frames=frames,
                    holds=holds,
                ))
            except (json.JSONDecodeError, KeyError) as e:
                log.warning("Skipping %s: %s", path.name, e)
        log.info("Loaded %d animations", len(self.anims))

    def _resolve_groups(self) -> None:
        name_to_idx = {a.name: i for i, a in enumerate(self.anims)}
        self._groups = []
        self._group_rotation = []
        for names in GROUP_NAMES:
            group = [name_to_idx[n] for n in names if n in name_to_idx]
            self._groups.append(group)
            self._group_rotation.append(0)

    def pick_for_group(self, group: int) -> None:
        """Select the next animation in the given usage-rate group (round-robin)."""
        if not self.anims:
            return
        g = max(0, min(group, len(self._groups) - 1))
        members = self._groups[g]
        if not members:
            return
        rot = self._group_rotation[g] % len(members)
        self._cur_anim = members[rot]
        self._group_rotation[g] = rot + 1
        self._cur_frame = 0
        self._frame_started = time.monotonic()
        self._last_pick = self._frame_started
        self._prev_grid = None

    def tick(self) -> bool:
        """Advance frame if hold time elapsed. Returns True if frame changed."""
        if not self.anims:
            return False
        now = time.monotonic()
        anim = self.anims[self._cur_anim]
        hold = anim.holds[self._cur_frame]
        if now - self._frame_started < hold:
            return False
        self._cur_frame = (self._cur_frame + 1) % len(anim.frames)
        self._frame_started = now
        return True

    def should_auto_rotate(self) -> bool:
        """Check if it's time to auto-cycle to the next animation."""
        if not self.anims:
            return False
        return (time.monotonic() - self._last_pick) >= SPLASH_ROTATE_INTERVAL_S

    def render(self, width: int, height: int) -> Image.Image:
        """Render current animation frame as a PIL Image (square, centered)."""
        img = Image.new("RGB", (width, height), theme.BG)
        if not self.anims:
            return img

        cell = min(width, height) // GRID
        canvas_size = cell * GRID
        ox = (width - canvas_size) // 2
        oy = (height - canvas_size) // 2

        anim = self.anims[self._cur_anim]
        grid = anim.frames[self._cur_frame]
        palette = anim.palette
        draw = ImageDraw.Draw(img)

        for gy in range(GRID):
            for gx in range(GRID):
                code = grid[gy][gx]
                color = palette[code] if code < len(palette) else theme.BG
                x0 = ox + gx * cell
                y0 = oy + gy * cell
                draw.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], fill=color)

        self._prev_grid = grid
        return img

    def changed_cells(self, width: int, height: int) -> list[tuple[int, int, int, int]]:
        """Return bounding boxes of cells that changed since last render."""
        if not self.anims or self._prev_grid is None:
            return [(0, 0, width, height)]

        cell = min(width, height) // GRID
        canvas_size = cell * GRID
        ox = (width - canvas_size) // 2
        oy = (height - canvas_size) // 2

        anim = self.anims[self._cur_anim]
        cur_grid = anim.frames[self._cur_frame]
        rects = []
        for gy in range(GRID):
            for gx in range(GRID):
                if cur_grid[gy][gx] != self._prev_grid[gy][gx]:
                    x0 = ox + gx * cell
                    y0 = oy + gy * cell
                    rects.append((x0, y0, x0 + cell, y0 + cell))
        return rects

    @property
    def has_animations(self) -> bool:
        return len(self.anims) > 0

    @property
    def current_name(self) -> str:
        if not self.anims:
            return ""
        return self.anims[self._cur_anim].name
