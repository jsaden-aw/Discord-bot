"""Draws the star map: every system, its gates, its security and where you are."""
import io

from PIL import ImageDraw

from .art import MUTED, WHITE, font, glow, mix, panel, shade, space_bg, to_png
from .data import FACTIONS, SYSTEMS
from .render import H, W, _title

MAP_BOX = (40, 90, 920, 520)  # where the 0-100 map coordinates are drawn


def _xy(pos) -> tuple[float, float]:
    x0, y0, x1, y1 = MAP_BOX
    return x0 + pos[0] / 100 * (x1 - x0), y0 + pos[1] / 100 * (y1 - y0)


def sec_color(sec: float) -> tuple:
    if sec >= 0.5:
        return mix((90, 200, 255), (120, 255, 160), (sec - 0.5) * 2)
    if sec > 0:
        return mix((255, 90, 70), (255, 200, 80), sec / 0.5)
    return (200, 70, 200)


def render_starmap(here: str, route: list[str] | None = None, signatures: int = 0,
                   in_wormhole: bool = False, control: dict | None = None) -> io.BytesIO:
    """control: system id -> the faction that controls it (drawn as a coloured ring)."""
    control = control or {}
    img = space_bg(W, H, seed=31, tint=(40, 50, 120))
    d = ImageDraw.Draw(img)
    _title(d, "STAR MAP  ·  THE REACH", (24, 34), size=32, anchor="lm", color=(200, 220, 255))
    d.text((26, 66), "GATE NETWORK  ·  SECURITY STATUS  ·  YOUR LOCATION", font=font(14, bold=True, display=True),
           anchor="lm", fill=(150, 180, 230))
    hop = set()
    path = [here] + (route or [])
    for a, b in zip(path, path[1:]):
        hop.add(tuple(sorted((a, b))))
    for sid, s in SYSTEMS.items():
        for g in s["gates"]:
            if sid < g:
                on = tuple(sorted((sid, g))) in hop
                d.line([_xy(s["pos"]), _xy(SYSTEMS[g]["pos"])], fill=(255, 220, 120) if on else (70, 80, 120),
                       width=5 if on else 3)
    for sid, s in SYSTEMS.items():
        x, y = _xy(s["pos"])
        col = sec_color(s["sec"])
        if sid == here:
            glow(img, [x - 40, y - 40, x + 40, y + 40], col, radius=18, strength=0.8)
            d = ImageDraw.Draw(img)
        r = 14 if sid == here else 10
        owner = control.get(sid)
        if owner:
            fc = tuple(FACTIONS[owner]["color"])
            d.ellipse([x - r - 7, y - r - 7, x + r + 7, y + r + 7], outline=fc, width=3)
        d.ellipse([x - r, y - r, x + r, y + r], fill=col if sid == here else shade(col, 0.55), outline=col, width=3)
        d.text((x, y + 26), s["name"].upper(), font=font(16, bold=True, display=True), anchor="mm",
               fill=WHITE if sid == here else mix(col, (255, 255, 255), 0.5), stroke_width=3, stroke_fill=(6, 8, 18))
        d.text((x, y + 44), f"{s['sec']:.1f}", font=font(13, bold=True), anchor="mm", fill=col,
               stroke_width=2, stroke_fill=(6, 8, 18))
        if sid == here:
            d.text((x, y - 28), "WORMHOLE ENTRANCE" if in_wormhole else "YOU ARE HERE",
                   font=font(13, bold=True, display=True), anchor="mm", fill=(255, 230, 150),
                   stroke_width=3, stroke_fill=(6, 8, 18))
        if s["wormholes"]:
            d.text((x + 16, y - 14), "◌", font=font(16, bold=True), anchor="lm", fill=(90, 230, 210))
    panel(img, [700, 16, 944, 74], accent=(90, 230, 210), alpha=200)
    panel(img, [24, 470, 300, 528], accent=(120, 130, 170), alpha=200)
    d = ImageDraw.Draw(img)
    x = 38
    for fid, f in FACTIONS.items():
        fc = tuple(f["color"])
        d.ellipse([x, 492, x + 14, 506], outline=fc, width=3)
        d.text((x + 20, 499), f["short"].upper(), font=font(13, bold=True), anchor="lm", fill=fc)
        x += 30 + d.textlength(f["short"].upper(), font=font(13, bold=True)) + 10
    d.text((38, 480), "RING = WHO CONTROLS THE SYSTEM", font=font(11, bold=True), anchor="lm", fill=MUTED)
    d.text((714, 34), "◌ WORMHOLES POSSIBLE", font=font(13, bold=True), anchor="lm", fill=(90, 230, 210))
    d.text((714, 56), f"{signatures} SIGNATURE{'S' if signatures != 1 else ''} HERE", font=font(13, bold=True),
           anchor="lm", fill=MUTED if not signatures else (255, 230, 150))
    return to_png(img)
