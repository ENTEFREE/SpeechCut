"""Title-only fallback. No voice features, frame grabs, account names or metadata."""

from common import ui_font
from PIL import Image, ImageDraw


def draw(fmt, spec):
    vertical = fmt == "V"
    key = "vertical" if vertical else "horizontal"
    size = (1080, 1440) if vertical else (1920, 1080)
    w, h = size
    bg = spec.get("background", (244, 242, 232))
    ink = spec.get("ink", (14, 53, 48))
    accent = spec.get("accent", (222, 79, 36))
    page = Image.new("RGB", size, bg)
    d = ImageDraw.Draw(page)
    left = 88 if vertical else 126

    def label(text, maximum, top, bottom, color):
        for px in range(min(maximum, bottom - top), 19, -2):
            f = ui_font("Black", px)
            a, b, c, e = d.textbbox((0, 0), text, font=f)
            if c - a <= w - 2 * left and e - b <= bottom - top:
                d.text((left - a, (top + bottom - e - b) // 2), text, font=f, fill=color)
                return
        raise SystemExit("Shorten the text on the title card")

    for j, bar in enumerate((18, 33, 47, 25)):
        x = left + j * 18
        y = int(h * 0.11)
        d.rounded_rectangle((x, y - bar, x + 9, y + bar), 4, fill=accent)
    d.line((left + 100, y, w - left, y), fill=ink, width=3)
    for i, (text, _) in enumerate(spec[key]):
        top = int(h * (0.22 + i * 0.177))
        label(text, 177 if vertical else 165, top, top + int(h * 0.155), accent if i == 2 else ink)
    d.rectangle((0, int(0.81 * h), w, h), fill=ink)
    band = spec[key + "_band"][0]
    if not vertical:
        band = "".join(t for t, _ in band)
    label(band, 60 if vertical else 70, int(0.84 * h), int(0.96 * h), (255, 255, 255))
    path = "cover_vertical.png" if vertical else "cover_horizontal.jpg"
    page.save(path, quality=96)
    return path
