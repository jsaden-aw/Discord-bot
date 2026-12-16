"""Read-only: print what could stop a pilot from moving. Run on the server from the bot's folder:

    .venv\\Scripts\\python tools\\whystuck.py pinkanater

It only reads the database (DB_PATH, default game.db); it changes nothing.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv  # noqa: E402

load_dotenv()

from game import universe as U  # noqa: E402
from game.db import Database  # noqa: E402


def main(name: str) -> None:
    db = Database(os.getenv("DB_PATH", "game.db"))
    rows = db.conn.execute("SELECT user_id, name FROM characters WHERE name LIKE ?", (f"%{name}%",)).fetchall()
    if not rows:
        print("No pilot with that name.")
        return
    now = time.time()
    for uid, nm in rows:
        c = db.get(uid)
        print(f"== {nm} ({uid})")
        print("location:", c.location, "| site:", c.site, "| docked:", c.docked)
        print("transit:", json.dumps(c.transit))
        if c.transit:
            print("  lands in", round(c.transit["legs"][-1] - now), "seconds")
        print("ambush waiting:", json.dumps(c.ambush))
        print("mining:", json.dumps(c.mining))
        print("mini-game:", (c.game or {}).get("type"))
        print("on foot inside:", (c.flags.get("exp") or {}).get("name"), "| over:", (c.flags.get("exp") or {}).get("over"))
        print("simulator:", bool(c.flags.get("sim")))
        print("busy reason:", U.busy_reason(c))
        print("ship:", (U.active_ship(c) or {}).get("hull"), "| ganked:", U.afk_ganked(c, now))
        try:
            sites = U.sites(c, now)
            print(f"warp targets here: {len(sites)} (e.g. {', '.join(s['name'] for s in sites[:4])})")
            if sites:
                print("warp seconds to the first:", U.warp_seconds(c, c.site, sites[0]["id"]))
        except Exception as ex:  # noqa: BLE001
            print("ERROR listing warp targets:", repr(ex))


if __name__ == "__main__":
    main(" ".join(sys.argv[1:]) or input("Pilot name: "))
