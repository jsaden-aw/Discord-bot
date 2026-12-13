"""Draws the guild job board (multi-stage fights that pay skill points, SP)."""
import io

from PIL import Image, ImageDraw

from .art import MUTED, WHITE, chip, fit, font, glow, panel, to_png
from .data import CONTRACTS
from .port_art import _scene
from .render import _title


def render_contracts(c, selected: str | None = None, ids: list[str] | None = None,
                     office: str = "CALDER INDUSTRIAL GUILD") -> io.BytesIO:
    img = _scene().copy()
    img.alpha_composite(Image.new("RGBA", img.size, (6, 8, 22, 175)))
    d = ImageDraw.Draw(img)
    _title(d, "GUILD JOBS", (24, 34), size=34, anchor="lm", color=(200, 220, 255))
    d.text((26, 66), f"{office}  ·  PAID IN SKILL POINTS (SP)", font=font(14, bold=True, display=True),
           anchor="lm", fill=(150, 180, 230))
    d.text((940, 34), f"LV {c.level}  ·  {c.ap} LP", font=font(20, bold=True, display=True), anchor="rm",
           fill=(255, 210, 90))
    ids = list(CONTRACTS) if ids is None else ids
    step = min(84, 360 // max(1, len(ids)))
    h = step - 8
    y = 88
    for cid in ids:
        con = CONTRACTS[cid]
        col = tuple(con["color"])
        locked = False  # level never locks a job (cogs.contracts.under_level warns instead)
        hard = c.level + 2 < con["min_level"]
        on = cid == selected
        box = [24, y, 936, y + h]
        if on:
            glow(img, box, col, radius=10, strength=0.35)
        panel(img, box, accent=col if on else (60, 70, 100), alpha=230 if on else 195, radius=10)
        d = ImageDraw.Draw(img)
        d.text((44, y + h * 0.32), con["name"].upper(), font=font(22 if h > 70 else 19, bold=True, display=True),
               anchor="lm",
               fill=MUTED if locked else WHITE)
        # stage track: one dot per fight, the last one marked as the boss
        n = len(con["stages"])
        for i in range(n):
            x = 50 + i * 26
            boss = i == n - 1
            r = 9 if boss else 7
            dy = y + h * 0.72
            d.ellipse([x - r, dy - r, x + r, dy + r], fill=col if not locked else (70, 74, 90),
                      outline=(255, 230, 150) if boss and not locked else None, width=2)
            if i < n - 1:
                d.line([(x + r, dy), (x + 26 - 7, dy)], fill=(90, 96, 120), width=2)
        tail = "STORY MISSION · " if con.get("story") else ""
        d.text((50 + n * 26, y + h * 0.72), f"{tail}{n} FIGHTS · LAST ONE IS AN ELITE", font=font(13, bold=True),
               anchor="lm", fill=(255, 200, 120) if con.get("story") else MUTED)
        x = 916
        from .combat import guild_sp  # imported here: combat imports a lot
        tags = [(f"~{guild_sp(cid, 1, max(c.level, con['min_level'])):,} SP", (190, 160, 255))]
        tags.insert(0, (f"LV {con['min_level']}+" + (" · PARTY" if hard else ""),
                        (230, 110, 110) if hard else (150, 200, 255)))
        for text, tcol in reversed(tags):
            w = d.textlength(text, font=font(15, bold=True)) + 14
            x -= w
            chip(d, (x, y + h * 0.18 - 2), text, tcol, font(15, bold=True))
            x -= 8
        if locked:
            d.text((916, y + h * 0.72), "LOCKED", font=font(14, bold=True, display=True), anchor="rm", fill=(230, 110, 110))
        y += step
    panel(img, [24, y + 4, 936, 528], accent=(150, 180, 230), alpha=220)
    d = ImageDraw.Draw(img)
    mid = (y + 4 + 528) / 2
    if selected:
        con = CONTRACTS[selected]
        d.text((44, mid - 14), "  >  ".join(con["stages"]).upper(), font=font(14, bold=True, display=True),
               anchor="lm", fill=tuple(con["color"]))
        d.text((44, mid + 14), fit(d, con["description"], font(17), 870), font=font(17), anchor="lm", fill=WHITE)
    else:
        d.text((44, mid - 14), "GUILD CLERK", font=font(14, bold=True, display=True), anchor="lm",
               fill=(150, 180, 230))
        d.text((44, mid + 14), "\"Hull integrity doesn't regenerate between engagements. Buy supplies before you sign.\"",
               font=font(17), anchor="lm", fill=WHITE)
    return to_png(img)
