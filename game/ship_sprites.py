"""Ships for the battle pictures, drawn like the other sprites: vector shapes on a 100x100 grid (supersampled by
art.S), facing right. Each drawer takes (draw, colour, size): size 1 (frigate) to 5 (titan / dreadnought) adds
length, guns and superstructure, so a battleship reads as bigger than a frigate in the same slot.

Player hulls use their hull shape (runner, hauler, barge, explorer, frigate) or, for faction warships, the faction
(concord: armoured blocks, compact: swept wings, covenant: cathedral spires). Enemy ships: ship_pirate (Reavers),
ship_drone (rogue drones), ship_scav (scavengers), ship_sleeper (Sleepers), ship_xeno (Xeno).
"""
from .art import S, mix, shade

WINDOW = (255, 236, 170)
GLASS = (150, 220, 255)


def _p(pts):
    return [(x * S, y * S) for x, y in pts]


def _r(box):
    return [v * S for v in box]


def _engine(d, x, y, r, col=(255, 160, 60)):
    """An engine nozzle with its glow, pointing left."""
    d.ellipse(_r([x - r * 2.2, y - r * 1.3, x + r * 0.4, y + r * 1.3]), fill=mix(col, (0, 0, 0), 0.55))
    d.ellipse(_r([x - r * 1.6, y - r, x + r * 0.2, y + r]), fill=col)
    d.ellipse(_r([x - r * 0.9, y - r * 0.5, x, y + r * 0.5]), fill=mix(col, (255, 255, 255), 0.7))


def _turret(d, x, y, c, r=2.6, up=True):
    d.ellipse(_r([x - r, y - r, x + r, y + r]), fill=shade(c, 0.55))
    dy = -r * 0.4 if up else r * 0.4
    d.line(_p([(x, y + dy), (x + r * 2.6, y + dy)]), fill=shade(c, 0.4), width=int(1.4 * S))


def _windows(d, x0, x1, y, n, col=WINDOW):
    for i in range(n):
        x = x0 + (x1 - x0) * (i + 0.5) / n
        d.rectangle(_r([x - 0.8, y - 0.6, x + 0.8, y + 0.6]), fill=col)


# ---------------------------------------------------------------- player hulls without a faction
def runner(d, c, size=1):
    """Rustwing / Skiff: a small patched-up runner."""
    _engine(d, 14, 52, 4)
    d.polygon(_p([(34, 58), (52, 58), (36, 76), (24, 76)]), fill=shade(c, 0.6))  # lower wing
    d.polygon(_p([(12, 46), (32, 38), (70, 40), (92, 52), (70, 62), (30, 64), (12, 58)]), fill=c)
    d.polygon(_p([(30, 40), (42, 26), (52, 26), (50, 40)]), fill=shade(c, 0.8))  # fin
    d.polygon(_p([(32, 52), (70, 52), (90, 52), (70, 62), (30, 64)]), fill=shade(c, 0.75))
    d.rectangle(_r([38, 44, 46, 50]), fill=shade(c, 1.2))  # patches
    d.rectangle(_r([52, 54, 58, 59]), fill=(150, 110, 80))
    d.ellipse(_r([66, 44, 80, 51]), fill=GLASS)
    _turret(d, 56, 41, c)


def hauler(d, c, size=1):
    """Haulers: a cab pulling cargo pods. Transports add a second deck, freighters a third and more engines."""
    top, bot = 44 - size * 5, 62 + size * 5
    x0 = 14 - size * 3
    for k in range(size + 1):
        _engine(d, x0, top + 5 + k * (bot - top - 10) / max(1, size), 3 + size * 0.5)
    d.rounded_rectangle(_r([x0, top, 80, bot]), radius=3 * S, fill=shade(c, 0.85))
    rows = size
    for r in range(rows):  # cargo pods
        y0 = top + 3 + r * (bot - top - 6) / rows
        y1 = top + 3 + (r + 1) * (bot - top - 6) / rows - 2
        for x in range(int(x0) + 6, 76, 11):
            d.rounded_rectangle(_r([x, y0, x + 9, y1]), radius=1 * S, fill=mix(c, (150, 120, 80), 0.25 + 0.15 * r))
    d.polygon(_p([(78, top + 2), (90, top + 6), (96, 53), (90, bot - 6), (78, bot - 2)]), fill=c)  # cab
    d.polygon(_p([(84, top + 8), (91, top + 11), (92, 53), (84, 53)]), fill=GLASS)


def barge(d, c, size=1):
    _engine(d, 14, 54, 5)
    d.polygon(_p([(14, 44), (40, 34), (64, 36), (72, 48), (72, 62), (60, 72), (36, 74), (14, 64)]), fill=c)
    arms = [42, 66] + ([54] if size >= 2 else []) + ([36, 72] if size >= 3 else [])
    for y in arms:  # strip-miner arms
        ty = y + (8 if y < 50 else -8 if y > 58 else 0)
        d.line(_p([(60, y), (92, ty)]), fill=shade(c, 0.5), width=3 * S)
        d.ellipse(_r([88, ty - 3, 95, ty + 3]), fill=(255, 190, 90))
    h = 12 + size * 5  # bridge
    d.rounded_rectangle(_r([30 - size * 2, 40 - h, 54, 40]), radius=2 * S, fill=shade(c, 0.8))
    _windows(d, 32 - size * 2, 52, 40 - h + 4, 2 + size)
    d.ellipse(_r([46, 31, 53, 36]), fill=GLASS)
    if size >= 3:  # the refinery stack
        d.rectangle(_r([18, 22, 26, 44]), fill=shade(c, 0.6))
        d.ellipse(_r([16, 18, 28, 26]), fill=(255, 150, 80))
    d.line(_p([(20, 54), (68, 54)]), fill=shade(c, 0.6), width=S)
    _windows(d, 22, 60, 60, 5)


def explorer(d, c, size=1):
    _engine(d, 16, 54, 3.5, (120, 200, 255))
    d.polygon(_p([(16, 50), (40, 44), (84, 50), (96, 54), (84, 58), (40, 64), (16, 58)]), fill=c)
    d.polygon(_p([(36, 46), (50, 30), (56, 30), (52, 47)]), fill=shade(c, 0.75))  # sensor mast
    w = 8 + size * 4
    d.ellipse(_r([54 - w, 26 - size * 2, 54 + w, 32]), fill=shade(c, 1.2), outline=shade(c, 0.5))  # dish
    for k in range(size):  # rings
        d.arc(_r([24 - k * 6, 38 - k * 5, 60 + k * 6, 70 + k * 5]), 200, 340, fill=mix(c, (120, 200, 255), 0.6),
              width=int(1.6 * S))
    d.ellipse(_r([72, 50, 84, 56]), fill=GLASS)


def frigate(d, c, size=1):
    """The T1 assault frigate (Lancer): a plain arrowhead with two guns."""
    _engine(d, 12, 46, 3.5)
    _engine(d, 12, 60, 3.5)
    d.polygon(_p([(30, 60), (54, 62), (34, 80), (22, 80)]), fill=shade(c, 0.6))
    d.polygon(_p([(12, 42), (56, 36), (96, 53), (56, 70), (12, 64)]), fill=c)
    d.polygon(_p([(30, 46), (34, 28), (44, 28), (50, 40)]), fill=shade(c, 0.8))
    d.polygon(_p([(12, 53), (96, 53), (56, 70), (12, 64)]), fill=shade(c, 0.78))
    d.ellipse(_r([68, 47, 80, 53]), fill=GLASS)
    _turret(d, 46, 42, c)
    _turret(d, 58, 44, c)


# ---------------------------------------------------------------- faction warships, frigate (1) to titan (5)
def concord(d, c, size=1):
    """Concord: heavy armoured slabs, blue-white, rows of turrets and lit windows. Bigger = longer and taller."""
    length = 60 + size * 7
    x0, x1 = 50 - length / 2, 50 + length / 2
    top, bot = 46 - size * 3, 60 + size * 3
    for y in (top + 4, bot - 4):
        _engine(d, x0 + 2, y, 3 + size * 0.5, (120, 190, 255))
    d.polygon(_p([(x0, top), (x1 - 12, top - 2), (x1 + 2, (top + bot) / 2), (x1 - 12, bot + 2), (x0, bot)]), fill=c)
    d.polygon(_p([(x0, (top + bot) / 2), (x1 + 2, (top + bot) / 2), (x1 - 12, bot + 2), (x0, bot)]),
              fill=shade(c, 0.78))
    for i in range(1, 3 + size):  # armour plate seams
        x = x0 + (x1 - x0 - 12) * i / (3 + size)
        d.line(_p([(x, top + 1), (x, bot - 1)]), fill=shade(c, 0.6), width=S)
    _windows(d, x0 + 6, x1 - 16, (top + bot) / 2 + 4, 4 + size * 2)
    if size >= 2:  # superstructure
        h = 6 + size * 3
        d.polygon(_p([(x0 + 10, top), (x0 + 16, top - h), (x0 + 34, top - h), (x0 + 40, top)]), fill=shade(c, 0.88))
        _windows(d, x0 + 18, x0 + 32, top - h + 3, 3)
    for i in range(min(6, size + 1)):  # turrets along the spine
        _turret(d, x0 + 18 + i * (length - 30) / max(1, size + 1), top + 1, c)
    if size >= 5:  # titan: the doomsday core
        cx, cy = x1 - 22, (top + bot) / 2
        d.ellipse(_r([cx - 7, cy - 7, cx + 7, cy + 7]), fill=(120, 220, 255))
        d.ellipse(_r([cx - 3.5, cy - 3.5, cx + 3.5, cy + 3.5]), fill=(240, 255, 255))
    d.polygon(_p([(x1 - 14, top + 3), (x1 - 4, (top + bot) / 2 - 1), (x1 - 14, (top + bot) / 2 - 1)]), fill=GLASS)


def compact(d, c, size=1):
    """Compact: fast and sleek, long swept wings, engine pods. Bigger = more wings and pods."""
    length = 54 + size * 9
    x0, x1 = 50 - length / 2, 50 + length / 2
    half = 3 + size * 1.6  # body thickness
    span = 16 + size * 5  # wing length
    for k in range(min(3, 1 + (size - 1) // 2)):  # wing pairs
        off = k * 10
        d.polygon(_p([(x0 + 18 + off, 54 - half), (x0 + 30 + off, 54 - half), (x0 + 6 + off, 54 - span + off * 0.4),
                      (x0 + off, 54 - span + off * 0.4)]), fill=shade(c, 0.7 + 0.1 * k))
        d.polygon(_p([(x0 + 18 + off, 54 + half), (x0 + 30 + off, 54 + half), (x0 + 6 + off, 54 + span - off * 0.4),
                      (x0 + off, 54 + span - off * 0.4)]), fill=shade(c, 0.55 + 0.1 * k))
    _engine(d, x0 + 2, 54, 3 + size * 0.8, (255, 120, 200))
    d.polygon(_p([(x0, 54 - half), (x0 + 20, 54 - half - 3), (x1 - 10, 54 - half + 1), (x1 + 2, 54),
                  (x1 - 10, 54 + half - 1), (x0 + 20, 54 + half + 3), (x0, 54 + half)]), fill=c)
    d.line(_p([(x0 + 6, 54), (x1 - 4, 54)]), fill=shade(c, 1.25), width=S)
    for k in range(min(4, size)):  # engine pods on the wings
        y = 54 - span * 0.75 + k * 2 if k % 2 == 0 else 54 + span * 0.75 - k * 2
        d.rounded_rectangle(_r([x0 + 4 + k * 5, y - 2.5, x0 + 18 + k * 5, y + 2.5]), radius=S, fill=shade(c, 0.9))
        _engine(d, x0 + 4 + k * 5, y, 2, (255, 120, 200))
    d.ellipse(_r([x1 - 18, 51, x1 - 6, 57]), fill=GLASS)
    for i in range(min(4, size)):
        _turret(d, x0 + 30 + i * 8, 54 - half - 1, c, r=2.2)


def covenant(d, c, size=1):
    """Covenant: a flying cathedral, gold and ember, spires rising from the hull. Bigger = more and taller spires."""
    length = 58 + size * 7
    x0, x1 = 50 - length / 2, 50 + length / 2
    ember = (255, 140, 60)
    _engine(d, x0 + 2, 60, 4 + size * 0.5, ember)
    d.polygon(_p([(x0, 52), (x0 + 10, 46), (x1 - 8, 48), (x1 + 2, 58), (x1 - 8, 70), (x0 + 10, 72), (x0, 66)]), fill=c)
    d.polygon(_p([(x0, 59), (x1 + 2, 58), (x1 - 8, 70), (x0 + 10, 72), (x0, 66)]), fill=shade(c, 0.75))
    n = 1 + size
    for i in range(n):  # spires
        x = x0 + 12 + i * (length - 26) / max(1, n - 1) if n > 1 else 50
        h = 10 + size * 3 + (6 if i == n // 2 else 0)
        d.polygon(_p([(x - 4, 48), (x, 48 - h), (x + 4, 48)]), fill=shade(c, 0.9))
        d.line(_p([(x, 48 - h), (x, 46 - h - 3)]), fill=ember, width=S)
        d.rectangle(_r([x - 1, 40, x + 1, 44]), fill=ember)
    _windows(d, x0 + 8, x1 - 12, 63, 4 + size * 2, ember)
    d.ellipse(_r([x1 - 14, 54, x1 - 4, 60]), fill=(255, 200, 120))
    if size >= 5:  # titan: a burning halo
        d.arc(_r([30, 14, 70, 54]), 0, 360, fill=ember, width=2 * S)


# ---------------------------------------------------------------- enemy ships
def ship_pirate(d, c, size=1):
    """Reavers: jagged black hulls daubed red, spikes and a red eye. Bigger = longer, more spikes and guns."""
    dark = (40, 34, 38)
    length = 56 + size * 8
    x0, x1 = 50 - length / 2, 50 + length / 2
    _engine(d, x0 + 2, 54, 3.5 + size * 0.5, (255, 90, 60))
    for i in range(2 + size):  # spikes
        x = x0 + 10 + i * (length - 22) / (1 + size)
        d.polygon(_p([(x - 3, 47), (x - 8, 30 - size), (x + 4, 47)]), fill=shade(c, 0.7))
        d.polygon(_p([(x - 3, 61), (x - 9, 78 + size), (x + 4, 61)]), fill=shade(c, 0.5))
    d.polygon(_p([(x0, 46), (x0 + 16, 42), (x1 - 14, 44), (x1 + 2, 50), (x1 - 4, 54), (x1 + 2, 58), (x1 - 14, 64),
                  (x0 + 16, 66), (x0, 62)]), fill=dark)
    d.polygon(_p([(x0 + 8, 45), (x1 - 18, 46), (x1 - 8, 51), (x0 + 14, 51)]), fill=c)  # war paint
    d.polygon(_p([(x0 + 18, 60), (x1 - 22, 60), (x1 - 30, 63)]), fill=shade(c, 0.8))
    d.ellipse(_r([x1 - 14, 50, x1 - 6, 56]), fill=(255, 50, 40))
    d.ellipse(_r([x1 - 12, 51.5, x1 - 9, 54]), fill=(255, 220, 200))
    for i in range(min(4, size)):
        _turret(d, x0 + 22 + i * 9, 44, (150, 60, 60))


def ship_drone(d, c, size=1):
    """Rogue drones: a red-eyed core with blade limbs. Bigger ones are carriers with hangar bays and escorts."""
    if size >= 3:  # hive carrier / mothership: a ribbed body with bays
        d.ellipse(_r([14, 34, 78, 74]), fill=shade(c, 0.5))
        d.ellipse(_r([18, 37, 74, 71]), fill=shade(c, 0.75))
        for x in range(24, 70, 9):
            d.arc(_r([x - 6, 37, x + 6, 71]), 270, 90, fill=shade(c, 0.45), width=S)
            d.rectangle(_r([x - 2, 52, x + 2, 56]), fill=(255, 120, 80))
        for k in range(size - 2):  # escorts
            y = 22 + k * 52
            d.ellipse(_r([74, y, 86, y + 10]), fill=c)
            d.ellipse(_r([79, y + 3, 83, y + 7]), fill=(255, 70, 60))
    cx, cy = (78, 54) if size >= 3 else (52, 54)
    r = 9 if size >= 3 else 14
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):  # blade limbs
        d.polygon(_p([(cx + dx * r * 0.6, cy + dy * r * 0.6), (cx + dx * r * 2.6, cy + dy * r * 1.6),
                      (cx + dx * r * 2.3, cy + dy * r * 2.1)]), fill=shade(c, 0.6))
    d.ellipse(_r([cx - r, cy - r, cx + r, cy + r]), fill=c)
    d.ellipse(_r([cx - r * 0.55, cy - r * 0.55, cx + r * 0.55, cy + r * 0.55]), fill=(30, 30, 40))
    d.ellipse(_r([cx - r * 0.3, cy - r * 0.3, cx + r * 0.3, cy + r * 0.3]), fill=(255, 70, 60))


def ship_scav(d, c, size=1):
    """Scavengers: a cobbled hull of mismatched plates and a salvage crane."""
    _engine(d, 14, 52, 3.5)
    _engine(d, 18, 64, 2.5, (255, 200, 90))
    d.polygon(_p([(14, 44), (40, 38), (76, 42), (90, 54), (74, 66), (36, 70), (14, 62)]), fill=c)
    for box, k in (([24, 42, 38, 52], 0.7), ([42, 56, 58, 66], 1.15), ([60, 44, 72, 52], 0.6), ([30, 58, 40, 66], 0.85)):
        d.rectangle(_r(box), fill=shade(c, k))
    d.line(_p([(50, 40), (60, 22), (86, 26)]), fill=(90, 90, 100), width=2 * S)  # crane
    d.line(_p([(86, 26), (86, 36)]), fill=(90, 90, 100), width=S)
    d.polygon(_p([(82, 36), (90, 36), (86, 41)]), fill=(200, 200, 210))
    d.ellipse(_r([74, 49, 84, 55]), fill=GLASS)


def ship_sleeper(d, c, size=1):
    """Sleepers: smooth ancient hulls with glowing seams and halo rings. Bigger = more rings and orbs."""
    glow_c = mix(c, (255, 255, 255), 0.45)
    length = 52 + size * 8
    x0, x1 = 50 - length / 2, 50 + length / 2
    for k in range(min(3, size)):  # halo rings
        w = 18 + k * 8
        d.ellipse(_r([50 - w / 2, 54 - w, 50 + w / 2, 54 + w]), outline=shade(c, 0.8 - 0.1 * k), width=2 * S)
    d.ellipse(_r([x0, 44, x1, 64]), fill=(40, 52, 58))
    d.ellipse(_r([x0 + 3, 46, x1 - 3, 60]), fill=(62, 80, 88))
    d.line(_p([(x0 + 6, 54), (x1 - 4, 54)]), fill=glow_c, width=int(1.6 * S))
    for i in range(2 + size):
        x = x0 + 8 + i * (length - 16) / (1 + size)
        d.line(_p([(x, 47), (x + 3, 61)]), fill=c, width=S)
    d.ellipse(_r([x1 - 12, 50, x1 - 3, 58]), fill=glow_c)
    for k in range(max(0, size - 2)):  # orbiting orbs
        ox, oy = 50 + (k - 0.5) * 30, 30 + k * 46
        d.ellipse(_r([ox - 4, oy - 4, ox + 4, oy + 4]), fill=c)
        d.ellipse(_r([ox - 1.5, oy - 1.5, ox + 1.5, oy + 1.5]), fill=(240, 255, 255))


def ship_xeno(d, c, size=1):
    """Xeno warships: grown, not built. A chitin carapace over a glowing gut, tendrils trailing behind, and spore
    sacs along the back. Bigger = longer, more plates, more sacs; the biggest drag a halo of spores."""
    glow_c = mix(c, (255, 255, 255), 0.5)
    length = 50 + size * 9
    x0, x1 = 50 - length / 2, 50 + length / 2
    for k in range(2 + size):  # trailing tendrils
        y = 46 + k * 14 / (1 + size)
        d.line(_p([(x0 + 6, y + 2), (x0 - 4, y - 4 + k * 3), (x0 - 10, y + 6)]), fill=shade(c, 0.45), width=int(1.4 * S))
    d.ellipse(_r([x0, 40 - size, x1, 68 + size]), fill=shade(c, 0.35))  # body
    d.ellipse(_r([x0 + 6, 48, x1 - 8, 60]), fill=glow_c)  # glowing gut
    for i in range(2 + size):  # carapace plates
        x = x0 + 4 + i * (length - 12) / (1 + size)
        d.chord(_r([x, 36 - size, x + 16, 58]), 180, 360, fill=shade(c, 0.6 + 0.08 * (i % 2)))
        d.chord(_r([x, 54, x + 16, 72 + size]), 0, 180, fill=shade(c, 0.5))
    for i in range(min(4, size)):  # spore sacs
        x = x0 + 14 + i * 10
        d.ellipse(_r([x - 3, 34 - size - 3, x + 3, 34 - size + 3]), fill=c)
        d.ellipse(_r([x - 1.2, 34 - size - 1.2, x + 1.2, 34 - size + 1.2]), fill=glow_c)
    d.polygon(_p([(x1 - 6, 48), (x1 + 6, 50), (x1 + 2, 54), (x1 + 6, 58), (x1 - 6, 60)]), fill=shade(c, 0.55))  # maw
    d.ellipse(_r([x1 - 10, 51, x1 - 4, 57]), fill=(255, 240, 120))
    if size >= 5:  # a halo of spores
        for k in range(8):
            ox, oy = 50 + 40 * ((k % 4) - 1.5) / 1.5, 18 + (k // 4) * 70
            d.ellipse(_r([ox - 2.5, oy - 2.5, ox + 2.5, oy + 2.5]), fill=glow_c)


SHIP_SHAPES = {"runner": runner, "hauler": hauler, "barge": barge, "explorer": explorer, "frigate": frigate,
               "concord": concord, "compact": compact, "covenant": covenant,
               "ship_pirate": ship_pirate, "ship_drone": ship_drone, "ship_scav": ship_scav,
               "ship_sleeper": ship_sleeper, "ship_xeno": ship_xeno}
