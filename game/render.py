"""Draws every game screen as a PNG: title, class select, character card, squad lobby, battle and skill grid.

Each render_* function returns a BytesIO ready for discord.File.
"""
import io
import math
from functools import lru_cache

from PIL import Image, ImageDraw

from .art import (MUTED, PCT_STATS, STAT_LABELS, WHITE, bar, chip, fit, font, glow, hp_color, mix, panel, paste_sprite,
                  plain, shade, space_bg, sprite, to_png)
from .data import ABILITIES, CLASSES, STARTER_CLASSES, STATUSES
from .skilltree import TREE

W, H = 960, 540
TITLE = "NEBULIZER"
STAT_REF = {"hp": 4400, "str": 300, "mag": 300, "def": 300, "spd": 15}  # a "full" bar for stat displays


def _color(spec) -> tuple:
    return tuple(spec.get("color", (180, 180, 200)))


def _title(d: ImageDraw.ImageDraw, text: str, xy, size=30, color=WHITE, anchor="mm"):
    d.text(xy, text, font=font(size, bold=True, display=True), anchor=anchor, fill=color,
           stroke_width=3, stroke_fill=(5, 6, 14))


# ---------------------------------------------------------------- title / welcome
def render_title(subtitle: str = "A SPACE RPG FOR DISCORD") -> io.BytesIO:
    img = space_bg(W, H, seed=11, tint=(70, 50, 170))
    d = ImageDraw.Draw(img)
    # planet
    glow(img, [620, 40, 1000, 420], (90, 120, 255), radius=40, strength=0.35)
    d.ellipse([660, 80, 960, 380], fill=(36, 40, 90))
    d.ellipse([690, 95, 975, 380], fill=(28, 30, 66))
    d.arc([600, 190, 1020, 270], 160, 380, fill=(140, 160, 255), width=3)
    glow(img, [180, 40, 780, 170], (120, 80, 255), radius=30, strength=0.5)
    _title(d, TITLE, (W / 2, 100), size=78, color=(235, 240, 255))
    d.text((W / 2, 160), subtitle, font=font(22, display=True), anchor="mm", fill=(170, 180, 255))
    for i, (cid, c) in enumerate(STARTER_CLASSES.items()):
        x = 150 + i * 220
        paste_sprite(img, sprite(c["sprite"], 220), (x, 470), aura=_color(c["sprite"]))
        d.text((x, 495), c["name"].upper(), font=font(20, bold=True, display=True), anchor="mm", fill=WHITE)
        d.text((x, 518), c["role"], font=font(15), anchor="mm", fill=_color(c["sprite"]))
    return to_png(img)


# ---------------------------------------------------------------- class select
def render_class_select(selected: str | None = None) -> io.BytesIO:
    img = space_bg(W, H, seed=5, tint=(40, 60, 150))
    d = ImageDraw.Draw(img)
    _title(d, "CHOOSE YOUR CLASS", (W / 2, 34), size=34)
    cw, gap, x0, y0, y1 = 210, 20, 30, 64, 432
    for i, (cid, c) in enumerate(STARTER_CLASSES.items()):
        col = _color(c["sprite"])
        x = x0 + i * (cw + gap)
        on = cid == selected
        if on:
            glow(img, [x - 10, y0 - 10, x + cw + 10, y1 + 10], col, radius=16, strength=0.6)
        panel(img, [x, y0, x + cw, y1], accent=col if on else (60, 70, 105), alpha=215 if on else 170)
        d = ImageDraw.Draw(img)
        paste_sprite(img, sprite(c["sprite"], 170 if on else 150), (x + cw / 2, y0 + 190), aura=col if on else None)
        d = ImageDraw.Draw(img)
        d.text((x + cw / 2, y0 + 212), c["name"].upper(), font=font(24, bold=True, display=True), anchor="mm",
               fill=WHITE if on or not selected else MUTED)
        d.text((x + cw / 2, y0 + 238), c["role"], font=font(15, bold=True), anchor="mm", fill=col)
        sy = y0 + 260
        for k in ("hp", "str", "mag", "def", "spd"):
            v = c["base"][k]
            d.text((x + 14, sy), STAT_LABELS[k], font=font(13, bold=True), anchor="lm", fill=MUTED)
            ref = 1800 if k == "hp" else 100 if k != "spd" else 10
            bar(d, [x + 58, sy - 5, x + cw - 40, sy + 5], v / ref, col if on else shade(col, 0.6))
            d.text((x + cw - 14, sy), str(v), font=font(13, bold=True), anchor="rm", fill=WHITE)
            sy += 25
        if selected and not on:  # dim the others
            veil = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(veil).rounded_rectangle([x, y0, x + cw, y1], radius=14, fill=(4, 6, 14, 110))
            img.alpha_composite(veil)
    d = ImageDraw.Draw(img)
    panel(img, [30, 446, 930, 526], accent=_color(CLASSES[selected]["sprite"]) if selected else None)
    d = ImageDraw.Draw(img)
    if selected:
        c = CLASSES[selected]
        ks = TREE.nodes[c["keystone"]]
        d.text((50, 470), fit(d, c["description"], font(18), 860), font=font(18), anchor="lm", fill=WHITE)
        d.text((50, 502), fit(d, f"License: {ks['short']}  ·  "
                                 + " + ".join(ABILITIES[a]["name"] for a in ks["abilities"]) + f"  ·  {ks['desc']}",
                              font(16, bold=True), 860),
               font=font(16, bold=True), anchor="lm", fill=_color(c["sprite"]))
    else:
        d.text((W / 2, 486), "Press a class button below to inspect it", font=font(20), anchor="mm", fill=MUTED)
    return to_png(img)


# ---------------------------------------------------------------- character card
def render_card(c, xp_needed: int) -> io.BytesIO:
    info = c.class_info
    col = _color(info["sprite"])
    img = space_bg(W, H, seed=sum(map(ord, c.cls)), tint=shade(col, 0.7))
    d = ImageDraw.Draw(img)
    # hero on a glowing launch pad
    glow(img, [80, 420, 360, 500], col, radius=20, strength=0.7)
    d = ImageDraw.Draw(img)
    d.ellipse([90, 440, 350, 492], fill=(20, 24, 40), outline=col, width=3)
    d.ellipse([120, 450, 320, 482], outline=shade(col, 0.6), width=2)
    paste_sprite(img, sprite(info["sprite"], 340), (220, 470), shadow=False, aura=col)

    panel(img, [400, 28, 932, 512], accent=col)
    d = ImageDraw.Draw(img)
    d.text((428, 70), fit(d, (plain(c.name) or c.name).upper(), font(42, bold=True, display=True), 480),
           font=font(42, bold=True, display=True), anchor="lm", fill=WHITE)
    line = (f"LV {c.level}  ·  {c.title.upper()}  ·  " + " + ".join(CLASSES[k]["name"].upper() for k in c.licenses)
            if c.title != info["name"] else f"LV {c.level}  ·  {info['name'].upper()}  ·  {info['role'].upper()}")
    d.text((430, 110), fit(d, line, font(18, bold=True, display=True), 490),
           font=font(18, bold=True, display=True), anchor="lm", fill=col)

    d.text((430, 146), "SP", font=font(15, bold=True), anchor="lm", fill=MUTED)
    bar(d, [470, 139, 820, 153], c.xp / xp_needed, (130, 120, 255))
    d.text((904, 146), f"{c.xp}/{xp_needed}", font=font(15, bold=True), anchor="rm", fill=WHITE)

    s = c.stats()
    y = 190
    for k in ("hp", "str", "mag", "def", "spd"):
        d.text((430, y), STAT_LABELS[k], font=font(17, bold=True, display=True), anchor="lm", fill=MUTED)
        bar(d, [496, y - 7, 616, y + 7], s[k] / STAT_REF[k], col if k != "hp" else (80, 220, 120))
        d.text((680, y), str(s[k]), font=font(19, bold=True, display=True), anchor="rm", fill=WHITE)
        y += 38
    y = 190
    for k in PCT_STATS:
        d.text((712, y), STAT_LABELS[k], font=font(17, bold=True, display=True), anchor="lm", fill=MUTED)
        d.text((904, y), f"{s[k]}%", font=font(19, bold=True, display=True), anchor="rm", fill=WHITE)
        y += 38

    y = 386
    x = 430
    for text, ccol in ((f"{c.sp:,} SP", (190, 160, 255)), (f"{c.ap:,} LP", (255, 210, 90)),
                       (f"{c.gold:,} CR", (120, 220, 255)),
                       (f"BOARD {len(c.unlocked)}/{len(TREE.nodes)}", (190, 140, 255)),
                       (f"LICENSES {TREE.keystone_count(c.unlocked)}/{TREE.max_keystones}", (255, 150, 200))):
        x += chip(d, (x, y - 13), text, ccol, font(15, bold=True)) + 10

    d.text((430, 430), "LOADOUT", font=font(15, bold=True, display=True), anchor="lm", fill=MUTED)
    x, y = 430, 446
    names = [ABILITIES[a]["name"] for a in c.abilities()] or ["Attack only"]
    for i, ab in enumerate(names):
        w = d.textlength(ab, font=font(15, bold=True)) + 14
        if x + w > 910:
            x, y = 430, y + 30
        if y > 480 and x + w > 820:  # out of room: say how many more
            chip(d, (x, y), f"+{len(names) - i} more", MUTED, font(15, bold=True))
            break
        x += chip(d, (x, y), ab, col, font(15, bold=True)) + 8
    return to_png(img)


# ---------------------------------------------------------------- lobby
def render_lobby(members: list, max_party: int = 4, seconds: int | None = None) -> io.BytesIO:
    """members: list of Character objects."""
    h = 400
    img = space_bg(W, h, seed=21, tint=(150, 70, 40))
    d = ImageDraw.Draw(img)
    _title(d, "SQUAD FORMING", (W / 2, 36), size=36, color=(255, 200, 140))
    sub = "Press Join to board the ship" + (f"  ·  launching in {seconds}s" if seconds else "")
    d.text((W / 2, 72), sub, font=font(18), anchor="mm", fill=MUTED)
    sw, gap = 210, 20
    for i in range(max_party):
        x = 30 + i * (sw + gap)
        if i < len(members):
            c = members[i]
            col = _color(c.class_info["sprite"])
            panel(img, [x, 96, x + sw, 380], accent=col)
            paste_sprite(img, sprite(c.class_info["sprite"], 190), (x + sw / 2, 300), aura=col)
            d = ImageDraw.Draw(img)
            d.text((x + sw / 2, 322), fit(d, plain(c.name) or c.name, font(20, bold=True), sw - 20), font=font(20, bold=True),
                   anchor="mm", fill=WHITE)
            d.text((x + sw / 2, 350), f"LV {c.level} {c.class_info['name'].upper()}", font=font(15, bold=True),
                   anchor="mm", fill=col)
            if i == 0:
                chip(d, (x + 10, 106), "LEADER", (255, 210, 90), font(12, bold=True))
        else:
            panel(img, [x, 96, x + sw, 380], accent=(50, 56, 80), alpha=120)
            d = ImageDraw.Draw(img)
            for k in range(0, sw - 40, 16):  # dashed slot outline
                d.line([x + 20 + k, 180, x + 28 + k, 180], fill=(70, 76, 105), width=2)
            d.text((x + sw / 2, 238), "OPEN SLOT", font=font(22, bold=True, display=True), anchor="mm",
                   fill=(80, 88, 120))
    return to_png(img)


# ---------------------------------------------------------------- battle
# Discord shows chat images at a fixed maximum size, so the battle picture uses its whole area for the
# fighters (the play-by-play is in the message text above the picture instead).
ARENA_TOP, ARENA_BOTTOM = 58, H - 6
MAX_SLOT = 250  # tallest a fighter's row gets, so small fights don't stretch


def _fighter_slot(img, f, hp: int, effects: list, x: float, bottom: float, size: int, enemy: bool, bw: int,
                  active: bool = False):
    dead = hp <= 0
    col = _color(f.sprite)
    gold = (255, 215, 100)
    if active:  # whose turn it is: a gold glow behind them (their name turns gold too, below)
        glow(img, [x - size * 0.5, bottom - size * 0.95, x + size * 0.5, bottom], gold, radius=max(8, size // 8),
             strength=0.55)
    paste_sprite(img, sprite(f.sprite, size, flip=enemy, dead=dead), (x, bottom), aura=None if dead else col,
                 shadow=not f.sprite.get("ship"))  # ships float: no floor shadow
    d = ImageDraw.Draw(img)
    bx = x - size / 2 - bw - 8 if enemy else x + size / 2 + 8
    by = bottom - size * 0.6
    name_font, hp_font, chip_font = font(24, bold=True), font(17, bold=True), font(15, bold=True)
    room = bw - (24 if active else 0)
    label = f.sprite.get("label") or f.name  # a pilot's ship: their name here, the ship's name by the HP
    for fs in (24, 21, 18):  # long names shrink before they're cut short
        name_font = font(fs, bold=True)
        if d.textlength(plain(label) or label, font=name_font) <= room:
            break
    name = fit(d, plain(label) or label, name_font, room)
    nx = bx
    if active:  # a gold pointer in front of the name
        d.polygon([(bx, by - 19), (bx + 14, by - 10), (bx, by - 1)], fill=gold, outline=(40, 30, 10))
        nx = bx + 22
    d.text((nx, by), name, font=name_font, anchor="ls",
           fill=(120, 124, 140) if dead else gold if active else WHITE, stroke_width=3, stroke_fill=(5, 6, 14))
    frac = hp / f.max_hp if f.max_hp else 0
    lay = next((e for e in effects if e.get("id") == "_layers"), None)
    effects = [e for e in effects if e.get("id") != "_layers"]
    if lay and not dead:  # ships: shields, armor and hull as three segments, plus a thin capacitor line
        x0, total = bx, sum(lay[L + "_max"] for L in "sah") or 1
        for L, col in (("s", (90, 170, 255)), ("a", (255, 170, 70)), ("h", (235, 80, 80))):
            w = bw * lay[L + "_max"] / total
            if w >= 2:
                bar(d, [x0, by + 8, x0 + w - 2, by + 26], lay[L] / max(1, lay[L + "_max"]), col)
            x0 += w
        if lay.get("cap_max"):  # capacitor: a yellow bar under the layers, red when nearly empty
            cfrac = max(0.0, min(1.0, lay["cap"] / lay["cap_max"]))
            d.rectangle([bx, by + 29, bx + bw, by + 34], fill=(30, 34, 52))
            d.rectangle([bx, by + 29, bx + bw * cfrac, by + 34],
                        fill=(250, 230, 120) if cfrac > 0.25 else (255, 110, 90))
    else:
        bar(d, [bx, by + 8, bx + bw, by + 26], frac, hp_color(frac))
    hp_text = "DOWN" if dead else f"{hp}/{f.max_hp}"
    d.text((bx + bw, by + 46), hp_text, font=hp_font, anchor="rm",
           fill=(255, 110, 110) if dead else (205, 212, 235), stroke_width=2, stroke_fill=(5, 6, 14))
    reserve = 70  # room the HP number needs at the right, so effect chips stop short of it
    if lay and not dead and lay.get("cap_max"):  # the capacitor's number, just left of the HP
        cap_text = f"⚡{round(lay['cap'])}/{round(lay['cap_max'])}"
        cap_font = font(15, bold=True)
        cx = bx + bw - d.textlength(hp_text, font=hp_font) - 10
        if cx - d.textlength(cap_text, font=cap_font) < bx:  # narrow bar: just the current charge
            cap_text = f"⚡{round(lay['cap'])}"
        low = lay["cap"] <= lay["cap_max"] * 0.25
        d.text((cx, by + 46), cap_text, font=cap_font, anchor="rm",
               fill=(255, 120, 100) if low else (250, 230, 120), stroke_width=2, stroke_fill=(5, 6, 14))
        reserve = bx + bw - cx + d.textlength(cap_text, font=cap_font) + 6
    if f.sprite.get("sub"):  # the ship's name: after the pilot's name, or just above it if there's no room
        sub_font = font(15, bold=True)
        full = plain(f.sprite["sub"]) or f.sprite["sub"]
        after = nx + d.textlength(name, font=name_font) + 8
        if after + d.textlength(full, font=sub_font) <= bx + bw:
            d.text((after, by), full, font=sub_font, anchor="ls", fill=(150, 200, 255), stroke_width=2,
                   stroke_fill=(5, 6, 14))
        else:
            d.text((nx, by - name_font.size - 2), fit(d, full, sub_font, bw), font=sub_font, anchor="ls",
                   fill=(150, 200, 255), stroke_width=2, stroke_fill=(5, 6, 14))
    ex, ey = bx, by + 36
    for e in ([] if dead else effects)[:3]:
        text = f"{e['name']}{' x' + str(e['stacks']) if e.get('stacks', 1) > 1 else ''} {e['rounds']}"
        w = d.textlength(text, font=chip_font) + 14
        if ex + w > bx + bw - reserve:
            break
        ex += chip(d, (ex, ey), text, (90, 210, 255) if e.get("good") else (215, 110, 255), chip_font) + 5


def render_battle(fighters: list, hp: list[int], effects: list[list[dict]], round_no: int, lines: list[str] | None = None,
                  banner: str | None = None, banner_sub: str | None = None, title: str | None = None,
                  active: int | None = None, labels: tuple[str, str] = ("SQUAD", "HOSTILES")) -> io.BytesIO:
    """lines is accepted for older callers but no longer drawn (the log is in the message text).

    title replaces the "ROUND n" heading, e.g. "STAGE 2/4 · ROUND 3" in a city contract.
    active: index of the fighter whose turn it is (highlighted), if any.
    """
    img = space_bg(W, H, seed=3, tint=(130, 40, 70))
    d = ImageDraw.Draw(img)
    heading = title or (f"ROUND {round_no}" if round_no else "ENGAGING")
    _title(d, heading, (W / 2, 26), size=34 if len(heading) < 20 else 28, color=(255, 210, 150))
    d.text((18, 26), labels[0], font=font(22, bold=True, display=True), anchor="lm", fill=(120, 200, 255),
           stroke_width=2, stroke_fill=(5, 6, 14))
    d.text((W - 18, 26), labels[1], font=font(22, bold=True, display=True), anchor="rm", fill=(255, 120, 120),
           stroke_width=2, stroke_fill=(5, 6, 14))

    span = ARENA_BOTTOM - ARENA_TOP
    for side in ("players", "enemies"):
        idx = [i for i, f in enumerate(fighters) if f.side == side]
        n = max(1, len(idx))
        sh = min(span / n, MAX_SLOT)
        top = ARENA_TOP + (span - sh * n) / 2  # centre the column when there are few fighters
        size = int(min(250, sh * 1.2))
        for k, i in enumerate(idx):
            bottom = top + sh * (k + 1) - 4
            x = max(size / 2 + 8, 92) + (k % 2) * 66
            if side == "enemies":
                x = W - x
            bw = int(min(250, W / 2 - (size / 2 + 8 + max(size / 2 + 8, 92) + (k % 2) * 66) - 14))
            _fighter_slot(img, fighters[i], hp[i], effects[i], x, bottom, size, side == "enemies", bw, i == active)

    if banner:
        veil = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(veil).rectangle([0, 190, W, 350], fill=(4, 6, 16, 200))
        img.alpha_composite(veil)
        bcol = {"VICTORY": (120, 255, 160), "DEFEAT": (255, 100, 100), "CLEARED": (120, 255, 160),
                "CONTRACT DONE": (255, 215, 110), "FAILED": (255, 100, 100),
                "RETREAT": (220, 200, 160)}.get(banner, (220, 220, 235))
        glow(img, [200, 200, 760, 310], bcol, radius=30, strength=0.35)
        d = ImageDraw.Draw(img)
        _title(d, banner, (W / 2, 255), size=88 if len(banner) < 10 else 70, color=bcol)
        if banner_sub:
            d.text((W / 2, 323), fit(d, banner_sub, font(26, bold=True), W - 60), font=font(26, bold=True),
                   anchor="mm", fill=WHITE)
    return to_png(img)


# ---------------------------------------------------------------- skill board
# The board is drawn big (BOARD px square), then either shrunk whole ("full") or cropped around the nodes
# you own and can reach, so the 200 nodes stay readable.
BOARD = 2000
BMARGIN = 60
OUT = 1000
LOCKED = (70, 74, 100)
RADIUS = {"stat": 20, "ability": 27, "passive": 27, "keystone": 42}
SHORT = {"hp": "HP", "str": "ATK", "mag": "TEC", "def": "DEF", "spd": "SPD", "crit": "CRT", "critdmg": "CDM",
         "acc": "ACC", "eva": "EVA", "res": "RES"}


def _xy(tree, node_id: str) -> tuple[float, float]:
    x, y = tree.nodes[node_id]["pos"]
    span = BOARD - 2 * BMARGIN
    return BMARGIN + x / 100 * span, BMARGIN + y / 100 * span


def _shape(draw: ImageDraw.ImageDraw, kind: str, cx: float, cy: float, r: float, **kw):
    if kind == "ability":  # diamond
        draw.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], **kw)
    elif kind == "passive":  # hexagon
        draw.polygon([(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
                      for a in range(30, 390, 60)], **kw)
    elif kind == "keystone":  # octagon
        draw.polygon([(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
                      for a in range(22, 382, 45)], **kw)
    else:  # stat: circle
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], **kw)


def _region_color(tree, rid: str):
    return tuple(tree.regions[rid].get("color", (200, 200, 200)))


_STYLE = {  # state -> (text inside, label colour); colour None = from the region
    "owned": ((10, 12, 24), (240, 244, 255)),
    "open": ((240, 244, 255), None),
    "blocked": ((150, 70, 80), (150, 90, 100)),
    "locked": ((110, 116, 145), (105, 112, 140)),
}


def _draw_node(tree, d: ImageDraw.ImageDraw, nid: str, state: str):
    """The node's shape and the short text inside it (labels come later, in _draw_label)."""
    node = tree.nodes[nid]
    cx, cy = _xy(tree, nid)
    kind = node["kind"]
    r = RADIUS[kind]
    color = _region_color(tree, node["region"])
    if state == "owned":
        _shape(d, kind, cx, cy, r + 5, fill=(240, 248, 255))
        _shape(d, kind, cx, cy, r, fill=color)
    elif state == "open":
        _shape(d, kind, cx, cy, r + 8, outline=color, width=3)
        _shape(d, kind, cx, cy, r, fill=shade(color, 0.3), outline=color, width=4)
    elif state == "blocked":  # a license you can't take (you already hold the maximum)
        _shape(d, kind, cx, cy, r, fill=(40, 22, 30), outline=(150, 70, 80), width=3)
    else:
        _shape(d, kind, cx, cy, r, fill=(22, 26, 42), outline=shade(color, 0.45), width=3)
    inner = _STYLE[state][0]
    if kind == "stat":
        d.text((cx, cy), node.get("short") or SHORT[next(iter(node["stats"]))], font=font(15, bold=True), anchor="mm", fill=inner)
    elif kind == "keystone":
        d.text((cx, cy), node.get("glyph") or tree.regions[node["region"]]["name"][:1], font=font(30, bold=True, display=True),
               anchor="mm", fill=inner)


def _label_text(tree, nid: str):
    """(text, font, y offset below the node centre) for a node's name, or None for unnamed stat nodes."""
    node = tree.nodes[nid]
    if node["kind"] == "stat":
        return None
    r = RADIUS[node["kind"]]
    if node["kind"] == "keystone":
        return node["short"].upper(), font(24, bold=True, display=True), r + 20
    return node["name"], font(17, bold=True), r + 15


def _hits(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _node_box(tree, nid: str, pad: float = 2) -> tuple:
    cx, cy = _xy(tree, nid)
    r = RADIUS[tree.nodes[nid]["kind"]] + pad
    return (cx - r, cy - r, cx + r, cy + r)


def _draw_labels(tree, d: ImageDraw.ImageDraw, states: dict[str, str]):
    """Node names, most important first (owned, then ones you can unlock, then the rest). Each goes under its node,
    or over it if that's taken; a name that would sit on another name or on a node is left out."""
    order = {"owned": 3, "open": 4, "blocked": 1, "locked": 1}
    boxes = {nid: _node_box(tree, nid) for nid in tree.nodes}
    big = font(54, bold=True, display=True)
    placed: list = [d.textbbox(_region_label_xy(tree, rid, d, big), r["name"].upper(), font=big, anchor="mm")
                    for rid, r in tree.regions.items()]  # region names: node names keep off them too
    todo = sorted(tree.nodes, key=lambda n: (-(9 if tree.nodes[n]["kind"] == "keystone" else
                                              order[states.get(n, "locked")]), n))
    for nid in todo:
        lab = _label_text(tree, nid)
        if not lab:
            continue
        text, f, off = lab
        cx, cy = _xy(tree, nid)
        for y in (cy + off, cy - off):
            box = d.textbbox((cx, y), text, font=f, anchor="mm")
            box = (box[0] - 3, box[1] - 2, box[2] + 3, box[3] + 2)
            if tree.nodes[nid]["kind"] == "keystone" or not (
                    any(_hits(box, b) for b in placed)
                    or any(_hits(box, b) for n, b in boxes.items() if n != nid)):
                break
        else:
            continue
        placed.append(box)
        state = states.get(nid, "locked")
        fill = _STYLE[state][1] or mix(_region_color(tree, tree.nodes[nid]["region"]), (255, 255, 255), 0.4)
        d.text((cx, y), text, font=f, anchor="mm", fill=fill, stroke_width=4 if f.size > 20 else 3,
               stroke_fill=(6, 8, 18))


def _region_label_xy(tree, rid: str, d: ImageDraw.ImageDraw, f) -> tuple[float, float]:
    """Where a region's name goes. On a board cut into slices (the License board): out along the middle of its
    slice, past its nodes, moved further out until it covers no node. Otherwise the region's label_pos."""
    region = tree.regions[rid]
    span = BOARD - 2 * BMARGIN
    if not region.get("arc"):
        x, y = region["label_pos"]
        return BMARGIN + x / 100 * span, BMARGIN + y / 100 * span
    a = math.radians((region["arc"][0] + region["arc"][1]) / 2 - 90)
    dx, dy, mid = math.cos(a), math.sin(a), BOARD / 2
    reach = max(((x - mid) * dx + (y - mid) * dy for x, y in (_xy(tree, n) for n, v in tree.nodes.items()
                                                                   if v["region"] == rid)), default=0)
    boxes = [_node_box(tree, n, 12) for n in tree.nodes]
    text = region["name"].upper()
    best = None
    for step in range(40):
        dist = reach + 70 + step * 20
        for nudge in (0, -60, 60, -120, 120):  # slide sideways a little if straight out is blocked
            x, y = mid + dx * dist - dy * nudge, mid + dy * dist + dx * nudge
            box = d.textbbox((x, y), text, font=f, anchor="mm")
            shift_x = max(0, 10 - box[0]) - max(0, box[2] - (BOARD - 10))  # keep it on the board
            shift_y = max(0, 125 - box[1]) - max(0, box[3] - (BOARD - 90))  # clear of the title and legend bars
            x, y = x + shift_x, y + shift_y
            box = (box[0] + shift_x, box[1] + shift_y, box[2] + shift_x, box[3] + shift_y)
            hits = sum(_hits(box, b) for b in boxes)
            if not hits:
                return x, y
            if best is None or hits < best[0]:
                best = (hits, x, y)
    return best[1], best[2]


@lru_cache(maxsize=8)
def _board_base(tree) -> Image.Image:
    """The board with every node locked (the same for everyone, so it's drawn once)."""
    img = space_bg(BOARD, BOARD, seed=9, tint=(50, 60, 150))
    mid = BOARD / 2
    span = BOARD - 2 * BMARGIN
    for rid, region in tree.regions.items():
        x, y = region["label_pos"]
        px, py = BMARGIN + x / 100 * span, BMARGIN + y / 100 * span
        gx, gy = mid + (px - mid) * 0.6, mid + (py - mid) * 0.6
        glow(img, [gx - 330, gy - 330, gx + 330, gy + 330], _region_color(tree, rid), radius=90, strength=0.16)
    d = ImageDraw.Draw(img)
    big = font(54, bold=True, display=True)
    for rid, region in tree.regions.items():
        d.text(_region_label_xy(tree, rid, d, big), region["name"].upper(), font=big, anchor="mm",
               fill=shade(_region_color(tree, rid), 0.6), stroke_width=4, stroke_fill=(6, 8, 18))
    for a, neighbours in tree.links.items():
        for b in neighbours:
            if a < b:
                d.line([_xy(tree, a), _xy(tree, b)], fill=(45, 50, 74), width=3)
    for nid in tree.nodes:
        _draw_node(tree, d, nid, "locked")
    return img


def render_grid(unlocked: set[str], title: str = "Skill Board", full: bool = False, tree=None) -> io.BytesIO:
    """full=False zooms in on the part of the board you own and can reach. tree: a profession board, or the main one."""
    tree = tree or TREE
    available = set(tree.available(unlocked))
    capped = tree.keystone_count(unlocked) >= tree.max_keystones
    blocked = tree.keystones - unlocked if capped else set()
    img = _board_base(tree).copy()
    d = ImageDraw.Draw(img)
    for a in unlocked:
        for b in tree.links[a]:
            color, width = ((150, 230, 255), 7) if b in unlocked else ((120, 130, 175), 4)
            d.line([_xy(tree, a), _xy(tree, b)], fill=color, width=width)
    for nid in unlocked:  # soft glow behind owned nodes
        cx, cy = _xy(tree, nid)
        r = RADIUS[tree.nodes[nid]["kind"]] + 22
        glow(img, [cx - r, cy - r, cx + r, cy + r], _region_color(tree, tree.nodes[nid]["region"]), radius=14,
             strength=0.55)
    d = ImageDraw.Draw(img)
    states = [(blocked, "blocked"), (available, "open"), (unlocked, "owned")]
    for nodes, state in states:
        for nid in nodes:
            _draw_node(tree, d, nid, state)
    _draw_labels(tree, d, {nid: state for nodes, state in states for nid in nodes})

    if full:
        box = (0, 0, BOARD, BOARD)
    else:
        pts = [_xy(tree, n) for n in unlocked | available]
        x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
        y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
        side = min(BOARD, max(900, x1 - x0 + 260, y1 - y0 + 260))
        cx = min(max((x0 + x1) / 2, side / 2), BOARD - side / 2)
        cy = min(max((y0 + y1) / 2, side / 2), BOARD - side / 2)
        box = (round(cx - side / 2), round(cy - side / 2), round(cx + side / 2), round(cy + side / 2))
    img = img.crop(box).resize((OUT, OUT), Image.LANCZOS)
    veil = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(veil).rectangle([0, 0, OUT, 56], fill=(4, 6, 16, 170))
    ImageDraw.Draw(veil).rectangle([0, OUT - 40, OUT, OUT], fill=(4, 6, 16, 170))
    img.alpha_composite(veil)
    d = ImageDraw.Draw(img)
    _title(d, title.upper(), (OUT / 2, 28), size=28)
    small = font(15, bold=True)
    x = 14
    for kind, label in tree.legend.items() or (("stat", "Stat" if tree is TREE else "Perk"), ("ability", "Ability" if tree is TREE else "Unlock"), ("passive", "Passive"), ("keystone", "Class license" if tree is TREE else "Certification")):
        _shape(d, kind, x + 9, OUT - 20, 9 if kind != "keystone" else 11, fill=(200, 210, 230))
        d.text((x + 24, OUT - 20), label, font=small, anchor="lm", fill=(200, 210, 230))
        x += 40 + d.textlength(label, font=small)
    x += 20
    for col, label in (((240, 248, 255), "Owned"), ((120, 220, 160), "Can unlock"), (LOCKED, "Locked")):
        d.ellipse([x, OUT - 29, x + 18, OUT - 11], outline=col, width=3)
        d.text((x + 26, OUT - 20), label, font=small, anchor="lm", fill=(200, 210, 230))
        x += 44 + d.textlength(label, font=small)
    return to_png(img)
