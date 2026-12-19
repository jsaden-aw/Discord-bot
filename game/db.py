"""Saves characters in a SQLite file (game.db by default)."""
import json
import sqlite3

from .character import RESET_V3_SHARE, SP_VERSION, Character, xp_to_next
from .data import CLASSES, ITEMS, LEGACY_TREE, LICENSE_PRICES_V3, PROFESSIONS_RAW, SHIP_BOARD_V1, SYSTEMS
from .professions import (ensure_free_prof_nodes, ensure_free_ship_nodes, migrate_professions, migrate_ship_board,
                          refund_license_prices)
LP_SCALE_V2 = 100  # unspent LP from before license costs were ×100
from .skilltree import TREE


def legacy_refund(saved: list[str], cls: str) -> int:
    """AP spent on nodes of the old 37-node grid (which no longer exist), handed back.

    The class's old start node was free, so it isn't refunded. Once the character is saved again the old
    node ids are gone, so this only ever pays out once.
    """
    start = CLASSES[cls].get("legacy_start")
    costs, old = LEGACY_TREE["costs"], LEGACY_TREE["nodes"]
    return sum(costs[old[n]["kind"]] for n in saved if n in old and n not in TREE.nodes and n != start)


class Database:
    def __init__(self, path: str = "game.db"):
        self.conn = sqlite3.connect(path)
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS characters (
                user_id  INTEGER PRIMARY KEY,
                name     TEXT NOT NULL,
                cls      TEXT NOT NULL,
                level    INTEGER NOT NULL,
                xp       INTEGER NOT NULL,
                ap       INTEGER NOT NULL,
                gold     INTEGER NOT NULL,
                unlocked TEXT NOT NULL
            )"""
        )
        # Who wants an @ping when someone launches a mission, per Discord server.
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS mission_alerts (
                user_id  INTEGER NOT NULL,
                guild_id INTEGER NOT NULL,
                PRIMARY KEY (user_id, guild_id)
            )"""
        )
        # Added later: gear columns, for databases made before the shop existed.
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(characters)")}
        if "gear" not in cols:
            self.conn.execute("ALTER TABLE characters ADD COLUMN gear TEXT NOT NULL DEFAULT '[]'")
        if "equipped" not in cols:
            self.conn.execute("ALTER TABLE characters ADD COLUMN equipped TEXT NOT NULL DEFAULT '{}'")
        if "supplies" not in cols:
            self.conn.execute("ALTER TABLE characters ADD COLUMN supplies TEXT NOT NULL DEFAULT '{}'")
        if "state" not in cols:  # SP, clone, location, ships, cargo, industry, professions, story flags
            self.conn.execute("ALTER TABLE characters ADD COLUMN state TEXT NOT NULL DEFAULT '{}'")
        # Faction influence per system, moved by the guild jobs players finish.
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS influence (
                system  TEXT NOT NULL,
                faction TEXT NOT NULL,
                points  REAL NOT NULL,
                PRIMARY KEY (system, faction)
            )"""
        )
        # Wormhole signatures found by scanning. Shared, so a squad can fly in together.
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS signatures (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                system  TEXT NOT NULL,
                cls     TEXT NOT NULL,
                expires REAL NOT NULL
            )"""
        )
        # How much players have pushed each market's prices (see game/market.py). Fades over time.
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS market_pressure (
                system TEXT NOT NULL,
                item   TEXT NOT NULL,
                value  REAL NOT NULL,
                at     REAL NOT NULL,
                PRIMARY KEY (system, item)
            )"""
        )
        # Wrecks of destroyed ships, with whatever cargo survived. Anyone can loot them until they expire.
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS wrecks (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                system  TEXT NOT NULL,
                name    TEXT NOT NULL,
                items   TEXT NOT NULL,
                expires REAL NOT NULL
            )"""
        )
        # Control towers in wormhole space (game/pos.py): one per pilot, one per moon.
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS towers (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                owner   INTEGER NOT NULL UNIQUE,
                system  TEXT NOT NULL,
                moon    INTEGER NOT NULL,
                state   TEXT NOT NULL,
                UNIQUE (system, moon)
            )"""
        )
        # Characters you're not playing right now (up to MAX_CHARACTERS per Discord account, counting the
        # active one in `characters`). Switching moves rows between the two tables, so everything else in the
        # game keeps finding "your" character by your Discord id.
        self.conn.execute(  # 🕒 when each player last pressed anything (bot.on_interaction)
            "CREATE TABLE IF NOT EXISTS activity (user_id INTEGER PRIMARY KEY, at REAL NOT NULL)")
        self.conn.execute(  # 📊 which buttons get pressed (counts only: /usage), and what each player has tried
            """CREATE TABLE IF NOT EXISTS usage (
                day     INTEGER NOT NULL,
                action  TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                n       INTEGER NOT NULL,
                PRIMARY KEY (day, action, user_id)
            )""")
        self.conn.execute(  # 🌐 browser logins: only a hash of the cookie is kept (web/server.py)
            "CREATE TABLE IF NOT EXISTS web_sessions (sid TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires REAL NOT NULL)")
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS character_slots (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                row     TEXT NOT NULL
            )"""
        )
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS belt_mined (
                system TEXT NOT NULL,
                ore    TEXT NOT NULL,
                day    INTEGER NOT NULL,
                units  INTEGER NOT NULL,
                PRIMARY KEY (system, ore)
            )"""
        )
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS world (
                key  TEXT PRIMARY KEY,
                data TEXT NOT NULL
            )"""
        )
        self.conn.commit()
        self.refresh_control()
        from . import universe as U  # imported here: universe is a heavy module
        U.BELTS = self  # every player mines the same belts
        from . import invasion as INV
        INV.attach(self)  # one world: the Xeno invasion everyone sees
        from . import security as SEC
        SEC.attach(self)  # level 1 security missions are shared by every pilot
        from . import party as PARTY
        PARTY.attach(self)  # parties outlive a restart
        from . import incursion as INC
        INC.attach(self)  # one world: the roaming Xeno incursions
        from . import beacon as BC
        BC.attach(self)  # lit Xeno beacons, visible to everyone in their system
        from . import colony as COL
        COL.attach(self)  # open Xeno colonies

    # ---------------------------------------------------------------- 🕒 who was last active when
    def touch(self, user_id: int, now: float) -> None:
        self.conn.execute("INSERT INTO activity (user_id, at) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET at=excluded.at",
                          (user_id, now))
        self.conn.commit()

    # ---------------------------------------------------------------- 📊 what gets used
    def record_use(self, user_id: int, action: str, now: float) -> None:
        self.conn.execute("INSERT INTO usage (day, action, user_id, n) VALUES (?, ?, ?, 1) "
                          "ON CONFLICT(day, action, user_id) DO UPDATE SET n = n + 1",
                          (int(now // 86400), action[:40], user_id))
        self.conn.commit()

    def tried(self, user_id: int) -> set[str]:
        """Every action this player has ever pressed (Discord names, and web ones as web.<name>)."""
        return {r[0] for r in self.conn.execute("SELECT DISTINCT action FROM usage WHERE user_id = ?", (user_id,))}

    def usage_report(self, days: int, now: float) -> list[tuple[str, int, int]]:
        """(action, presses, players) over the last `days` days, most pressed first."""
        since = int(now // 86400) - days + 1
        return [tuple(r) for r in self.conn.execute(
            "SELECT action, SUM(n), COUNT(DISTINCT user_id) FROM usage WHERE day >= ? GROUP BY action "
            "ORDER BY SUM(n) DESC", (since,))]

    # ---------------------------------------------------------------- 🌐 browser logins
    def web_session_add(self, sid_hash: str, user_id: int, expires: float, now: float) -> None:
        self.conn.execute("DELETE FROM web_sessions WHERE expires < ?", (now,))
        self.conn.execute("INSERT OR REPLACE INTO web_sessions (sid, user_id, expires) VALUES (?, ?, ?)",
                          (sid_hash, user_id, expires))
        self.conn.commit()

    def web_session_user(self, sid_hash: str, now: float) -> int | None:
        row = self.conn.execute("SELECT user_id FROM web_sessions WHERE sid = ? AND expires >= ?",
                                (sid_hash, now)).fetchone()
        return row[0] if row else None

    def web_session_drop(self, sid_hash: str) -> None:
        self.conn.execute("DELETE FROM web_sessions WHERE sid = ?", (sid_hash,))
        self.conn.commit()

    def roster(self) -> list[tuple[int, str, int, float | None]]:
        """(user_id, character name, level, last active or None) for every player, most recent first."""
        rows = self.conn.execute("SELECT c.user_id, c.name, c.level, a.at FROM characters c "
                                 "LEFT JOIN activity a ON a.user_id = c.user_id").fetchall()
        return sorted(rows, key=lambda r: -(r[3] or 0))

    # ---------------------------------------------------------------- shared belt stock (see universe.belt_left)
    def world(self, key: str) -> dict | None:
        """Shared world state (events everyone sees), as saved by set_world."""
        row = self.conn.execute("SELECT data FROM world WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def set_world(self, key: str, data: dict) -> None:
        self.conn.execute("INSERT OR REPLACE INTO world (key, data) VALUES (?, ?)", (key, json.dumps(data)))
        self.conn.commit()

    def mined(self, system: str, ore: str, day: int) -> int:
        row = self.conn.execute("SELECT day, units FROM belt_mined WHERE system = ? AND ore = ?", (system, ore)).fetchone()
        return row[1] if row and row[0] == day else 0

    def add_mined(self, system: str, ore: str, day: int, units: int) -> None:
        total = self.mined(system, ore, day) + units
        self.conn.execute("INSERT INTO belt_mined (system, ore, day, units) VALUES (?, ?, ?, ?) "
                          "ON CONFLICT(system, ore) DO UPDATE SET day = excluded.day, units = excluded.units",
                          (system, ore, day, total))
        self.conn.commit()

    # ---------------------------------------------------------------- character slots
    _COLS = "name, cls, level, xp, ap, gold, unlocked, gear, equipped, supplies, state"

    def benched(self, user_id: int) -> list[dict]:
        """Your other characters: [{id, name, cls, level}], oldest first."""
        rows = self.conn.execute("SELECT id, row FROM character_slots WHERE user_id = ? ORDER BY id",
                                 (user_id,)).fetchall()
        out = []
        for sid, raw in rows:
            r = json.loads(raw)
            out.append({"id": sid, "name": r["name"], "cls": r["cls"], "level": r["level"]})
        return out

    def character_count(self, user_id: int) -> int:
        active = self.conn.execute("SELECT 1 FROM characters WHERE user_id = ?", (user_id,)).fetchone()
        return (1 if active else 0) + len(self.benched(user_id))

    def bench(self, user_id: int) -> bool:
        """Put your active character aside (it keeps everything). Returns False if you had none."""
        cols = self._COLS.split(", ")
        r = self.conn.execute(f"SELECT {self._COLS} FROM characters WHERE user_id = ?", (user_id,)).fetchone()
        if not r:
            return False
        self.conn.execute("INSERT INTO character_slots (user_id, row) VALUES (?, ?)",
                          (user_id, json.dumps(dict(zip(cols, r)))))
        self.conn.execute("DELETE FROM characters WHERE user_id = ?", (user_id,))
        self.conn.commit()
        return True

    def switch_to(self, user_id: int, slot_id: int) -> bool:
        """Bench the active character and play the one in slot_id instead."""
        r = self.conn.execute("SELECT row FROM character_slots WHERE id = ? AND user_id = ?",
                              (slot_id, user_id)).fetchone()
        if not r:
            return False
        self.bench(user_id)
        row = json.loads(r[0])
        cols = self._COLS.split(", ")
        self.conn.execute(f"INSERT INTO characters (user_id, {self._COLS}) VALUES (?{', ?' * len(cols)})",
                          (user_id, *[row[k] for k in cols]))
        self.conn.execute("DELETE FROM character_slots WHERE id = ?", (slot_id,))
        self.conn.commit()
        return True

    def alerts_on(self, user_id: int, guild_id: int) -> bool:
        return self.conn.execute("SELECT 1 FROM mission_alerts WHERE user_id = ? AND guild_id = ?",
                                 (user_id, guild_id)).fetchone() is not None

    def set_alerts(self, user_id: int, guild_id: int, on: bool) -> None:
        if on:
            self.conn.execute("INSERT OR IGNORE INTO mission_alerts (user_id, guild_id) VALUES (?, ?)",
                              (user_id, guild_id))
        else:
            self.conn.execute("DELETE FROM mission_alerts WHERE user_id = ? AND guild_id = ?", (user_id, guild_id))
        self.conn.commit()

    def alert_users(self, guild_id: int) -> list[int]:
        rows = self.conn.execute("SELECT user_id FROM mission_alerts WHERE guild_id = ?", (guild_id,)).fetchall()
        return [r[0] for r in rows]

    def get(self, user_id: int) -> Character | None:
        row = self.conn.execute(
            "SELECT user_id, name, cls, level, xp, ap, gold, unlocked, gear, equipped, supplies, state "
            "FROM characters WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if not row:
            return None
        uid, name, cls, level, xp, ap, gold, unlocked, gear, equipped, supplies, state = row
        if cls not in CLASSES:  # saved under a class that no longer exists: treat as no character
            return None
        saved = json.loads(unlocked)
        ap += legacy_refund(saved, cls)
        nodes = {n for n in saved if n in TREE.nodes} | {CLASSES[cls]["keystone"]}
        owned = [i for i in json.loads(gear) if i in ITEMS]  # skip items that were removed from the shop
        worn = {slot: i for slot, i in json.loads(equipped).items() if i in owned}
        bag = {i: int(n) for i, n in json.loads(supplies).items() if i in ITEMS and int(n) > 0}
        c = Character(uid, name, cls, level, xp, ap, gold, nodes, owned, worn, bag)
        state = json.loads(state or "{}")
        if state.get("lp_v", 1) < 2:  # saved when nodes cost 1-8 LP: scale unspent LP to the new prices
            c.ap *= LP_SCALE_V2
            state["lp_v"] = 2
        if "clone" not in state:  # made before clones existed
            state["clone"] = {"station": "port_calder"}
        if state["clone"].get("station") in SYSTEMS:  # older saves kept a system, not a station
            state["clone"]["station"] = SYSTEMS[state["clone"]["station"]]["stations"][0]["id"]
        if "docked" not in state and not str(state.get("location", "teshra")).startswith("wh-"):
            loc = state.get("location", "teshra")
            state["docked"] = SYSTEMS.get(loc, SYSTEMS["teshra"])["stations"][0]["id"]
        c.load_state(state)
        if state.get("sp_v", 1) < 2:  # injected levels and the old board prices: refund, then re-derive
            c.sp += sum(xp_to_next(lv) for lv in range(1, c.level)) + c.xp  # the SP you injected into levels
            c.clone = {"station": c.clone.get("station", "port_calder"), "insured": 0,
                       **({"pos": c.clone["pos"]} if c.clone.get("pos") else {})}
            c.sp_v = 2
            c.sync_level()
        if state.get("sp_v", 1) < 3:  # SP was paid out far too fast: reset the board once, refunding a third
            start = CLASSES[c.cls]["keystone"]
            spent = sum(TREE.cost(n) for n in c.unlocked if n != start)
            back = round(spent * RESET_V3_SHARE)
            c.sp += back
            c.unlocked = {start}
            c.flags["board_paid"] = 0
            c.sp_v = 3
            c.sync_level()
            if spent:
                c.flags["notice"] = (
                    f"🔄 **Skill board reset.** SP was paid out far too fast, so every board has been reset: you got "
                    f"back **{back:,} SP** (a third of the {spent:,} you'd spent) on top of what you had. Squads now pay "
                    "×1.25 to ×1.75 each, and nodes cost more the further they are from your class's start.")
        bought_at_v3 = c.lp_v == 3  # older saves never paid v3 prices: their licenses were granted, not bought
        if c.lp_v < 3:  # the first ship board: per-hull and per-part licenses now
            migrate_ship_board(c, SHIP_BOARD_V1)
            c.lp_v = 3
        if c.lp_v < 4:  # the License board got cheaper: refund what you overpaid
            back = refund_license_prices(c, LICENSE_PRICES_V3) if bought_at_v3 else 0
            c.lp_v = 4
            if back:
                c.flags["notice"] = (c.flags.get("notice", "") + (
                    f"\n🚀 **License board revamp.** Licenses are cheaper now, so you got back **{back:,} LP** you'd "
                    "overpaid. There are new ranked skills too (buy them up to 5 times).")).strip()
        ensure_free_ship_nodes(c)
        if state.get("pp_v", 1) < 2:  # nine small boards, each with its own PP: one board and one pool now
            c.pp = 0
            back = migrate_professions(c, PROFESSIONS_RAW)
            c.pp += 200
            c.pp_v = 2
            c.flags["notice"] = (c.flags.get("notice", "") + (
                f"\n🛠️ **New Profession board.** One board for all nine professions and one PP pool. Everything you "
                f"had on the old boards came back as **{back + 200:,} PP** to spend again. PP now only comes from "
                "jobs you're hired for; doing the work raises your rank, and the deeper nodes need a rank.")).strip()
        ensure_free_prof_nodes(c)
        if c.mining:  # a timed mining run from before the mining mini-game: pay it out and drop it
            from . import universe as U  # imported here: universe is a heavy module
            note = U.finish_old_run(c)
            if note:
                c.flags["notice"] = (c.flags.get("notice", "") + "\n" + note).strip()
            self.save(c)
        return c

    # ---------------------------------------------------------------- faction influence
    def influence(self, system: str) -> dict[str, float]:
        pts = dict(SYSTEMS[system].get("influence", {})) if system in SYSTEMS else {}
        for f, p in self.conn.execute("SELECT faction, points FROM influence WHERE system = ?", (system,)):
            pts[f] = p
        return pts

    def add_influence(self, system: str, faction: str, delta: float) -> None:
        pts = self.influence(system)
        new = max(0.0, pts.get(faction, 0) + delta)
        self.conn.execute("INSERT INTO influence (system, faction, points) VALUES (?, ?, ?) "
                          "ON CONFLICT(system, faction) DO UPDATE SET points = excluded.points", (system, faction, new))
        self.conn.commit()
        self.refresh_control(system)

    def refresh_control(self, system: str | None = None) -> None:
        """Keep game.universe.CONTROL (who holds each system) in step with the influence table."""
        from . import universe as U  # imported here: universe is a heavy module
        for sid in [system] if system else SYSTEMS:
            U.CONTROL[sid] = U.controller(self.influence(sid))

    # ---------------------------------------------------------------- 🏪 Exchange listings (game/exchange.py)
    def _listings_table(self) -> None:
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS listings (
                id     INTEGER PRIMARY KEY AUTOINCREMENT,
                seller INTEGER NOT NULL,
                region TEXT NOT NULL,
                body   TEXT NOT NULL
            )""")

    def add_listing(self, x: dict) -> dict:
        self._listings_table()
        cur = self.conn.execute("INSERT INTO listings (seller, region, body) VALUES (?, ?, ?)",
                                (x["seller"], x["region"], json.dumps(x)))
        self.conn.commit()
        x["id"] = cur.lastrowid
        return x

    def _rows(self, where: str, args: tuple) -> list[dict]:
        self._listings_table()
        return [dict(json.loads(body), id=i) for i, body in
                self.conn.execute(f"SELECT id, body FROM listings WHERE {where} ORDER BY id", args)]

    def listings(self, region: str) -> list[dict]:
        return self._rows("region = ?", (region,))

    def listings_of(self, seller: int) -> list[dict]:
        return self._rows("seller = ?", (seller,))

    def listing(self, listing_id) -> dict | None:
        try:
            listing_id = int(listing_id)
        except (TypeError, ValueError):
            return None
        rows = self._rows("id = ?", (listing_id,))
        return rows[0] if rows else None

    def save_listing(self, x: dict) -> None:
        self.conn.execute("UPDATE listings SET body = ? WHERE id = ?", (json.dumps(x), x["id"]))
        self.conn.commit()

    def delete_listing(self, listing_id: int) -> None:
        self.conn.execute("DELETE FROM listings WHERE id = ?", (listing_id,))
        self.conn.commit()

    # ---------------------------------------------------------------- 🤝 direct trades (game/trading.py)
    def _trades_table(self) -> None:
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS trades (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                from_id INTEGER NOT NULL,
                to_id   INTEGER NOT NULL,
                body    TEXT NOT NULL
            )""")

    def add_trade(self, t: dict) -> dict:
        self._trades_table()
        cur = self.conn.execute("INSERT INTO trades (from_id, to_id, body) VALUES (?, ?, ?)",
                                (t["from_id"], t["to_id"], json.dumps(t)))
        self.conn.commit()
        t["id"] = cur.lastrowid
        return t

    def trades_of(self, user_id: int) -> list[dict]:
        """Offers you made or got."""
        self._trades_table()
        return [dict(json.loads(body), id=i) for i, body in self.conn.execute(
            "SELECT id, body FROM trades WHERE from_id = ? OR to_id = ? ORDER BY id", (user_id, user_id))]

    def trade(self, trade_id) -> dict | None:
        self._trades_table()
        try:
            trade_id = int(trade_id)
        except (TypeError, ValueError):
            return None
        row = self.conn.execute("SELECT id, body FROM trades WHERE id = ?", (trade_id,)).fetchone()
        return dict(json.loads(row[1]), id=row[0]) if row else None

    def delete_trade(self, trade_id: int) -> None:
        self.conn.execute("DELETE FROM trades WHERE id = ?", (trade_id,))
        self.conn.commit()

    def save(self, c: Character) -> None:
        self.conn.execute(
            """INSERT INTO characters (user_id, name, cls, level, xp, ap, gold, unlocked, gear, equipped, supplies, state)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET
                 name=excluded.name, cls=excluded.cls, level=excluded.level, xp=excluded.xp,
                 ap=excluded.ap, gold=excluded.gold, unlocked=excluded.unlocked,
                 gear=excluded.gear, equipped=excluded.equipped, supplies=excluded.supplies,
                 state=excluded.state""",
            (c.user_id, c.name, c.cls, c.level, c.xp, c.ap, c.gold, json.dumps(sorted(c.unlocked)),
             json.dumps(c.gear), json.dumps(c.equipped), json.dumps(c.supplies), json.dumps(c.to_state())),
        )
        self.conn.commit()

    # ---------------------------------------------------------------- wormhole signatures
    def add_signature(self, sig: dict) -> dict:
        cur = self.conn.execute("INSERT INTO signatures (system, cls, expires) VALUES (?, ?, ?)",
                                (sig["system"], sig["cls"], sig["expires"]))
        self.conn.commit()
        return dict(sig, id=cur.lastrowid)

    def signatures(self, system: str, now: float) -> list[dict]:
        self.conn.execute("DELETE FROM signatures WHERE expires <= ?", (now,))
        self.conn.commit()
        rows = self.conn.execute("SELECT id, system, cls, expires FROM signatures WHERE system = ? ORDER BY expires",
                                 (system,)).fetchall()
        return [{"id": i, "system": s, "cls": c, "expires": e} for i, s, c, e in rows]

    def signature(self, sig_id: int) -> dict | None:
        r = self.conn.execute("SELECT id, system, cls, expires FROM signatures WHERE id = ?", (sig_id,)).fetchone()
        return {"id": r[0], "system": r[1], "cls": r[2], "expires": r[3]} if r else None

    # ---------------------------------------------------------------- market pressure
    @property
    def book(self) -> "PressureBook":
        """Price pressure from player trades, in the get/add shape game/market.py expects."""
        return PressureBook(self.conn)

    # ---------------------------------------------------------------- wrecks
    def add_wreck(self, wreck: dict) -> dict:
        cur = self.conn.execute("INSERT INTO wrecks (system, name, items, expires) VALUES (?, ?, ?, ?)",
                                (wreck["system"], wreck["name"], json.dumps(wreck["items"]), wreck["expires"]))
        self.conn.commit()
        return dict(wreck, id=cur.lastrowid)

    def wrecks(self, system: str, now: float) -> list[dict]:
        self.conn.execute("DELETE FROM wrecks WHERE expires <= ?", (now,))
        self.conn.commit()
        rows = self.conn.execute("SELECT id, system, name, items, expires FROM wrecks WHERE system = ? ORDER BY id",
                                 (system,)).fetchall()
        return [{"id": i, "system": s, "name": n, "items": json.loads(it), "expires": e} for i, s, n, it, e in rows]

    # ---------------------------------------------------------------- control towers
    def add_tower(self, pos: dict) -> dict:
        cur = self.conn.execute("INSERT INTO towers (owner, system, moon, state) VALUES (?, ?, ?, ?)",
                                (pos["owner"], pos["system"], pos["moon"], json.dumps(pos)))
        self.conn.commit()
        pos = dict(pos, id=cur.lastrowid)
        from .pos import register
        register(pos)  # Citadels and Fortresses are stations you can dock at
        return pos

    def register_towers(self) -> None:
        """Puts every docking structure into data.STATIONS (at startup)."""
        from .pos import register
        for t in self._towers("1 = 1", ()):
            register(t)

    def all_towers(self) -> list[dict]:
        return self._towers("1 = 1", ())

    def evacuate(self, station_id: str) -> int:
        """A player station is gone: everything pilots kept there moves to their home station (their clone's, or
        Port Calder), and anyone docked there is put out into space. Returns how many pilots it touched."""
        rows = self.conn.execute("SELECT user_id FROM characters WHERE state LIKE ?",
                                 (f'%{json.dumps(station_id)}%',)).fetchall()
        moved = 0
        for (uid,) in rows:
            c = self.get(uid)
            if not c:
                continue
            home = c.clone.get("station") or "port_calder"
            if home == station_id:
                home = "port_calder"
            touched = False
            for field in ("store", "stash"):
                box = getattr(c, field).pop(station_id, None)
                if box:
                    dest = getattr(c, field).setdefault(home, {})
                    for k, n in box.items():
                        dest[k] = dest.get(k, 0) + n
                    touched = True
            for thing in c.bps + c.ships:
                if thing.get("at") == station_id:
                    thing["at"] = home
                    touched = True
            if c.docked == station_id:
                c.docked, c.site = None, None
                touched = True
            if c.clone.get("station") == station_id:
                c.clone["station"] = "port_calder"
                touched = True
            if touched:
                self.save(c)
                moved += 1
        return moved

    def towers_of(self, owner: int) -> list[dict]:
        return self._towers("owner = ?", (owner,))

    def _towers(self, where: str, args: tuple) -> list[dict]:
        rows = self.conn.execute(f"SELECT id, state FROM towers WHERE {where} ORDER BY id", args).fetchall()
        return [dict(json.loads(st), id=i) for i, st in rows]

    def tower(self, tower_id: int, now: float | None = None) -> dict | None:
        """A tower, with fuel burned and its drill run up to now (when given)."""
        t = next(iter(self._towers("id = ?", (tower_id,))), None)
        if t and now is not None:
            from .pos import settle
            settle(t, now)
            self.save_tower(t)
        return t

    def towers(self, system: str) -> list[dict]:
        return self._towers("system = ?", (system,))

    def tower_of(self, owner: int) -> dict | None:
        return next(iter(self._towers("owner = ?", (owner,))), None)

    def save_tower(self, pos: dict) -> None:
        self.conn.execute("UPDATE towers SET state = ? WHERE id = ?",
                          (json.dumps({k: v for k, v in pos.items() if k != "id"}), pos["id"]))
        self.conn.commit()
        from .pos import register
        register(pos)

    def delete_tower(self, tower_id: int) -> None:
        self.conn.execute("DELETE FROM towers WHERE id = ?", (tower_id,))
        self.conn.commit()
        from .pos import unregister
        unregister(tower_id)

    def docked_or_stored_at(self, station_id: str, exclude: int | None = None) -> bool:
        """Is anyone (but exclude) docked at this station, or keeping anything there?"""
        rows = self.conn.execute("SELECT user_id FROM characters WHERE state LIKE ?",
                                 (f'%{json.dumps(station_id)}%',)).fetchall()
        for (uid,) in rows:
            if uid == exclude:
                continue
            c = self.get(uid)
            if c and (c.docked == station_id or c.store.get(station_id) or c.stash.get(station_id)
                      or any(b.get("at") == station_id for b in c.bps) or any(s.get("at") == station_id for s in c.ships)):
                return True
        return False

    def clone_tower(self, c, now: float) -> dict | None:
        """The tower holding c's clone, if it still stands and is online (else you wake in known space)."""
        ref = c.clone.get("pos")
        if not ref:
            return None
        from .pos import online
        t = self.tower(ref["id"], now)
        return t if t and t["owner"] == c.user_id and online(t) else None

    # ---------------------------------------------------------------- who's where
    def afk_miners(self) -> list[Character]:
        """Every pilot with lasers on auto-mine (for the gank alerts)."""
        rows = self.conn.execute("SELECT user_id FROM characters WHERE state LIKE ?", ('%"afk": true%',)).fetchall()
        out = [self.get(uid) for (uid,) in rows]
        return [c for c in out if c and c.mining and c.mining.get("afk")]

    def pilots_in(self, location: str, exclude: int | None = None) -> list[Character]:
        """Everyone in a system (docked or in space)."""
        rows = self.conn.execute("SELECT user_id FROM characters WHERE state LIKE ?",
                                 (f'%"location": {json.dumps(location)}%',)).fetchall()
        out = [self.get(uid) for (uid,) in rows if uid != exclude]
        return [c for c in out if c and c.location == location]

    def set_wreck_items(self, wreck_id: int, items: dict) -> None:
        """Update what's left in a wreck; an empty wreck is gone."""
        if items:
            self.conn.execute("UPDATE wrecks SET items = ? WHERE id = ?", (json.dumps(items), wreck_id))
        else:
            self.conn.execute("DELETE FROM wrecks WHERE id = ?", (wreck_id,))
        self.conn.commit()

    def delete(self, user_id: int) -> None:
        self.conn.execute("DELETE FROM characters WHERE user_id = ?", (user_id,))
        self.conn.commit()


class PressureBook:
    """How much players have pushed each market's prices. It fades back to 0 (see game/market.py)."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def get(self, system: str, item: str, now: float) -> float:
        from .market import decay
        r = self.conn.execute("SELECT value, at FROM market_pressure WHERE system = ? AND item = ?",
                              (system, item)).fetchone()
        return decay(r[0], now - r[1]) if r else 0.0

    def add(self, system: str, item: str, delta: float, now: float) -> None:
        value = self.get(system, item, now) + delta
        self.conn.execute("INSERT INTO market_pressure (system, item, value, at) VALUES (?, ?, ?, ?) "
                          "ON CONFLICT(system, item) DO UPDATE SET value = excluded.value, at = excluded.at",
                          (system, item, value, now))
        self.conn.commit()
