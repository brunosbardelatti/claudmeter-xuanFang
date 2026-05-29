"""Generate clawdmeter.ico from the project logo."""

from pathlib import Path
from PIL import Image


def make_ico() -> None:
    root = Path(__file__).resolve().parent.parent
    src = root / "assets" / "logo_80.png"
    dst = root / "assets" / "clawdmeter.ico"

    img = Image.open(src).convert("RGBA")
    sizes = [(16, 16), (32, 32), (48, 48), (256, 256)]
    imgs = [img.resize(s, Image.LANCZOS) for s in sizes]
    imgs[0].save(dst, format="ICO", sizes=sizes, append_images=imgs[1:])
    print(f"Created {dst}")


if __name__ == "__main__":
    make_ico()
