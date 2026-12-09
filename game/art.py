"""Drawing helpers: fonts, space backgrounds, bars, and the character/enemy sprites.

Sprites are drawn with simple shapes (no image files needed). Each sprite is drawn on a
100x100 grid at 4x size and scaled down, which smooths the edges.
"""
import math
import random
import re
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

WHITE = (240, 244, 255)
MUTED = (150, 160, 185)
PANEL = (14, 18, 34)

STAT_LABELS = {"hp": "HP", "str": "ATK", "mag": "TECH", "def": "DEF", "spd": "SPD",
               "crit": "CRIT", "critdmg": "CRIT DMG", "acc": "ACC", "eva": "EVA", "res": "RES"}
PCT_STATS = ("crit", "critdmg", "acc", "eva", "res")  # shown with a % sign


def stat_str(k: str, v) -> str:
    """'+10 ATK', '+2% CRIT', '-2 SPD'."""
    v = round(v) if abs(v - round(v)) < 1e-9 else round(v, 1)
    return f"{'+' if v > 0 else ''}{v}{'%' if k in PCT_STATS else ''} {STAT_LABELS[k]}"


# ---------------------------------------------------------------- fonts
@lru_cache(maxsize=64)
def font(size: int, bold: bool = False, display: bool = False) -> ImageFont.FreeTypeFont:
    """display=True uses a squarer 'sci-fi' face for titles when one is installed."""
    names = []
    if display:
        names.append("bahnschrift.ttf")
    names += (["segoeuib.ttf", "DejaVuSans-Bold.ttf", "arialbd.ttf"] if bold
              else ["segoeui.ttf", "DejaVuSans.ttf", "arial.ttf"])
    for name in names:
        try:
            f = ImageFont.truetype(name, size)
        except OSError:
            continue
        if name == "bahnschrift.ttf":
            try:
                f.set_variation_by_name("Bold" if bold else "SemiBold")
            except Exception:  # noqa: BLE001 - older FreeType builds can't do variations
                pass
        return f
    return ImageFont.load_default(size=size)


def plain(text: str) -> str:
    """Strip Discord markdown and emoji, which the image fonts can't draw."""
    text = text.replace("**", "").replace("*", "")
    text = re.sub(r"[\U0001F000-\U0001FFFF☀-➿⬀-⯿️‍]", "", text)
    return text.strip()


def fit(draw: ImageDraw.ImageDraw, text: str, f, width: int) -> str:
    """Shorten text with an ellipsis so it fits in width pixels."""
    if draw.textlength(text, font=f) <= width:
        return text
    while text and draw.textlength(text + "…", font=f) > width:
        text = text[:-1]
    return text + "…"


# ---------------------------------------------------------------- colours
def shade(c, f: float):
    return tuple(max(0, min(255, int(v * f))) for v in c[:3])


def mix(a, b, t: float):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---------------------------------------------------------------- backgrounds
@lru_cache(maxsize=16)
def _space_bg(w: int, h: int, seed: int, tint: tuple) -> Image.Image:
    rng = random.Random(seed)
    # vertical gradient
    top, bottom = (8, 10, 26), (16, 10, 34)
    grad = Image.linear_gradient("L").resize((w, h))
    img = Image.composite(Image.new("RGB", (w, h), bottom), Image.new("RGB", (w, h), top), grad)
    # nebula clouds
    neb = Image.new("RGB", (w, h), (0, 0, 0))
    nd = ImageDraw.Draw(neb)
    palette = [tint, (90, 40, 160), (30, 90, 170), (150, 40, 110)]
    for _ in range(7):
        cx, cy = rng.uniform(0, w), rng.uniform(0, h)
        r = rng.uniform(0.15, 0.4) * w
        col = shade(rng.choice(palette), rng.uniform(0.25, 0.5))
        nd.ellipse([cx - r, cy - r * 0.6, cx + r, cy + r * 0.6], fill=col)
    neb = neb.filter(ImageFilter.GaussianBlur(w / 12))
    img = Image.blend(img, neb, 0.55)
    # stars
    d = ImageDraw.Draw(img)
    for _ in range(int(w * h / 900)):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        b = rng.randint(90, 255)
        s = rng.choice([0, 0, 0, 0, 1, 1, 2])
        col = (b, b, min(255, b + 20))
        if s == 0:
            d.point((x, y), fill=col)
        else:
            d.ellipse([x - s / 2, y - s / 2, x + s / 2, y + s / 2], fill=col)
    # a few bright twinkles
    for _ in range(max(3, w // 160)):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        for l, a in ((7, 120), (3, 220)):
            d.line([x - l, y, x + l, y], fill=(a, a, 255))
            d.line([x, y - l, x, y + l], fill=(a, a, 255))
    return img


def space_bg(w: int, h: int, seed: int = 7, tint=(60, 40, 140)) -> Image.Image:
    """An RGBA starfield with nebula clouds (cached, so it's cheap to call)."""
    return _space_bg(w, h, seed, tuple(tint)).convert("RGBA")


def glow(img: Image.Image, box, color, radius: int = 18, strength: float = 0.9) -> None:
    """Soft coloured glow (an ellipse) blended onto img."""
    pad = radius * 3
    x0, y0, x1, y1 = (int(v) for v in box)
    layer = Image.new("RGBA", (x1 - x0 + 2 * pad, y1 - y0 + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse([pad, pad, pad + x1 - x0, pad + y1 - y0], fill=tuple(color[:3]) + (int(255 * strength),))
    layer = layer.filter(ImageFilter.GaussianBlur(radius))
    img.paste(layer, (x0 - pad, y0 - pad), layer) if img.mode != "RGBA" else img.alpha_composite(
        layer, dest=(max(0, x0 - pad), max(0, y0 - pad)),
        source=(max(0, pad - x0), max(0, pad - y0)))


def panel(img: Image.Image, box, accent=None, alpha: int = 190, radius: int = 14) -> None:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.rounded_rectangle(box, radius=radius, fill=PANEL + (alpha,),
                         outline=(accent or (70, 80, 120)) + (230,), width=2)
    img.paste(layer, (0, 0), layer)


def bar(draw: ImageDraw.ImageDraw, box, frac: float, color, back=(30, 34, 52)) -> None:
    x0, y0, x1, y1 = box
    r = (y1 - y0) // 2
    draw.rounded_rectangle(box, radius=r, fill=back)
    frac = max(0.0, min(1.0, frac))
    if frac > 0:
        xe = x0 + max(y1 - y0, (x1 - x0) * frac)
        draw.rounded_rectangle([x0, y0, xe, y1], radius=r, fill=color)
        draw.rounded_rectangle([x0 + 2, y0 + 2, xe - 2, y0 + (y1 - y0) * 0.45], radius=r,
                               fill=mix(color, (255, 255, 255), 0.35))


def hp_color(frac: float):
    if frac > 0.5:
        return (80, 220, 120)
    if frac > 0.25:
        return (240, 200, 60)
    return (240, 70, 70)


def chip(draw: ImageDraw.ImageDraw, xy, text: str, color, f) -> int:
    """A small rounded label. Returns its width."""
    x, y = xy
    w = draw.textlength(text, font=f) + 14
    h = f.size + 8
    draw.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, fill=shade(color, 0.3), outline=color, width=1)
    draw.text((x + 7, y + h / 2), text, font=f, fill=mix(color, (255, 255, 255), 0.5), anchor="lm")
    return int(w)


# ---------------------------------------------------------------- sprites
S = 4  # supersampling factor


def _p(pts, ox=0, oy=0):
    return [((x + ox) * S, (y + oy) * S) for x, y in pts]


def _r(box):
    return [v * S for v in box]


def _humanoid(d: ImageDraw.ImageDraw, armor, suit, bulk: float = 1.0, helmet=None):
    """Body facing right on a 100x100 grid. Returns head centre."""
    b = bulk
    # legs
    d.rounded_rectangle(_r([40 - 6 * b, 66, 47, 95]), radius=3 * S, fill=suit)
    d.rounded_rectangle(_r([52, 66, 59 + 6 * b, 95]), radius=3 * S, fill=shade(suit, 0.8))
    d.rounded_rectangle(_r([36 - 6 * b, 90, 48, 97]), radius=2 * S, fill=shade(armor, 0.7))
    d.rounded_rectangle(_r([51, 90, 64 + 6 * b, 97]), radius=2 * S, fill=shade(armor, 0.6))
    # back arm
    d.rounded_rectangle(_r([30 - 6 * b, 38, 38 - 2 * b, 66]), radius=4 * S, fill=shade(armor, 0.65))
    # torso
    d.polygon(_p([(36 - 8 * b, 34), (64 + 8 * b, 34), (60 + 4 * b, 70), (40 - 4 * b, 70)]), fill=armor)
    d.polygon(_p([(42, 38), (58, 38), (56, 58), (44, 58)]), fill=shade(armor, 1.2))
    d.rectangle(_r([40 - 4 * b, 64, 60 + 4 * b, 70]), fill=shade(suit, 0.7))
    # shoulder pads
    d.ellipse(_r([30 - 8 * b, 30, 44 - 2 * b, 44]), fill=shade(armor, 0.85))
    d.ellipse(_r([56 + 2 * b, 30, 70 + 8 * b, 44]), fill=shade(armor, 1.1))
    # head / helmet
    hc = (50, 22)
    d.ellipse(_r([39, 8, 61, 32]), fill=helmet or shade(armor, 0.9))
    return hc


def _visor(d, color, y=17, x0=50, x1=62):
    d.rounded_rectangle(_r([x0, y, x1, y + 6]), radius=3 * S, fill=color)
    d.rounded_rectangle(_r([x0 + 2, y + 1, x1 - 3, y + 3]), radius=1 * S, fill=mix(color, (255, 255, 255), 0.6))


def _vanguard(d, c):
    armor, suit = c, (50, 54, 70)
    _humanoid(d, armor, suit, bulk=1.5, helmet=shade(c, 0.8))
    _visor(d, (120, 240, 255), y=16, x0=48, x1=62)
    # plasma blade (behind shield edge)
    d.polygon(_p([(70, 46), (96, 8), (99, 11), (74, 50)]), fill=(140, 240, 255))
    d.polygon(_p([(72, 46), (96, 11), (97, 12), (74, 48)]), fill=(230, 255, 255))
    d.rounded_rectangle(_r([66, 44, 76, 54]), radius=2 * S, fill=(80, 80, 95))
    # big shield
    d.polygon(_p([(60, 36), (84, 40), (82, 78), (70, 90), (58, 80)]), fill=shade(c, 0.6))
    d.polygon(_p([(63, 40), (80, 43), (78, 76), (70, 85), (61, 77)]), fill=shade(c, 1.05))
    d.line(_p([(64, 52), (70, 60), (77, 52)]), fill=(140, 240, 255), width=3 * S, joint="curve")
    d.line(_p([(64, 62), (70, 70), (77, 62)]), fill=shade(c, 0.6), width=3 * S, joint="curve")


def _medic(d, c):
    armor, suit = (225, 232, 240), (60, 70, 80)
    # backpack + antenna
    d.rounded_rectangle(_r([22, 34, 36, 62]), radius=3 * S, fill=(120, 130, 140))
    d.line(_p([(26, 34), (22, 14)]), fill=(150, 160, 170), width=2 * S)
    d.ellipse(_r([19, 11, 25, 17]), fill=c)
    _humanoid(d, armor, suit, bulk=0.9, helmet=(235, 240, 245))
    _visor(d, c, y=16)
    # cross on chest
    d.rectangle(_r([47, 40, 53, 56]), fill=c)
    d.rectangle(_r([42, 45, 58, 51]), fill=c)
    # front arm holding glowing nanite orb
    d.rounded_rectangle(_r([60, 40, 76, 47]), radius=3 * S, fill=shade(armor, 0.85))
    d.ellipse(_r([74, 33, 92, 51]), fill=shade(c, 0.5))
    d.ellipse(_r([77, 36, 89, 48]), fill=c)
    d.ellipse(_r([80, 38, 85, 43]), fill=(240, 255, 245))


def _hacker(d, c):
    armor, suit = (60, 56, 80), (34, 32, 48)
    _humanoid(d, armor, suit, bulk=0.85, helmet=(40, 36, 58))
    # hood
    d.polygon(_p([(36, 26), (44, 4), (62, 6), (66, 22), (62, 34), (38, 36)]), fill=(46, 40, 70))
    d.ellipse(_r([44, 12, 64, 30]), fill=(16, 14, 26))
    d.rounded_rectangle(_r([52, 18, 63, 22]), radius=2 * S, fill=c)
    d.point([(55 * S, 20 * S)], fill=WHITE)
    # glowing circuit lines on coat
    for y in (44, 52, 60):
        d.line(_p([(40, y), (48, y), (51, y + 3)]), fill=shade(c, 0.9), width=1 * S)
    # arm + holo screen
    d.rounded_rectangle(_r([58, 42, 72, 48]), radius=3 * S, fill=armor)
    d.polygon(_p([(72, 22), (96, 16), (96, 50), (72, 50)]), fill=shade(c, 0.35), outline=c)
    for i, y in enumerate((24, 30, 36, 42)):
        d.line(_p([(76, y + 1), (76 + 14 + (i * 5) % 12, y)]), fill=mix(c, (255, 255, 255), 0.4), width=1 * S)


def _gunner(d, c):
    armor, suit = shade(c, 0.75), (44, 50, 62)
    _humanoid(d, armor, suit, bulk=1.0, helmet=shade(c, 0.6))
    _visor(d, (255, 200, 80), y=16)
    d.line(_p([(42, 12), (36, 0)]), fill=(180, 190, 200), width=1 * S)  # antenna
    # long rifle
    d.rounded_rectangle(_r([44, 44, 99, 51]), radius=2 * S, fill=(70, 76, 90))
    d.rectangle(_r([80, 45, 99, 48]), fill=(110, 118, 135))
    d.rounded_rectangle(_r([58, 36, 74, 42]), radius=2 * S, fill=(50, 54, 66))  # scope
    d.ellipse(_r([72, 36, 76, 42]), fill=c)
    d.polygon(_p([(44, 51), (52, 51), (50, 60), (44, 60)]), fill=(60, 64, 78))  # grip
    d.rectangle(_r([96, 44, 99, 51]), fill=c)  # muzzle glow
    # arms on rifle
    d.rounded_rectangle(_r([54, 42, 66, 50]), radius=3 * S, fill=shade(armor, 1.1))


def _drone(d, c):
    d.line(_p([(20, 40), (80, 40)]), fill=shade(c, 0.6), width=3 * S)
    for x in (14, 86):
        d.ellipse(_r([x - 12, 34, x + 12, 40]), fill=shade(c, 0.8))
    d.ellipse(_r([28, 30, 72, 74]), fill=shade(c, 0.7))
    d.ellipse(_r([32, 32, 68, 68]), fill=c)
    d.ellipse(_r([38, 42, 56, 60]), fill=(30, 30, 40))
    d.ellipse(_r([41, 45, 51, 55]), fill=(255, 80, 60))
    d.line(_p([(40, 74), (36, 86)]), fill=shade(c, 0.6), width=2 * S)
    d.line(_p([(60, 74), (64, 86)]), fill=shade(c, 0.6), width=2 * S)


def _bug(d, c):
    for i, x in enumerate((30, 42, 54, 66)):
        d.line(_p([(x, 64), (x - 8 - i, 92)]), fill=shade(c, 0.6), width=2 * S)
        d.line(_p([(x + 2, 60), (x + 10 + i, 86)]), fill=shade(c, 0.5), width=2 * S)
    d.ellipse(_r([40, 40, 92, 76]), fill=shade(c, 0.7))  # abdomen (behind)
    d.ellipse(_r([44, 44, 86, 70]), fill=c)
    for x in (54, 64, 74):
        d.arc(_r([x - 6, 44, x + 6, 70]), 270, 90, fill=shade(c, 0.6), width=1 * S)
    d.ellipse(_r([14, 42, 46, 70]), fill=shade(c, 0.85))  # head
    d.ellipse(_r([18, 48, 26, 56]), fill=(255, 240, 120))
    d.polygon(_p([(16, 62), (4, 58), (8, 68)]), fill=shade(c, 0.5))  # mandibles
    d.polygon(_p([(18, 66), (6, 74), (14, 72)]), fill=shade(c, 0.5))


def _pirate(d, c):
    armor, suit = (90, 70, 60), (50, 40, 40)
    _humanoid(d, armor, suit, bulk=1.1, helmet=(200, 170, 140))
    d.polygon(_p([(38, 14), (62, 12), (64, 18), (36, 20)]), fill=c)  # bandana
    d.polygon(_p([(38, 16), (28, 22), (30, 12)]), fill=shade(c, 0.8))
    d.rectangle(_r([52, 20, 60, 24]), fill=(20, 20, 20))  # eye patch
    d.ellipse(_r([45, 20, 49, 24]), fill=(255, 220, 120))
    d.rounded_rectangle(_r([56, 42, 72, 48]), radius=3 * S, fill=armor)
    d.rounded_rectangle(_r([68, 38, 88, 46]), radius=2 * S, fill=(60, 60, 70))  # blaster
    d.rectangle(_r([86, 39, 90, 44]), fill=c)
    d.line(_p([(40, 40), (60, 66)]), fill=c, width=3 * S)  # sash


def _alien(d, c):
    dark = shade(c, 0.55)
    d.line(_p([(44, 66), (34, 96)]), fill=dark, width=5 * S)
    d.line(_p([(56, 66), (64, 96)]), fill=dark, width=5 * S)
    d.polygon(_p([(30, 40), (64, 34), (62, 70), (38, 72)]), fill=shade(c, 0.8))
    for y in (44, 52, 60):
        d.line(_p([(36, y), (58, y - 2)]), fill=dark, width=1 * S)
    d.ellipse(_r([44, 6, 86, 36]), fill=c)  # long head
    d.ellipse(_r([18, 12, 56, 30]), fill=shade(c, 0.85))
    d.ellipse(_r([66, 16, 76, 24]), fill=(20, 20, 20))
    d.ellipse(_r([68, 17, 72, 21]), fill=(255, 255, 160))
    d.line(_p([(62, 40), (84, 52)]), fill=shade(c, 0.9), width=4 * S)  # arm
    for i in range(3):
        d.line(_p([(84, 52), (96, 46 + i * 6)]), fill=(240, 240, 220), width=2 * S)  # claws


def _orb(d, c):
    for r, a in ((46, 0.25), (40, 0.45)):
        d.ellipse(_r([50 - r, 50 - r, 50 + r, 50 + r]), fill=shade(c, a))
    d.ellipse(_r([18, 18, 82, 82]), fill=(50, 50, 64))
    d.ellipse(_r([22, 22, 78, 78]), fill=(80, 82, 98))
    d.ellipse(_r([32, 32, 68, 68]), fill=shade(c, 0.6))
    d.ellipse(_r([38, 38, 62, 62]), fill=c)
    d.ellipse(_r([44, 42, 52, 50]), fill=(255, 230, 230))
    d.arc(_r([6, 36, 94, 64]), 0, 360, fill=shade(c, 0.8), width=2 * S)


def _mech(d, c):
    dark = shade(c, 0.55)
    d.rectangle(_r([30, 66, 42, 96]), fill=dark)
    d.rectangle(_r([58, 66, 70, 96]), fill=dark)
    d.rectangle(_r([24, 90, 46, 98]), fill=(60, 60, 70))
    d.rectangle(_r([54, 90, 76, 98]), fill=(60, 60, 70))
    d.rounded_rectangle(_r([18, 24, 82, 70]), radius=4 * S, fill=c)
    d.rounded_rectangle(_r([24, 30, 76, 46]), radius=3 * S, fill=(40, 46, 60))
    d.rectangle(_r([28, 34, 72, 40]), fill=(255, 80, 60))
    d.rectangle(_r([2, 30, 20, 50]), fill=dark)  # cannon arms
    d.rectangle(_r([0, 46, 16, 54]), fill=(70, 70, 80))
    d.rectangle(_r([80, 30, 98, 50]), fill=dark)
    d.rectangle(_r([84, 46, 100, 54]), fill=(70, 70, 80))
    for x in (30, 44, 58):
        d.rectangle(_r([x, 54, x + 10, 62]), fill=shade(c, 0.75))


def _wraith(d, c):
    # RGBA fills replace pixels on the transparent sprite, so the cloak stays see-through
    d.polygon(_p([(50, 6), (74, 24), (80, 60), (92, 96), (70, 84), (56, 98), (44, 84), (26, 96), (22, 60), (28, 22)]),
              fill=shade(c, 0.7) + (190,))
    d.polygon(_p([(50, 12), (74, 34), (80, 60), (66, 70), (50, 62), (34, 70), (22, 60), (28, 30)]),
              fill=shade(c, 0.9) + (150,))
    d.polygon(_p([(50, 12), (68, 26), (66, 50), (34, 50), (32, 26)]), fill=(20, 18, 40, 235))
    d.ellipse(_r([38, 28, 46, 36]), fill=(255, 255, 255, 255))
    d.ellipse(_r([54, 28, 62, 36]), fill=(255, 255, 255, 255))
    d.ellipse(_r([40, 30, 44, 34]), fill=c)
    d.ellipse(_r([56, 30, 60, 34]), fill=c)


def _pilot(d, c):
    """Juno Kade: flight jacket, goggles up on her head, scarf, spanner in hand."""
    jacket, suit, skin, hair = shade(c, 0.75), (56, 52, 48), (198, 146, 110), (60, 36, 28)
    _humanoid(d, jacket, suit, bulk=0.85, helmet=skin)
    # hair (a short ponytail at the back) and goggles pushed up on the forehead
    d.chord(_r([38, 6, 62, 30]), 180, 360, fill=hair)
    d.polygon(_p([(39, 14), (32, 22), (36, 30), (41, 22)]), fill=hair)
    d.rounded_rectangle(_r([42, 9, 62, 15]), radius=3 * S, fill=(70, 60, 50))
    d.ellipse(_r([50, 8, 57, 15]), fill=(130, 220, 255))
    d.ellipse(_r([56, 8, 63, 15]), fill=(130, 220, 255))
    d.ellipse(_r([55, 18, 58, 21]), fill=(30, 24, 20))  # eye
    d.line(_p([(56, 26), (60, 26)]), fill=(120, 70, 60), width=1 * S)  # smirk
    # scarf
    d.polygon(_p([(42, 30), (60, 30), (58, 37), (44, 37)]), fill=(230, 200, 80))
    d.polygon(_p([(44, 34), (38, 50), (43, 50), (48, 36)]), fill=(210, 180, 60))
    # jacket collar and patch
    d.polygon(_p([(44, 36), (50, 46), (56, 36)]), fill=shade(jacket, 1.25))
    d.ellipse(_r([52, 48, 58, 54]), fill=(230, 200, 80))
    # front arm with spanner
    d.rounded_rectangle(_r([58, 40, 72, 47]), radius=3 * S, fill=shade(jacket, 1.1))
    d.ellipse(_r([70, 39, 77, 47]), fill=skin)
    d.rounded_rectangle(_r([73, 22, 77, 44]), radius=1 * S, fill=(170, 175, 185))
    d.ellipse(_r([69, 15, 81, 27]), fill=(170, 175, 185))
    d.rectangle(_r([73, 13, 77, 20]), fill=(0, 0, 0, 0))  # open jaw of the spanner


def _trader(d, c):
    """Kessler, the surplus dealer: big, bearded, work apron, one glowing cyber-eye."""
    coat, suit, skin, beard = (90, 84, 96), (50, 46, 56), (176, 128, 98), (150, 150, 160)
    _humanoid(d, coat, suit, bulk=1.4, helmet=skin)
    d.chord(_r([39, 6, 61, 24]), 180, 360, fill=(60, 60, 70))  # cap
    d.rectangle(_r([38, 13, 64, 16]), fill=(60, 60, 70))
    d.polygon(_p([(41, 22), (61, 22), (59, 34), (50, 38), (42, 32)]), fill=beard)  # beard
    d.ellipse(_r([53, 16, 60, 23]), fill=(40, 40, 50))
    d.ellipse(_r([54, 17, 59, 22]), fill=c)  # cyber-eye
    # apron with pockets and a tool
    d.polygon(_p([(40, 40), (60, 40), (62, 74), (38, 74)]), fill=(120, 96, 66))
    d.rectangle(_r([42, 56, 50, 64]), fill=(100, 78, 52))
    d.rectangle(_r([52, 56, 60, 64]), fill=(100, 78, 52))
    d.line(_p([(54, 50), (58, 58)]), fill=(190, 190, 200), width=2 * S)
    # arm holding a data pad
    d.rounded_rectangle(_r([58, 42, 74, 50]), radius=3 * S, fill=shade(coat, 1.1))
    d.rounded_rectangle(_r([72, 30, 90, 52]), radius=2 * S, fill=(30, 34, 46), outline=c)
    for y in (36, 41, 46):
        d.line(_p([(75, y), (86, y)]), fill=shade(c, 0.9), width=1 * S)


SHAPES = {
    "trader": _trader,
    "pilot": _pilot,
    "vanguard": _vanguard, "medic": _medic, "hacker": _hacker, "gunner": _gunner,
    "drone": _drone, "bug": _bug, "pirate": _pirate, "alien": _alien, "orb": _orb, "mech": _mech, "wraith": _wraith,
}


FACES_LEFT = {"bug"}  # drawn facing left; every other shape faces right


@lru_cache(maxsize=128)
def _sprite(shape: str, color: tuple, size: int, flip: bool) -> Image.Image:
    flip = flip != (shape in FACES_LEFT)
    img = Image.new("RGBA", (100 * S, 100 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if ":" in shape:  # a ship: "concord:3" (shape, size 1-5), see game/ship_sprites.py
        from .ship_sprites import SHIP_SHAPES
        base, size_ = shape.split(":", 1)
        SHIP_SHAPES.get(base, SHIP_SHAPES["frigate"])(d, color, int(size_))
    else:
        SHAPES.get(shape, _drone)(d, color)
    # dark outline: dilate the alpha and put it behind
    alpha = img.getchannel("A").filter(ImageFilter.MaxFilter(2 * S + 1))
    outline = Image.new("RGBA", img.size, (8, 10, 20, 255))
    outline.putalpha(alpha)
    outline.alpha_composite(img)
    out = outline.resize((size, size), Image.LANCZOS)
    return out.transpose(Image.FLIP_LEFT_RIGHT) if flip else out


def sprite(spec: dict, size: int, flip: bool = False, dead: bool = False) -> Image.Image:
    """spec: {"shape": "...", "color": [r, g, b]} from the JSON data; ships add "ship": True and "size" (1-5)."""
    shape = spec.get("shape", "drone")
    if spec.get("ship"):
        shape = f"{shape}:{spec.get('size', 1)}"
    img = _sprite(shape, tuple(spec.get("color", (180, 180, 200))), size, flip).copy()
    if dead and spec.get("ship"):  # a wreck: grey, dim, drifting at an angle
        gray = img.convert("LA").convert("RGBA")
        gray.putalpha(img.getchannel("A").point(lambda a: a * 0.4))
        return gray.rotate(-18 if not flip else 18, resample=Image.BICUBIC)
    if dead:
        gray = img.convert("LA").convert("RGBA")
        gray.putalpha(img.getchannel("A").point(lambda a: a * 0.35))
        img = gray.rotate(-75 if not flip else 75, resample=Image.BICUBIC, center=(size / 2, size * 0.9))
    return img


def paste_sprite(canvas: Image.Image, spr: Image.Image, center_bottom, shadow: bool = True, aura=None) -> None:
    x, y = center_bottom
    w, h = spr.size
    if aura:
        glow(canvas, [x - w * 0.45, y - h * 0.9, x + w * 0.45, y - h * 0.05], aura, radius=max(8, w // 8), strength=0.45)
    if shadow:
        glow(canvas, [x - w * 0.35, y - h * 0.05, x + w * 0.35, y + h * 0.05], (0, 0, 0), radius=3, strength=0.55)
    canvas.paste(spr, (int(x - w / 2), int(y - h)), spr)


def to_png(img: Image.Image):
    import io
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "PNG", optimize=True)
    buf.seek(0)
    return buf


def angle_pts(cx, cy, r, n, start=-90):
    return [(cx + r * math.cos(math.radians(start + i * 360 / n)), cy + r * math.sin(math.radians(start + i * 360 / n)))
            for i in range(n)]
