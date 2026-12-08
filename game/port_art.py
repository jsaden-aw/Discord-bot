"""Draws Port Calder (home), other stations, wormhole space, and the story pages."""
import io
import math
import random
from functools import lru_cache

from PIL import Image, ImageDraw

from .art import (MUTED, WHITE, bar, chip, fit, font, glow, mix, panel, paste_sprite, plain, shade, space_bg,
                  sprite, to_png)
from .render import H, W, _color, _title

PILOT_SPRITE = {"shape": "pilot", "color": [200, 110, 60]}
HORIZON = 330


def _sky(d: ImageDraw.ImageDraw, rng: random.Random):
    top, mid, low = (16, 12, 44), (96, 48, 100), (236, 128, 72)
    for y in range(HORIZON):
        t = y / HORIZON
        col = mix(top, mid, t / 0.6) if t < 0.6 else mix(mid, low, (t - 0.6) / 0.4)
        d.line([(0, y), (W, y)], fill=col)
    for _ in range(160):  # stars fade out toward the horizon
        x, y = rng.uniform(0, W), rng.uniform(0, HORIZON * 0.6)
        b = int(rng.randint(120, 255) * (1 - y / (HORIZON * 0.6)))
        d.point((x, y), fill=(b, b, min(255, b + 30)))


def _planet(img: Image.Image):
    glow(img, [450, 20, 670, 200], (255, 140, 160), radius=30, strength=0.35)
    d = ImageDraw.Draw(img)
    box = [480, 40, 640, 200]
    disc = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dd = ImageDraw.Draw(disc)
    dd.rectangle(box, fill=(170, 92, 120))
    for y0, col in ((70, (190, 110, 130)), (108, (150, 76, 108)), (150, (186, 104, 124))):
        dd.rectangle([box[0], y0, box[2], y0 + 14], fill=col)
    dd.ellipse([512, 30, 690, 206], fill=(40, 20, 60))  # night side
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).ellipse(box, fill=255)
    img.paste(disc, (0, 0), mask)
    d = ImageDraw.Draw(img)
    d.arc([420, 100, 700, 145], 160, 380, fill=(250, 210, 200), width=3)
    # a small crescent moon
    d.ellipse([150, 60, 186, 96], fill=(230, 222, 236))
    d.ellipse([158, 56, 196, 94], fill=mix((16, 12, 44), (96, 48, 100), 0.2))


def _buildings(img: Image.Image, rng: random.Random):
    d = ImageDraw.Draw(img)
    # far mesas
    pts = [(0, HORIZON)]
    x = 0.0
    while x < W:
        x += rng.uniform(40, 110)
        pts.append((x, HORIZON - rng.uniform(10, 55)))
    pts += [(W, HORIZON), (W, HORIZON + 5), (0, HORIZON + 5)]
    d.polygon(pts, fill=(104, 56, 70))
    glow(img, [-100, HORIZON - 40, W + 100, HORIZON + 30], (255, 150, 90), radius=24, strength=0.35)
    d = ImageDraw.Draw(img)
    # ground
    for y in range(HORIZON, H):
        d.line([(0, y), (W, y)], fill=mix((84, 52, 52), (34, 24, 32), (y - HORIZON) / (H - HORIZON)))
    # control tower
    d.polygon([(96, HORIZON + 20), (136, HORIZON + 20), (128, 170), (104, 170)], fill=(58, 54, 70))
    d.rounded_rectangle([80, 140, 152, 176], radius=6, fill=(70, 66, 86))
    for wx in range(86, 146, 12):
        d.rectangle([wx, 150, wx + 7, 162], fill=(255, 210, 130))
    d.line([(116, 140), (116, 112)], fill=(90, 90, 110), width=3)
    glow(img, [104, 98, 128, 122], (255, 60, 60), radius=8, strength=0.9)
    d = ImageDraw.Draw(img)
    d.ellipse([111, 105, 121, 115], fill=(255, 90, 90))
    # Kessler's Surplus shop, with a neon sign
    d.rectangle([170, 262, 300, HORIZON + 30], fill=(62, 50, 66))
    d.polygon([(164, 262), (306, 262), (290, 246), (180, 246)], fill=(80, 64, 84))
    for wx in (182, 214, 246):
        d.rectangle([wx, 290, wx + 20, 306], fill=(255, 190, 120))
    d.rectangle([272, 296, 292, HORIZON + 30], fill=(40, 30, 44))
    glow(img, [186, 220, 286, 252], (255, 80, 200), radius=10, strength=0.7)
    d = ImageDraw.Draw(img)
    d.text((236, 234), "SURPLUS", font=font(18, bold=True, display=True), anchor="mm", fill=(255, 150, 230))
    # hangars
    for cx, w, col in ((900, 160, (64, 58, 74)), (780, 200, (74, 66, 82))):
        d.chord([cx - w / 2, HORIZON - 70, cx + w / 2, HORIZON + 70], 180, 360, fill=col)
        d.rectangle([cx - w / 2, HORIZON, cx + w / 2, HORIZON + 36], fill=col)
        d.rectangle([cx - w / 4, HORIZON - 30, cx + w / 4, HORIZON + 36], fill=(255, 170, 90))
        for i in range(5):
            yy = HORIZON - 30 + i * 13
            d.line([(cx - w / 4, yy), (cx + w / 4, yy)], fill=(200, 120, 70), width=2)


def _pad_and_ship(img: Image.Image):
    d = ImageDraw.Draw(img)
    d.ellipse([250, 420, 730, 500], fill=(52, 50, 62), outline=(90, 88, 104), width=3)
    d.ellipse([310, 432, 670, 488], outline=(240, 200, 80), width=2)
    for i in range(16):
        a = math.radians(i * 360 / 16)
        lx, ly = 490 + 238 * math.cos(a), 460 + 39 * math.sin(a)
        glow(img, [lx - 5, ly - 5, lx + 5, ly + 5], (255, 200, 90), radius=4, strength=0.8)
    d = ImageDraw.Draw(img)
    d.text((490, 474), "7", font=font(26, bold=True, display=True), anchor="mm", fill=(240, 200, 80))
    # the Rustwing: a patched-up salvage runner
    hull, dark = (150, 140, 124), (100, 92, 84)
    d.line([(420, 436), (410, 462)], fill=(70, 70, 80), width=5)
    d.line([(560, 436), (572, 462)], fill=(70, 70, 80), width=5)
    d.polygon([(380, 362), (330, 318), (362, 316), (432, 358)], fill=dark)  # tail fin
    d.polygon([(330, 398), (380, 360), (560, 352), (650, 378), (676, 400), (600, 438), (380, 440)], fill=hull)
    d.polygon([(380, 360), (560, 352), (600, 366), (400, 374)], fill=shade(hull, 1.15))
    d.polygon([(330, 398), (380, 440), (600, 438), (676, 400), (600, 420), (390, 422)], fill=dark)
    for box, col in (([430, 376, 470, 396], (170, 120, 80)), ([500, 384, 540, 404], (120, 112, 100)),
                     ([560, 372, 590, 392], (176, 106, 70))):
        d.rectangle(box, fill=col, outline=shade(col, 0.7))
    d.polygon([(610, 372), (652, 380), (668, 398), (620, 394)], fill=(130, 220, 255))
    d.polygon([(616, 376), (640, 380), (630, 386)], fill=(220, 250, 255))
    glow(img, [300, 384, 344, 416], (255, 150, 70), radius=10, strength=0.9)
    d = ImageDraw.Draw(img)
    d.ellipse([318, 390, 338, 410], fill=(255, 220, 160))
    d.text((480, 412), "RUSTWING", font=font(13, bold=True, display=True), anchor="mm", fill=(60, 50, 44))


def _props(img: Image.Image):
    d = ImageDraw.Draw(img)
    # job board
    d.line([(64, 470), (64, 420)], fill=(60, 60, 74), width=4)
    d.line([(140, 470), (140, 420)], fill=(60, 60, 74), width=4)
    d.rounded_rectangle([46, 372, 158, 430], radius=6, fill=(26, 34, 48), outline=(110, 200, 255), width=2)
    for i, w in enumerate((70, 54, 80, 46)):
        d.rectangle([58, 384 + i * 11, 58 + w, 389 + i * 11], fill=(110, 200, 255) if i == 0 else (90, 120, 150))
    # cargo crates
    for x0, y0, s in ((800, 470, 46), (846, 480, 36), (812, 432, 38)):
        d.rectangle([x0, y0, x0 + s, y0 + s], fill=(120, 84, 56), outline=(70, 48, 34), width=2)
        d.line([(x0, y0), (x0 + s, y0 + s)], fill=(90, 62, 42), width=2)


@lru_cache(maxsize=1)
def _scene() -> Image.Image:
    """Port Calder at dusk. Drawn once, then copied for each screen."""
    rng = random.Random(42)
    img = Image.new("RGBA", (W, H))
    _sky(ImageDraw.Draw(img), rng)
    _planet(img)
    _buildings(img, rng)
    _pad_and_ship(img)
    _props(img)
    return img


def _port_title(d: ImageDraw.ImageDraw, sub: str = "TESHRA  ·  0.9 HIGHSEC  ·  CALDER INDUSTRIAL GUILD"):
    _title(d, "PORT CALDER", (28, 40), size=40, anchor="lm", color=(255, 226, 190))
    d.text((30, 76), sub, font=font(15, bold=True, display=True),
           anchor="lm", fill=(255, 190, 150), stroke_width=2, stroke_fill=(20, 10, 30))


def _tag(d: ImageDraw.ImageDraw, xy, text: str, col):
    f = font(14, bold=True, display=True)
    w = d.textlength(text, font=f)
    x, y = xy
    d.rounded_rectangle([x - w / 2 - 9, y - 12, x + w / 2 + 9, y + 12], radius=12, fill=(12, 14, 28),
                        outline=col, width=2)
    d.text((x, y), text, font=f, anchor="mm", fill=col)


def _status(img: Image.Image, c, xp_needed: int):
    """Your name, class, training progress and wallet, top right."""
    info = c.class_info
    col = _color(info["sprite"])
    panel(img, [672, 16, 944, 140], accent=col, alpha=215)
    d = ImageDraw.Draw(img)
    f = font(24, bold=True, display=True)
    d.text((688, 40), fit(d, (plain(c.name) or c.name).upper(), f, 240), font=f, anchor="lm", fill=WHITE)
    role = c.title.upper() if c.title != info["name"] else f"{info['name'].upper()}  ·  {info['role'].upper()}"
    d.text((688, 66), role, font=font(14, bold=True, display=True), anchor="lm", fill=col)
    d.text((688, 88), "SP", font=font(13, bold=True), anchor="lm", fill=MUTED)
    bar(d, [714, 82, 854, 94], c.xp / xp_needed, (130, 120, 255))
    d.text((928, 88), f"{c.xp}/{xp_needed}", font=font(13, bold=True), anchor="rm", fill=WHITE)
    x = 688
    chips = [(f"LV {c.level}", col), (f"{c.gold:,} CR", (120, 220, 255)), (f"{c.ap} LP", (255, 210, 90))]
    if c.sp:
        chips.append((f"{c.sp} SP", (255, 120, 120) if c.at_risk() else (190, 160, 255)))
    for text, ccol in chips:
        x += chip(d, (x, 104), text, ccol, font(13, bold=True)) + 6


def render_spaceport(c, xp_needed: int) -> io.BytesIO:
    """Port Calder: you next to the Rustwing on Pad 7 (with Juno, until her last run), your status top right."""
    img = _scene().copy()
    info = c.class_info
    col = _color(info["sprite"])
    paste_sprite(img, sprite(info["sprite"], 150), (300, 508), aura=col)
    juno = not c.flags.get("rustwing")
    if juno:
        paste_sprite(img, sprite(PILOT_SPRITE, 128, flip=True), (690, 502))
    d = ImageDraw.Draw(img)
    _port_title(d)
    _tag(d, (102, 352), "MERC CONTRACTS", (110, 200, 255))
    _tag(d, (116, 128), "INDUSTRIAL GUILD", (150, 180, 230))
    _tag(d, (490, 330), "PAD 7 · THE RUSTWING" if juno else "PAD 7 · YOUR SHIP", (255, 200, 110))
    _tag(d, (780, 230), "HALCYON CLONING BAY", (200, 150, 255))
    _tag(d, (236, 206), "OUTFITTER", (255, 170, 90))
    if juno:
        _tag(d, (690, 524), "CAPT. JUNO KADE", (230, 200, 80))
    _status(img, c, xp_needed)
    return to_png(img)


@lru_cache(maxsize=16)
def _station_scene(system_id: str, color: tuple, wormhole: bool, view: str = "station") -> Image.Image:
    """Any other station (or wormhole space): stars, a planet and the station's silhouette in its colour.

    view: what's in front of you in space: station, gate, belt, combat, relic, signature or open."""
    rng = random.Random(system_id)
    img = space_bg(W, H, seed=sum(map(ord, system_id)), tint=shade(color, 0.45))
    d = ImageDraw.Draw(img)
    if wormhole:  # a swirling hole and old, dead structures
        for i in range(14, 0, -1):
            r = 30 + i * 16
            glow(img, [620 - r, 250 - r, 620 + r, 250 + r], mix(color, (20, 10, 60), i / 14), radius=20,
                 strength=0.07)
        d = ImageDraw.Draw(img)
        d.ellipse([570, 200, 670, 300], fill=(4, 6, 12))
        for k in range(5):
            x = 120 + k * 90 + rng.randint(-20, 20)
            hgt = rng.randint(90, 220)
            d.polygon([(x, 540), (x + 30, 540 - hgt), (x + 60, 540)], fill=(18, 26, 34), outline=shade(color, 0.6))
            glow(img, [x + 22, 532 - hgt, x + 38, 548 - hgt], color, radius=6, strength=0.8)
            d = ImageDraw.Draw(img)
        return img
    # planet
    px, py, pr = rng.randint(120, 300), rng.randint(330, 430), rng.randint(130, 190)
    glow(img, [px - pr - 30, py - pr - 30, px + pr + 30, py + pr + 30], color, radius=40, strength=0.25)
    d = ImageDraw.Draw(img)
    d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=shade(color, 0.45))
    off = pr * 0.6
    d.ellipse([px - pr + off, py - pr - 10, px + pr + off, py + pr - 10], fill=(8, 10, 20))
    if view != "station":
        _space_view(img, rng, color, view)
        return img
    # station: a hub ring with spokes and docking arms
    cx, cy = 640, 300
    for r, w in ((150, 10), (110, 6)):
        d.ellipse([cx - r, cy - r * 0.38, cx + r, cy + r * 0.38], outline=(90, 96, 120), width=w)
    d.rectangle([cx - 18, cy - 160, cx + 18, cy + 140], fill=(70, 76, 96))
    d.rectangle([cx - 46, cy - 40, cx + 46, cy + 40], fill=(96, 102, 124))
    for a in range(0, 360, 45):
        x2 = cx + 150 * math.cos(math.radians(a))
        y2 = cy + 57 * math.sin(math.radians(a))
        d.line([(cx, cy), (x2, y2)], fill=(80, 86, 108), width=4)
    for i in range(8):
        y = cy - 140 + i * 36
        d.rectangle([cx - 10, y, cx + 10, y + 8], fill=mix(color, (255, 255, 255), 0.4))
    glow(img, [cx - 60, cy - 60, cx + 60, cy + 60], color, radius=20, strength=0.4)
    d = ImageDraw.Draw(img)
    for _ in range(4):  # ships coming and going
        x, y = rng.randint(420, 900), rng.randint(140, 470)
        d.polygon([(x, y), (x + 22, y + 5), (x, y + 10)], fill=(170, 176, 200))
        glow(img, [x - 10, y, x + 2, y + 10], (140, 200, 255), radius=4, strength=0.7)
        d = ImageDraw.Draw(img)
    return img


def _space_view(img: Image.Image, rng: random.Random, color: tuple, view: str):
    """Undocked: draw the gate, belt, wreckage or anomaly you're sitting at."""
    d = ImageDraw.Draw(img)
    cx, cy = 620, 290
    if view == "gate":
        glow(img, [cx - 130, cy - 130, cx + 130, cy + 130], (120, 200, 255), radius=40, strength=0.35)
        d = ImageDraw.Draw(img)
        d.ellipse([cx - 120, cy - 120, cx + 120, cy + 120], outline=(110, 118, 140), width=18)
        d.ellipse([cx - 92, cy - 92, cx + 92, cy + 92], outline=(160, 220, 255), width=3)
        for a in range(0, 360, 60):
            x = cx + 120 * math.cos(math.radians(a))
            y = cy + 120 * math.sin(math.radians(a))
            d.rectangle([x - 12, y - 12, x + 12, y + 12], fill=(84, 90, 112))
            glow(img, [x - 6, y - 6, x + 6, y + 6], (160, 220, 255), radius=5, strength=0.9)
            d = ImageDraw.Draw(img)
    elif view in ("belt", "ore"):
        rock = (110, 96, 84) if view == "belt" else (150, 120, 200)
        for _ in range(26):
            x, y, r = rng.randint(380, 900), rng.randint(170, 480), rng.randint(8, 46)
            pts = [(x + r * math.cos(t) * rng.uniform(0.7, 1.1), y + r * math.sin(t) * rng.uniform(0.6, 1.0))
                   for t in [k * math.pi / 4 for k in range(8)]]
            d.polygon(pts, fill=shade(rock, rng.uniform(0.5, 1.0)), outline=shade(rock, 0.4))
            if view == "ore" and rng.random() < 0.4:
                glow(img, [x - 6, y - 6, x + 6, y + 6], (210, 160, 255), radius=6, strength=0.8)
                d = ImageDraw.Draw(img)
    elif view == "combat":
        glow(img, [cx - 150, cy - 90, cx + 150, cy + 90], (255, 90, 60), radius=50, strength=0.3)
        d = ImageDraw.Draw(img)
        for _ in range(14):
            x, y = rng.randint(420, 900), rng.randint(140, 460)
            w, h = rng.randint(14, 60), rng.randint(6, 20)
            d.polygon([(x, y), (x + w, y + rng.randint(-8, 8)), (x + w - 6, y + h), (x - 4, y + h - 3)],
                      fill=(54, 50, 58), outline=(120, 70, 60))
        for _ in range(6):
            x, y = rng.randint(420, 900), rng.randint(140, 460)
            glow(img, [x - 10, y - 10, x + 10, y + 10], (255, 160, 80), radius=10, strength=0.9)
    elif view == "relic":
        d.polygon([(cx - 70, cy + 80), (cx - 30, cy - 110), (cx + 50, cy - 90), (cx + 80, cy + 70)],
                  fill=(40, 44, 56), outline=(110, 200, 190), width=3)
        for i in range(5):
            y = cy - 80 + i * 32
            glow(img, [cx - 10, y - 4, cx + 10, y + 4], (110, 230, 210), radius=6, strength=0.7)
    elif view == "signature":
        for i in range(10, 0, -1):
            r = 20 + i * 12
            glow(img, [cx - r, cy - r, cx + r, cy + r], mix((90, 230, 210), (40, 10, 80), i / 10), radius=16,
                 strength=0.08)
        d = ImageDraw.Draw(img)
        d.ellipse([cx - 40, cy - 40, cx + 40, cy + 40], fill=(4, 6, 12))


def render_station(c, xp_needed: int, title: str, sub: str, color: tuple, scene: str,
                   wormhole: bool = False, tag: tuple[str, tuple] | None = None, view: str = "station") -> io.BytesIO:
    """A station you're docked at, or open space (a system or wormhole) when you're undocked.

    title/sub: the big name and the line under it. scene: seeds the backdrop. tag: an optional (text, colour)
    badge, e.g. the faction that owns the station."""
    color = tuple(color)
    img = _station_scene(scene, color, wormhole, view).copy()
    d = ImageDraw.Draw(img)
    _title(d, title.upper(), (28, 40), size=36 if len(title) < 22 else 28, anchor="lm",
           color=mix(color, (255, 255, 255), 0.6))
    d.text((30, 74), sub.upper(), font=font(15, bold=True, display=True), anchor="lm", fill=color,
           stroke_width=2, stroke_fill=(6, 8, 18))
    if tag:
        text, tcol = tag
        _tag(d, (30 + d.textlength(text.upper(), font=font(14, bold=True, display=True)) / 2 + 14, 104), text.upper(), tuple(tcol))
    info = c.class_info
    paste_sprite(img, sprite(info["sprite"], 150), (860, 520), aura=_color(info["sprite"]))
    _status(img, c, xp_needed)
    return to_png(img)


def render_story(title: str, page: int, pages: int, juno: bool = True) -> io.BytesIO:
    """One page of a story: the port, darkened, with a big title. The words go in the message text."""
    img = _scene().copy()
    img.alpha_composite(Image.new("RGBA", img.size, (8, 6, 20, 130)))
    if juno:
        paste_sprite(img, sprite(PILOT_SPRITE, 240, flip=True), (740, 520), aura=(255, 180, 90))
    d = ImageDraw.Draw(img)
    _port_title(d)
    cx = 360 if juno else W / 2
    glow(img, [cx - 300, 210, cx + 300, 290], (255, 140, 80), radius=30, strength=0.3)
    d = ImageDraw.Draw(img)
    _title(d, title, (cx, 250), size=48 if len(title) < 16 else 38, color=(255, 236, 210))
    for i in range(pages):
        x = W / 2 - (pages - 1) * 14 + i * 28
        d.ellipse([x - 7, 503, x + 7, 517], fill=(255, 200, 110) if i == page else (80, 70, 90),
                  outline=(20, 14, 30), width=2)
    return to_png(img)


def render_pilot(c) -> io.BytesIO:
    """Talking to Juno by the Rustwing (or, after her last run, to the ship's AI)."""
    img = _scene().copy()
    img.alpha_composite(Image.new("RGBA", img.size, (8, 6, 20, 90)))
    info = c.class_info
    paste_sprite(img, sprite(info["sprite"], 220), (230, 530), aura=_color(info["sprite"]))
    d = ImageDraw.Draw(img)
    if c.flags.get("rustwing"):
        glow(img, [640, 260, 800, 420], (120, 220, 255), radius=30, strength=0.6)
        d = ImageDraw.Draw(img)
        d.ellipse([690, 310, 750, 370], fill=(160, 235, 255))
        d.ellipse([706, 326, 734, 354], fill=(240, 252, 255))
        _port_title(d)
        _tag(d, (720, 440), "WREN · SHIP AI", (120, 220, 255))
    else:
        paste_sprite(img, sprite(PILOT_SPRITE, 260, flip=True), (720, 530), aura=(255, 180, 90))
        d = ImageDraw.Draw(img)
        _port_title(d)
        _tag(d, (720, 524), "CAPT. JUNO KADE", (230, 200, 80))
    return to_png(img)
