"""Draws a player's skill grid as a PNG image (a "license board" style map)."""
import io
import math

from PIL import Image, ImageDraw, ImageFont

from .skilltree import TREE

SIZE = 1000
MARGIN = 70
BG = (18, 20, 28)
REGION_COLORS = {
    "might": (230, 80, 70),
    "shadow": (170, 100, 230),
    "arcana": (80, 150, 240),
    "faith": (240, 200, 70),
    "bridge": (210, 210, 210),
}
LOCKED = (70, 74, 88)
RADIUS = {"stat": 13, "ability": 17, "passive": 17, "bridge": 17}


def _font(size: int, bold: bool = False):
    for name in (("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"), "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _xy(node_id: str) -> tuple[float, float]:
    x, y = TREE.nodes[node_id]["pos"]
    span = SIZE - 2 * MARGIN
    return MARGIN + x / 100 * span, MARGIN + y / 100 * span


def _shape(draw: ImageDraw.ImageDraw, kind: str, cx: float, cy: float, r: float, **kw):
    if kind == "ability":  # diamond
        pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
        draw.polygon(pts, **kw)
    elif kind == "passive":  # hexagon
        pts = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in range(30, 390, 60)]
        draw.polygon(pts, **kw)
    elif kind == "bridge":  # square
        draw.rectangle([cx - r * 0.85, cy - r * 0.85, cx + r * 0.85, cy + r * 0.85], **kw)
    else:  # stat: circle
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], **kw)


def _dim(color, f=0.45):
    return tuple(int(c * f) for c in color)


def render_grid(unlocked: set[str], title: str = "Skill Grid") -> io.BytesIO:
    available = set(TREE.available(unlocked))
    img = Image.new("RGB", (SIZE, SIZE), BG)
    draw = ImageDraw.Draw(img)

    # Faint region labels in each corner area
    big = _font(30, bold=True)
    for rid, (x, y) in {"might": (24, 24), "shadow": (76, 24), "arcana": (76, 76), "faith": (24, 76)}.items():
        span = SIZE - 2 * MARGIN
        px, py = MARGIN + x / 100 * span, MARGIN + y / 100 * span
        draw.text((px, py), TREE.regions[rid]["name"].upper(), font=big, anchor="mm", fill=_dim(REGION_COLORS[rid], 0.35))

    # Links
    drawn = set()
    for a, neighbours in TREE.links.items():
        for b in neighbours:
            key = tuple(sorted((a, b)))
            if key in drawn:
                continue
            drawn.add(key)
            owned = (a in unlocked) + (b in unlocked)
            color, width = {2: ((235, 235, 235), 5), 1: ((150, 150, 165), 3), 0: ((55, 58, 70), 2)}[owned]
            draw.line([_xy(a), _xy(b)], fill=color, width=width)

    # Nodes
    label_font = _font(14)
    for nid, node in TREE.nodes.items():
        cx, cy = _xy(nid)
        kind = node["kind"]
        r = RADIUS[kind]
        color = REGION_COLORS[node["region"]]
        if nid in unlocked:
            _shape(draw, kind, cx, cy, r + 4, fill=(255, 255, 255))
            _shape(draw, kind, cx, cy, r, fill=color)
            text_fill = (240, 240, 240)
        elif nid in available:
            _shape(draw, kind, cx, cy, r + 6, outline=color, width=2)  # glow ring
            _shape(draw, kind, cx, cy, r, fill=_dim(color, 0.35), outline=color, width=3)
            text_fill = color
        else:
            _shape(draw, kind, cx, cy, r, fill=(32, 34, 44), outline=LOCKED, width=2)
            text_fill = (110, 114, 128)
        draw.text((cx, cy + r + 12), node["name"], font=label_font, anchor="mm", fill=text_fill,
                  stroke_width=3, stroke_fill=BG)

    # Title and legend
    draw.text((SIZE / 2, 22), title, font=_font(26, bold=True), anchor="mm", fill=(240, 240, 240))
    lx, ly = SIZE / 2 - 210, SIZE / 2 - 70
    small = _font(15)
    legend = [("stat", "Stat"), ("ability", "Ability"), ("passive", "Passive"), ("bridge", "Bridge")]
    for i, (kind, label) in enumerate(legend):
        y = ly + i * 34
        _shape(draw, kind, lx + 150, y, 11, fill=(200, 200, 200))
        draw.text((lx + 170, y), label, font=small, anchor="lm", fill=(200, 200, 200))
    states = [((255, 255, 255), "Unlocked"), ((120, 200, 120), "Can unlock"), (LOCKED, "Locked")]
    for i, (col, label) in enumerate(states):
        y = ly + i * 34
        draw.ellipse([lx + 265, y - 9, lx + 283, y + 9], outline=col, width=3)
        draw.text((lx + 293, y), label, font=small, anchor="lm", fill=(200, 200, 200))

    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    buf.seek(0)
    return buf
