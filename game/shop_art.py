"""Draws the Outfitter (the shop) and the My Gear screen, plus a small icon for every item."""
import io
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter

from .art import MUTED, PCT_STATS, STAT_LABELS, stat_str, WHITE, chip, fit, font, glow, mix, panel, paste_sprite, shade, sprite, to_png
from .data import CLOTHING, ITEMS, SHOP_TABS, SLOTS
from .render import H, W, _color, _title

TRADER_SPRITE = {"shape": "trader", "color": [255, 120, 80]}
SS = 4  # supersampling for icons


def _p(pts):
    return [(x * SS, y * SS) for x, y in pts]


def _r(box):
    return [v * SS for v in box]


def _icon_pistol(d, c):
    d.rounded_rectangle(_r([18, 34, 80, 50]), radius=4 * SS, fill=c)
    d.rectangle(_r([70, 38, 92, 46]), fill=shade(c, 0.7))
    d.polygon(_p([(24, 50), (40, 50), (36, 78), (20, 78)]), fill=shade(c, 0.6))
    d.rectangle(_r([40, 50, 48, 58]), fill=shade(c, 0.5))


def _icon_blade(d, c):
    d.polygon(_p([(30, 70), (84, 16), (90, 22), (36, 76)]), fill=c)
    d.polygon(_p([(34, 68), (84, 20), (86, 22), (36, 70)]), fill=mix(c, (255, 255, 255), 0.6))
    d.polygon(_p([(22, 64), (40, 82), (36, 86), (18, 68)]), fill=(90, 90, 100))
    d.rounded_rectangle(_r([8, 78, 26, 92]), radius=3 * SS, fill=(60, 60, 70))


def _icon_spike(d, c):
    d.rounded_rectangle(_r([14, 40, 54, 60]), radius=4 * SS, fill=(70, 70, 86))
    d.polygon(_p([(54, 42), (92, 50), (54, 58)]), fill=c)
    for x in (22, 32, 42):
        d.rectangle(_r([x, 46, x + 5, 54]), fill=mix(c, (255, 255, 255), 0.4))
    d.line(_p([(14, 50), (4, 64)]), fill=c, width=2 * SS)


def _icon_rifle(d, c):
    d.rounded_rectangle(_r([10, 40, 90, 52]), radius=3 * SS, fill=(80, 84, 96))
    d.rectangle(_r([60, 42, 96, 48]), fill=c)
    d.rounded_rectangle(_r([34, 30, 58, 38]), radius=2 * SS, fill=(60, 64, 76))
    d.polygon(_p([(10, 44), (2, 62), (14, 62), (22, 52)]), fill=shade(c, 0.6))
    d.polygon(_p([(40, 52), (50, 52), (46, 70), (38, 70)]), fill=(70, 72, 84))


def _icon_emitter(d, c):
    d.rounded_rectangle(_r([12, 38, 60, 62]), radius=6 * SS, fill=(70, 74, 90))
    for i, x in enumerate((60, 68, 76)):
        d.ellipse(_r([x, 34 + i * 2, x + 10, 66 - i * 2]), outline=c, width=2 * SS)
    d.line(_p([(84, 50), (90, 40), (94, 56), (98, 46)]), fill=mix(c, (255, 255, 255), 0.5), width=2 * SS)
    d.polygon(_p([(24, 62), (36, 62), (32, 82), (22, 82)]), fill=(60, 62, 76))


def _icon_cannon(d, c):
    d.rounded_rectangle(_r([8, 34, 80, 62]), radius=10 * SS, fill=(90, 80, 84))
    d.rounded_rectangle(_r([70, 38, 96, 58]), radius=4 * SS, fill=shade(c, 0.7))
    d.ellipse(_r([86, 40, 98, 56]), fill=c)
    d.rectangle(_r([24, 26, 52, 34]), fill=(70, 64, 70))
    for x in (20, 32, 44, 56):
        d.line(_p([(x, 38), (x, 58)]), fill=shade(c, 0.5), width=2 * SS)


def _torso(d, c, collar=True):
    d.polygon(_p([(24, 16), (76, 16), (90, 34), (80, 40), (76, 90), (24, 90), (20, 40), (10, 34)]), fill=c)
    if collar:
        d.polygon(_p([(38, 16), (50, 34), (62, 16)]), fill=shade(c, 0.6))


def _icon_jacket(d, c):
    _torso(d, c)
    d.line(_p([(50, 34), (50, 90)]), fill=shade(c, 0.6), width=2 * SS)
    d.rectangle(_r([30, 56, 44, 66]), fill=shade(c, 0.8))
    d.rectangle(_r([56, 56, 70, 66]), fill=shade(c, 0.8))


def _icon_vest(d, c):
    d.polygon(_p([(28, 14), (44, 14), (50, 28), (56, 14), (72, 14), (78, 88), (22, 88)]), fill=c)
    for y in (40, 56, 72):
        d.rectangle(_r([28, y, 72, y + 8]), fill=shade(c, 0.75))


def _icon_weave(d, c):
    _torso(d, c, collar=False)
    for i in range(6):
        x = 22 + i * 11
        d.line(_p([(x, 20), (x + 10, 88)]), fill=mix(c, (255, 255, 255), 0.45), width=1 * SS)
    d.ellipse(_r([44, 40, 56, 52]), fill=(220, 240, 255))


def _icon_plate(d, c):
    d.polygon(_p([(20, 14), (80, 14), (94, 30), (82, 44), (78, 90), (22, 90), (18, 44), (6, 30)]),
              fill=shade(c, 0.75))
    d.polygon(_p([(30, 22), (70, 22), (72, 60), (50, 78), (28, 60)]), fill=c)
    d.line(_p([(34, 40), (50, 52), (66, 40)]), fill=shade(c, 0.5), width=3 * SS)
    for x, y in ((14, 30), (86, 30), (30, 84), (70, 84)):
        d.ellipse(_r([x - 3, y - 3, x + 3, y + 3]), fill=(200, 200, 210))


def _vial(d, c, w=22):
    d.rounded_rectangle(_r([50 - w, 30, 50 + w, 90]), radius=8 * SS, fill=(220, 230, 240))
    d.rounded_rectangle(_r([50 - w + 4, 50, 50 + w - 4, 86]), radius=6 * SS, fill=c)
    d.rectangle(_r([50 - w + 6, 18, 50 + w - 6, 32]), fill=(90, 96, 110))


def _icon_gel(d, c):
    _vial(d, c)
    d.ellipse(_r([38, 56, 48, 66]), fill=mix(c, (255, 255, 255), 0.5))


def _icon_kit(d, c):
    d.rounded_rectangle(_r([10, 30, 90, 84]), radius=8 * SS, fill=(230, 232, 238))
    d.rectangle(_r([36, 20, 64, 32]), fill=(150, 150, 160))
    d.rectangle(_r([44, 40, 56, 76]), fill=c)
    d.rectangle(_r([32, 52, 68, 64]), fill=c)


def _icon_shot(d, c):
    d.polygon(_p([(20, 80), (66, 34), (76, 44), (30, 90)]), fill=(220, 230, 240))
    d.polygon(_p([(28, 74), (62, 40), (68, 46), (34, 80)]), fill=c)
    d.line(_p([(72, 28), (90, 10)]), fill=(180, 190, 200), width=2 * SS)
    d.polygon(_p([(62, 24), (82, 44), (78, 48), (58, 28)]), fill=(90, 96, 110))


def _icon_stim(d, c):
    _vial(d, c, w=14)
    d.polygon(_p([(54, 52), (44, 68), (52, 68), (46, 84), (60, 64), (52, 64)]), fill=(255, 255, 255))


def _icon_cell(d, c):
    d.polygon(_p([(50, 10), (88, 26), (82, 70), (50, 92), (18, 70), (12, 26)]), fill=c)
    d.polygon(_p([(50, 22), (76, 33), (72, 64), (50, 80), (28, 64), (24, 33)]), fill=mix(c, (255, 255, 255), 0.35))
    d.ellipse(_r([42, 42, 58, 58]), fill=(255, 255, 255))


def _icon_helmet(d, c):
    d.chord(_r([20, 16, 80, 76]), 180, 360, fill=c)
    d.rectangle(_r([20, 44, 80, 60]), fill=c)
    d.rounded_rectangle(_r([28, 40, 72, 54]), radius=5 * SS, fill=mix(c, (255, 255, 255), 0.45))
    d.rectangle(_r([16, 58, 84, 66]), fill=shade(c, 0.6))


def _icon_gloves(d, c):
    for ox in (-17, 17):
        d.rounded_rectangle(_r([36 + ox, 40, 64 + ox, 80]), radius=6 * SS, fill=c)
        for i in range(4):
            x = 37 + ox + i * 7
            d.rounded_rectangle(_r([x, 22, x + 6, 44]), radius=3 * SS, fill=c)
        d.rectangle(_r([36 + ox, 74, 64 + ox, 86]), fill=shade(c, 0.65))


def _icon_boots(d, c):
    for ox in (-16, 16):
        d.rectangle(_r([38 + ox, 18, 54 + ox, 70]), fill=c)
        d.rounded_rectangle(_r([30 + ox, 62, 66 + ox, 80]), radius=6 * SS, fill=c)
        d.rectangle(_r([30 + ox, 78, 66 + ox, 86]), fill=shade(c, 0.5))
        d.line(_p([(40 + ox, 34), (52 + ox, 34)]), fill=shade(c, 0.7), width=2 * SS)


ICONS = {"gel": _icon_gel, "kit": _icon_kit, "shot": _icon_shot, "stim": _icon_stim, "cell": _icon_cell,
         "pistol": _icon_pistol, "blade": _icon_blade, "spike": _icon_spike, "rifle": _icon_rifle,
         "emitter": _icon_emitter, "cannon": _icon_cannon, "jacket": _icon_jacket, "vest": _icon_vest,
         "weave": _icon_weave, "plate": _icon_plate, "helmet": _icon_helmet, "gloves": _icon_gloves,
         "boots": _icon_boots}


def tab_of(item_id: str) -> str:
    slot = ITEMS[item_id]["slot"]
    return "clothing" if slot in CLOTHING else slot


def tab_items(c, tab: str) -> list[str]:
    """What a shop tab lists. Clothing: the Outfitter's own pieces, then the rare finds you own, then the rest."""
    items = [i for i in ITEMS if tab_of(i) == tab]
    if tab == "clothing":
        items.sort(key=lambda i: (bool(ITEMS[i].get("crafted")) and i not in c.gear, CLOTHING.index(ITEMS[i]["slot"]),
                                  ITEMS[i].get("wardrobe", 0)))
    return items


@lru_cache(maxsize=64)
def icon(item_id: str, size: int) -> Image.Image:
    item = ITEMS[item_id]
    img = Image.new("RGBA", (100 * SS, 100 * SS), (0, 0, 0, 0))
    ICONS[item["icon"]](ImageDraw.Draw(img), tuple(item["color"]))
    alpha = img.getchannel("A").filter(ImageFilter.MaxFilter(2 * SS + 1))
    out = Image.new("RGBA", img.size, (8, 10, 20, 255))
    out.putalpha(alpha)
    out.alpha_composite(img)
    return out.resize((size, size), Image.LANCZOS)


def item_text(item_id: str) -> str:
    """What an item does, for lists: stat bonuses for gear, the effect for supplies."""
    it = ITEMS[item_id]
    return it.get("effect_text") or stat_text(it["stats"])


def stat_text(stats: dict) -> str:
    return "  ".join(stat_str(k, v) for k, v in stats.items())


@lru_cache(maxsize=1)
def _shop_bg() -> Image.Image:
    """The inside of the shop: warm lights, metal walls, racks of junk."""
    img = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=mix((40, 30, 36), (18, 14, 22), y / H))
    for x in range(0, W, 80):  # wall panels
        d.line([(x, 0), (x, 400)], fill=(54, 44, 50), width=2)
    d.rectangle([0, 400, W, H], fill=(30, 24, 28))
    for x in range(-40, W, 60):  # floor grating
        d.line([(x, 400), (x + 40, H)], fill=(40, 32, 36), width=2)
    for x in (130, 640):  # hanging lamps
        d.line([(x, 0), (x, 30)], fill=(70, 60, 60), width=2)
        glow(img, [x - 80, 10, x + 80, 120], (255, 170, 90), radius=30, strength=0.35)
        d = ImageDraw.Draw(img)
        d.chord([x - 18, 22, x + 18, 50], 180, 360, fill=(90, 80, 70))
        d.ellipse([x - 6, 34, x + 6, 44], fill=(255, 220, 150))
    # counter
    d.rectangle([0, 380, 310, 430], fill=(92, 70, 52))
    d.rectangle([0, 372, 310, 384], fill=(130, 100, 72))
    return img


def _item_row(img, d, box, item_id: str, tag: str | None, tag_col, selected: bool, price_text: str):
    x0, y0, x1, y1 = box
    item = ITEMS[item_id]
    col = tuple(item["color"])
    if selected:
        glow(img, [x0, y0, x1, y1], col, radius=10, strength=0.35)
    panel(img, box, accent=col if selected else (70, 64, 84), alpha=225 if selected else 185, radius=10)
    d = ImageDraw.Draw(img)
    size = y1 - y0 - 8
    img.alpha_composite(icon(item_id, size), (int(x0 + 6), int(y0 + 4)))
    tx = x0 + size + 16
    d.text((tx, y0 + 17), item["name"].upper(), font=font(18, bold=True, display=True), anchor="lm", fill=WHITE)
    d.text((tx, y0 + 40), item_text(item_id), font=font(14, bold=True), anchor="lm", fill=col)
    d.text((x1 - 14, y0 + 17), price_text, font=font(17, bold=True, display=True), anchor="rm", fill=(120, 220, 255))
    if tag:
        f = font(12, bold=True)
        w = d.textlength(tag, font=f)
        chip(d, (x1 - 14 - w - 14, y0 + 30), tag, tag_col, f)
    return d


def _owned_tag(c, item_id: str):
    if ITEMS[item_id]["slot"] == "supply":
        n = c.supplies.get(item_id, 0)
        return (f"CARRYING {n}", (200, 200, 220)) if n else (None, None)
    if c.equipped.get(ITEMS[item_id]["slot"]) == item_id:
        return "EQUIPPED", (120, 240, 150)
    if item_id in c.gear:
        return "OWNED", (200, 200, 220)
    return None, None


def render_shop(c, tab: str, selected: str | None = None) -> io.BytesIO:
    img = _shop_bg().copy()
    paste_sprite(img, sprite(TRADER_SPRITE, 300), (160, 400), shadow=False)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 372, 310, 430], fill=(92, 70, 52))  # counter in front of Kessler
    d.rectangle([0, 372, 310, 384], fill=(130, 100, 72))
    _title(d, "OUTFITTER", (24, 32), size=32, anchor="lm", color=(255, 214, 170))
    d.text((26, 62), "PORT CALDER  ·  NO REFUNDS, HALF-PRICE BUYBACKS", font=font(13, bold=True, display=True),
           anchor="lm", fill=(220, 170, 140))
    # tabs
    tx = 340
    for slot in SHOP_TABS:
        on = slot == tab
        label = {"weapon": "WEAPONS", "armor": "ARMOR", "clothing": "CLOTHING", "supply": "SUPPLIES"}[slot]
        w = d.textlength(label, font=font(16, bold=True, display=True)) + 24
        d.rounded_rectangle([tx, 18, tx + w, 52], radius=10, fill=(255, 170, 90) if on else (40, 34, 44),
                            outline=(255, 170, 90), width=2)
        d.text((tx + w / 2, 35), label, font=font(16, bold=True, display=True), anchor="mm",
               fill=(30, 20, 20) if on else (230, 200, 180))
        tx += w + 8
    d.text((940, 61), f"{c.gold:,} CR", font=font(15, bold=True, display=True), anchor="rm", fill=(120, 220, 255))
    items = tab_items(c, tab)
    if selected in items and items.index(selected) >= 6:  # keep the one you're looking at in the picture
        items = items[:5] + [selected] + items[5:]
    hidden = max(0, len(items) - 6)
    items = items[:6]
    row_h = min(64, (418 - 70) // max(1, len(items)) - 6)
    y = 70
    for item_id in items:
        tag, tag_col = _owned_tag(c, item_id)
        if tag is None and ITEMS[item_id].get("wardrobe") and ITEMS[item_id].get("crafted"):
            tag, tag_col = "RARE FIND", (190, 140, 255)
        elif tag is None and c.gold < ITEMS[item_id]["price"]:
            tag, tag_col = "CAN'T AFFORD", (230, 110, 110)
        d = _item_row(img, d, [336, y, 944, y + row_h], item_id, tag, tag_col, item_id == selected,
                      "" if tag == "RARE FIND" else f"{ITEMS[item_id]['price']} CR")
        y += row_h + 6
    if hidden:
        d.text((340, min(y + 6, 430)), f"+{hidden} more in the menu (rare finds from fights on foot)",
               font=font(13), anchor="lm", fill=MUTED)
    # speech / detail box
    panel(img, [20, 440, 944, 524], accent=(255, 170, 90), alpha=220)
    d = ImageDraw.Draw(img)
    if selected:
        it = ITEMS[selected]
        d.text((40, 466), it["name"].upper(), font=font(20, bold=True, display=True), anchor="lm",
               fill=tuple(it["color"]))
        d.text((40, 498), fit(d, it["description"], font(17), 880), font=font(17), anchor="lm", fill=WHITE)
    else:
        d.text((40, 466), "KESSLER · CLERK", font=font(20, bold=True, display=True), anchor="lm", fill=(255, 170, 90))
        d.text((40, 498), "\"Weapons, armor, field supplies. Pick something from the menu and I'll pull the specs.\"",
               font=font(17), anchor="lm", fill=WHITE)
    return to_png(img)


def render_gear(c, selected: str | None = None) -> io.BytesIO:
    info = c.class_info
    col = _color(info["sprite"])
    img = _shop_bg().copy()
    img.alpha_composite(Image.new("RGBA", img.size, (10, 12, 30, 120)))
    paste_sprite(img, sprite(info["sprite"], 260), (170, 420), aura=col)
    d = ImageDraw.Draw(img)
    _title(d, "MY GEAR", (24, 32), size=32, anchor="lm", color=(255, 226, 190))
    d.text((940, 35), f"{c.gold:,} CR", font=font(20, bold=True, display=True), anchor="rm", fill=(120, 220, 255))
    # equipped slots
    y = 66
    slot_h = 40  # five slots: weapon, armor, head, hands, feet
    for slot in SLOTS:
        item_id = c.equipped.get(slot)
        label = slot.upper()
        panel(img, [336, y, 944, y + slot_h], accent=tuple(ITEMS[item_id]["color"]) if item_id else (70, 64, 84),
              alpha=215, radius=8)
        d = ImageDraw.Draw(img)
        d.text((350, y + slot_h / 2), label, font=font(13, bold=True, display=True), anchor="lm", fill=MUTED)
        if item_id:
            img.alpha_composite(icon(item_id, 34), (424, y + 3))
            d.text((466, y + slot_h / 2), ITEMS[item_id]["name"].upper(), font=font(16, bold=True, display=True),
                   anchor="lm", fill=WHITE)
            d.text((700, y + slot_h / 2), stat_text(ITEMS[item_id]["stats"]), font=font(13, bold=True),
                   anchor="lm", fill=tuple(ITEMS[item_id]["color"]))
        else:
            d.text((466, y + slot_h / 2), "Empty", font=font(15), anchor="lm", fill=MUTED)
        y += slot_h + 5
    # everything owned
    d.text((340, y + 10), f"BACKPACK ({len(c.gear)})", font=font(15, bold=True, display=True), anchor="lm",
           fill=MUTED)
    y += 24
    if not c.gear:
        d.text((340, y + 20), "Nothing yet. The Outfitter sells weapons and armor.", font=font(16),
               anchor="lm", fill=MUTED)
    rows = c.gear[:2]
    row_h = 40
    for item_id in rows:
        tag, tag_col = _owned_tag(c, item_id)
        x0, x1 = 336, 944
        selected_row = item_id == selected
        it = ITEMS[item_id]
        if selected_row:
            glow(img, [x0, y, x1, y + row_h], tuple(it["color"]), radius=8, strength=0.3)
        panel(img, [x0, y, x1, y + row_h], accent=tuple(it["color"]) if selected_row else (70, 64, 84),
              alpha=210, radius=8)
        d = ImageDraw.Draw(img)
        img.alpha_composite(icon(item_id, 38), (x0 + 6, y + 4))
        d.text((x0 + 54, y + row_h / 2), it["name"].upper(), font=font(16, bold=True, display=True), anchor="lm",
               fill=WHITE)
        d.text((x0 + 250, y + row_h / 2), stat_text(it["stats"]), font=font(13, bold=True), anchor="lm",
               fill=tuple(it["color"]))
        if tag == "EQUIPPED":
            chip(d, (x1 - 110, y + row_h / 2 - 11), tag, tag_col, font(12, bold=True))
        y += row_h + 5
    if len(c.gear) > len(rows):
        d.text((340, y + 8), f"+{len(c.gear) - len(rows)} more in the menu", font=font(14), anchor="lm", fill=MUTED)
    # totals: base stats + gear
    bonus = c.gear_bonus()
    s = c.stats()
    panel(img, [20, 440, 944, 524], accent=col, alpha=220)
    d = ImageDraw.Draw(img)
    x = 34
    for k in STAT_LABELS:
        pct = "%" if k in PCT_STATS else ""
        d.text((x, 462), STAT_LABELS[k], font=font(12, bold=True, display=True), anchor="lm", fill=MUTED)
        d.text((x, 492), f"{s[k]}{pct}", font=font(20, bold=True, display=True), anchor="lm", fill=WHITE)
        if bonus.get(k):
            v = bonus[k]
            d.text((x, 514), f"{'+' if v > 0 else ''}{v}{pct} gear", font=font(11, bold=True), anchor="lm",
                   fill=(120, 240, 150) if v > 0 else (240, 120, 120))
        x += 91
    return to_png(img)
