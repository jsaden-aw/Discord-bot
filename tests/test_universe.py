"""SP and clones, the level cap and story mission, and the universe: travel, market, mining, industry, ships,
wormholes and professions."""
import random
import time

import pytest

from game import universe as U
from game.character import AP_PER_LEVEL, INSURANCE, STARTER_CAP, Character, level_for, xp_to_next
from game.data import BLUEPRINTS, COMMODITIES, CONTRACTS, HULLS, ITEMS, PARTS, STATIONS, SYSTEMS
from game.db import Database
from game.skilltree import TREE
from game.professions import PROF_TREE, earn_pp, perk, prof, unlock_prof

NOW = 1_800_000_000.0


def licensed(c, *parts):
    """Give the License board nodes for these parts (and the way to them)."""
    from game.professions import SHIP_TREE, grant_ship_node
    for part in parts:
        grant_ship_node(c, next(n for n, node in SHIP_TREE.nodes.items()
                                if node["passive"].get(PARTS[part]["license"])))
    return c


def pilot(level: int = 1, ship: bool = False, gold: int = 100_000) -> Character:
    c = Character.new(1, "Test", "gunner")
    c.level, c.gold = level, gold
    c.clone = {"level": level, "xp": 0, "station": "teshra"}
    if ship:
        U.grant_rustwing(c)
    return c


def dock_at(c, station_id: str):
    from game.data import STATIONS
    c.location, c.docked, c.site = STATIONS[station_id]["system"], station_id, None


def in_space(c, system_id: str, site: str | None = None):
    c.location, c.docked, c.site = system_id, None, site


def own_node(c, pid: str, key: str):
    """Give the character the profession node with this perk (and whatever path leads to it)."""
    own_slice(c, pid)
    assert perk(c, key), key


def own_slice(c, pid: str):
    """Own every node (and every rank) in one profession's slice of the board."""
    for n, node in PROF_TREE.nodes.items():
        if node["region"] == pid:
            c.prof_nodes += [n] * node.get("ranks", 1)


# ---------------------------------------------------------------- data
def test_data_references_are_valid():
    for bid, bp in BLUEPRINTS.items():
        kind, pid, _ = bp["makes"]
        assert pid in {"item": ITEMS, "part": PARTS, "hull": HULLS, "goods": COMMODITIES}[kind], bid
        assert all(m in COMMODITIES for m in bp["mats"]), bid
    for sid, s in SYSTEMS.items():
        assert all(g in SYSTEMS and sid in SYSTEMS[g]["gates"] for g in s["gates"]), f"{sid}: gates must go both ways"
        assert all(o in COMMODITIES for o in s["belts"] + s["exports"] + s["imports"])
    for cid, con in CONTRACTS.items():
        assert con["system"] in SYSTEMS, cid
    assert all(U.route("teshra", s) is not None for s in SYSTEMS)


def test_profession_boards_are_connected_and_hold_every_perk():
    tree = PROF_TREE
    start = next(iter(tree.keystones))
    seen, todo = {start}, [start]
    while todo:
        for n in tree.links[todo.pop()]:
            if n not in seen:
                seen.add(n)
                todo.append(n)
    assert seen == set(tree.nodes)
    for key in ("mining_yield", "ore_korvium", "ore_aetherite", "gas_harvest", "job_slots", "bp_tier2", "bp_ships",
                "sales_tax", "market_scan", "fuel_eff", "scan_strength", "warp_speed", "camp_dodge", "hack_hp",
                "firewall_resist", "hack_loot", "hack_quiet", "hack_shield", "hack_core", "wh_stability",
                "sleeper_loot", "sig_sure", "wh_mass"):
        assert any(n.get("passive", {}).get(key) for n in PROF_TREE.nodes.values()), key
    from game.professions import SHIP_TREE
    for key in ("extra_upgrade", "extra_rig", "ship_combat"):  # ship things live on the License board only
        assert any(n.get("passive", {}).get(key) for n in SHIP_TREE.nodes.values()), key
        assert not any(n.get("passive", {}).get(key) for n in PROF_TREE.nodes.values()), key


# ---------------------------------------------------------------- SP, levels, clones and insurance
def test_level_comes_from_sp_spent_on_the_board():
    c = Character.new(1, "Test", "gunner")
    c.gain_sp(10_000)
    c.gold = 10_000  # for the board reset at the end
    assert c.level == 1  # earning SP alone does nothing
    spent = paid = 0
    while c.level < 5:
        n = TREE.available(c.unlocked)[0]
        spent += TREE.cost(n)
        paid += c.node_price(n)
        assert c.unlock(n)[0]
    # levels count base prices; you pay the distance price
    assert c.board_spent() == spent and c.level == level_for(spent)[0] and c.sp == 10_000 - paid
    hp = c.stats()["hp"]
    assert c.respec("medic")[0] and c.level == 1 and c.stats()["hp"] < hp  # refunded SP takes the levels with it


def test_no_level_cap():
    c = Character.new(1, "Test", "gunner")
    c.sp = 1_000_000
    while TREE.available(c.unlocked):
        c.unlock(TREE.available(c.unlocked)[-1])
    assert c.level > 30


def test_death_loses_unspent_sp_but_never_levels_or_nodes():
    c = pilot(5)
    c.sp = 400
    assert c.unlock(TREE.available(c.unlocked)[0])[0]
    level, nodes = c.level, set(c.unlocked)
    left = c.sp
    lost = c.die()
    assert lost["sp"] == left and c.sp == 0 and c.level == level and c.unlocked == nodes


def test_insurance_keeps_unspent_sp_through_one_death():
    c = pilot(5)
    cover, cost = INSURANCE[0]
    gold = c.gold
    assert c.buy_insurance(cover, cost)[0] and c.gold == gold - cost and c.insured == cover
    assert not c.buy_insurance(cover, cost)[0]  # already covered
    c.sp = cover + 250
    assert c.at_risk() == 250
    lost = c.die()
    assert lost["sp"] == 250 and lost["saved"] == cover and c.sp == cover and c.insured == 0  # used up
    assert c.die()["sp"] == cover and c.sp == 0


def test_move_clone_is_free():
    c = pilot(5)
    gold = c.gold
    assert c.move_clone("kessra_complex")[0] and c.gold == gold and c.clone["station"] == "kessra_complex"
    assert not c.move_clone("kessra_complex")[0]


def test_death_wakes_you_at_your_clone_station_and_lowsec_takes_cargo():
    c = pilot(12, ship=True)
    c.clone["station"] = "kessra_complex"
    in_space(c, "vashti_reach")
    c.cargo = {"veldite": 50}
    lost = c.die(lose_cargo=True)
    assert c.location == "kessra" and c.docked == "kessra_complex" and lost["cargo"] and not c.cargo
    assert "Kessra" in U.death_note(c, lost)


def test_state_survives_saving(tmp_path):
    db = Database(str(tmp_path / "s.db"))
    c = pilot(4, ship=True)
    c.sp, c.cargo, c.blueprints = 77, {"tritan": 5}, ["bp_med_gel"]
    earn_pp(c, "mining", 11)
    c.prof_nodes.append("mining_root")
    db.save(c)
    back = db.get(1)
    assert back.sp == 77 and back.cargo == {"tritan": 5} and back.blueprints == ["bp_med_gel"]
    assert back.flags["rustwing"] and U.active_ship(back)["hull"] == "rustwing"
    assert back.prof["mining"] == {"level": 2, "xp": 11} and back.pp == c.pp and back.prof_nodes == c.prof_nodes


def test_old_saves_get_their_injected_sp_back(tmp_path):
    import json
    db = Database(str(tmp_path / "o.db"))
    c = pilot(6)
    db.save(c)
    db.conn.execute("UPDATE characters SET state = ?", (json.dumps({"sp": 40, "clone": {"level": 6, "xp": 0, "station": "aurel_exchange"}}),))
    back = db.get(1)
    assert back.sp == 40 + sum(xp_to_next(lv) for lv in range(1, 6)) and back.level == 1
    assert back.clone == {"station": "aurel_exchange", "insured": 0} and back.sp_v == 3
    db.save(back)
    assert db.get(1).sp == back.sp  # converted only once


def test_old_profession_boards_are_refunded_as_pp(tmp_path):
    import json
    from game.data import PROFESSIONS_RAW
    db = Database(str(tmp_path / "p.db"))
    db.save(pilot(6))
    raw = PROFESSIONS_RAW["mining"]
    bought = [n for n, v in raw["nodes"].items() if v["kind"] == "stat"][:1]
    old = {"mining": {"level": 3, "pp": 5, "earned": 30, "unlocked": [raw["start"], *bought]}}
    db.conn.execute("UPDATE characters SET state = ?", (json.dumps({"prof": old}),))
    back = db.get(1)
    assert back.pp_v == 2 and back.pp > 200 and "Profession board" in back.flags["notice"]
    assert back.prof["mining"] == {"level": 3, "xp": 30} and "prof_root" in back.prof_nodes
    pp = back.pp
    db.save(back)
    assert db.get(1).pp == pp  # refunded only once


# ---------------------------------------------------------------- the story job
def test_story_job_shows_only_at_the_cap_and_once():
    from cogs.contracts import visible
    c = pilot(1)
    assert visible(c, "juno_1") and not visible(c, "juno_2")  # open from level 1
    assert U.grant_rustwing(c) and not U.grant_rustwing(c)
    assert not visible(c, "juno_1")
    assert not visible(c, "convoy_escort")  # that one's in Aurel
    dock_at(c, "aurel_exchange")
    assert visible(c, "convoy_escort")


# ---------------------------------------------------------------- ships and travel
def test_no_travel_without_a_ship():
    c = pilot(10)
    ok, msg = U.travel(c, "aurel", NOW)
    assert not ok and "ship" in msg


def warp_now(c, site_id, now, **kw):
    """Warp and skip ahead to landing."""
    ok, msg = U.warp(c, site_id, now, **kw)
    U.transit_tick(c, now + 999)
    return ok, msg


def test_warping_inside_a_system_takes_time():
    c = pilot(12, ship=True)
    in_space(c, "teshra")
    ok, msg = U.warp(c, "station:port_calder", NOW)
    assert ok and c.site is None and c.transit["kind"] == "warp" and "landing" in msg
    assert not U.dock(c)[0] and not U.warp(c, "gate:aurel", NOW)[0]  # mid-warp
    land = c.transit["legs"][0]
    assert U.WARP_MIN <= land - NOW <= U.WARP_MAX
    assert U.transit_tick(c, land - 1) is None
    assert "Landed" in U.transit_tick(c, land) and c.site == "station:port_calder" and U.dock(c)[0]


def test_travel_routes_through_gates_and_costs_fuel():
    c = pilot(12, ship=True, gold=1000)
    ok, msg = U.travel(c, "grave_drift", NOW)
    jumps = len(U.route("teshra", "grave_drift"))
    assert ok and c.gold == 1000 - U.jump_cost(c) * jumps
    arrive = c.transit["legs"][-1]
    assert c.location == "teshra" and U.transit_tick(c, NOW + 1) is None  # still on the first jump
    assert not U.travel(c, "aurel", NOW + 1)[0] and not U.warp(c, "gate:aurel", NOW + 1)[0]  # busy flying
    U.transit_tick(c, c.transit["legs"][0])
    assert c.location == c.transit["path"][0]  # one jump done
    assert "Arrived" in U.transit_tick(c, arrive) and c.location == "grave_drift" and not c.transit


def test_jumps_take_20_to_180_seconds_and_warp_modules_speed_them_up():
    c = pilot(12, ship=True)
    pairs = [(a, b) for a, s in SYSTEMS.items() for b in s["gates"]]
    times = [U.jump_seconds(c, a, b) for a, b in pairs]
    assert 20 <= min(times) and max(times) <= 180 and len(set(times)) > 5  # gates sit at different distances
    assert U.jump_seconds(c, "teshra", "aurel") == U.jump_seconds(c, "aurel", "teshra")
    slow = U.jump_seconds(c, "teshra", "aurel")
    c = licensed(c, "warp_accelerator")
    U.store_add(c, c.docked, "warp_accelerator")
    assert U.fit_part(c, "warp_accelerator")[0]
    assert U.jump_seconds(c, "teshra", "aurel") < slow
    big = {"hull": "atlas", "name": "A", "upgrades": [], "rigs": []}
    c.ships.append(big)
    c.active_ship = len(c.ships) - 1
    assert U.jump_seconds(c, "teshra", "aurel") > slow  # freighters crawl


def test_in_space_the_ship_is_the_fighter_and_parts_fit():
    c = licensed(pilot(12), "shield_booster")
    base = c.stats()["hp"]
    U.grant_rustwing(c)
    assert c.stats()["hp"] == base  # on foot your ship doesn't help
    ship = c.stats(in_ship=True)
    assert ship == U.ship_combat(c) and ship["hp"] < base  # in space it's the Rustwing fighting, not you
    c.level = 40
    assert c.stats(True) == ship  # your level doesn't touch your ship
    dock_at(c, "aurel_exchange")
    ok, _ = U.buy_part(c, "shield_extender")
    assert ok
    ok, _ = U.fit_part(c, "shield_extender")  # passive: more shields
    assert ok and c.stats(True)["hp"] > ship["hp"] and c.stats(True)["shield"] > ship["shield"]
    U.fit_part(c, "shield_extender")  # none left in storage
    ok, msg = U.unfit_part(c, "shield_extender")
    assert ok and U.stored(c, c.docked, "shield_extender") == 1  # back in this station's storage
    U.buy_part(c, "shield_booster")
    ok, _ = U.fit_part(c, "shield_booster")  # active: a repair in the fight
    assert ok and "sh_shield_boost" in U.ship_abilities(c)


def test_rigs_are_destroyed_when_removed():
    c = licensed(pilot(12, ship=True), "cargo_rig")
    U.store_add(c, c.docked, "cargo_rig")
    U.fit_part(c, "cargo_rig")
    assert U.cargo_capacity(c) == int(400 * 1.2)
    ok, msg = U.unfit_part(c, "cargo_rig")
    assert ok and not U.stored(c, c.docked, "cargo_rig") and "scrap" in msg


def test_slots_fill_up():
    c = licensed(pilot(12, ship=True), "afterburner", "armor_plates", "pulse_laser")
    U.active_ship(c)["upgrades"] = []  # take the starter fit off
    assert [HULLS["rustwing"]["slots"][k] for k in ("high", "mid", "low")] == [2, 1, 1]
    U.store_add(c, c.docked, "afterburner", 3)
    U.store_add(c, c.docked, "armor_plates", 3)
    U.store_add(c, c.docked, "pulse_laser", 3)
    assert [U.fit_part(c, "afterburner")[0] for _ in range(2)] == [True, False]  # one mid slot
    assert [U.fit_part(c, "armor_plates")[0] for _ in range(2)] == [True, False]  # one low slot
    assert [U.fit_part(c, "pulse_laser")[0] for _ in range(3)] == [True, True, False]  # two high slots
    from game.professions import grant_ship_node
    grant_ship_node(c, "sk_fitting_mastery")  # the License board's extra slot takes a mid or a low module
    assert U.perk(c, "extra_upgrade") == 1
    assert U.fit_part(c, "armor_plates")[0] and not U.fit_part(c, "afterburner")[0]


def test_buy_a_ship_at_a_shipyard_only():
    c = pilot(12, ship=True, gold=10_000)
    assert not U.buy_hull(c, "mule")[0]  # no shipyard at Port Calder
    dock_at(c, "aurel_exchange")
    assert U.buy_hull(c, "mule")[0] and len(c.ships) == 2
    c.cargo = {"veldite": 300}
    ok, _ = U.switch_ship(c, 1)
    assert ok and U.cargo_capacity(c) == 2500


# ---------------------------------------------------------------- market
def test_prices_are_the_same_for_everyone_but_move_over_time():
    from game import market as M
    assert U.market_price("teshra", "spirits", NOW) == U.market_price("teshra", "spirits", NOW)
    week = [U.market_price("teshra", "spirits", NOW + h * 3600) for h in range(0, 168, 3)]
    assert max(week) / min(week) > 1.15  # it wanders...
    assert abs(week[1] / week[0] - 1) < 0.06  # ...smoothly, not jumping every hour
    # spirits are made in Teshra (export) and wanted in Aurel (import), but only by ~20%:
    # whether the route pays after spread and tax depends on the day
    assert M.regional("teshra", "spirits") == M.EXPORT_MOD and M.regional("aurel", "spirits") == M.IMPORT_MOD
    gaps = [U.market_price("aurel", "spirits", NOW + h * 3600) / U.market_price("teshra", "spirits", NOW + h * 3600)
            for h in range(0, 24 * 14, 6)]
    friction = (1 + M.SPREAD) / ((1 - M.SPREAD) * (1 - M.SALES_TAX))
    assert min(gaps) < friction < max(gaps)


def test_buy_and_sell_goods():
    c = pilot(12, ship=True, gold=5000)
    ok, msg = U.buy_goods(c, "spirits", 50, NOW)
    assert ok and c.cargo["spirits"] == 50 and c.gold < 5000
    gold = c.gold
    ok, msg = U.sell_goods(c, "spirits", 10**9, NOW)
    assert ok and "spirits" not in c.cargo and c.gold > gold
    assert not U.buy_goods(c, "veldite", 10, NOW)[0]  # ore can't be bought


def test_cargo_hold_limits_purchases():
    c = pilot(12, ship=True, gold=10**7)
    U.buy_goods(c, "reactor_coolant", 10**6, NOW)  # 4 m3 each, 400 m3 hold
    assert c.cargo["reactor_coolant"] == 100 and U.cargo_free(c) == 0


def test_trade_perks_lower_tax():
    c = pilot(12, ship=True)
    before = U.sell_price(c, "teshra", "spirits", NOW)
    own_node(c, "trade", "sales_tax")
    assert U.sell_price(c, "teshra", "spirits", NOW) > before


# ---------------------------------------------------------------- mining and refining
def test_mined_ore_refines_at_a_station():
    c = pilot(12, ship=True)
    U.undock(c)
    warp_now(c, "belt:veldite", NOW)
    units = 25
    U.add_cargo(c, "veldite", units)
    assert not U.refine(c, "veldite")[0]  # refineries are in stations
    warp_now(c, "station:port_calder", NOW)
    assert U.dock(c)[0]
    ok, msg = U.refine(c, "veldite")
    assert ok and c.cargo["tritan"] == units // 10 * 8 and c.cargo.get("veldite", 0) == units % 10


def test_mining_needs_licenses_and_room_in_the_hold():
    from game import minigames as G
    c = pilot(12, ship=True)
    in_space(c, "morrows_rest", "belt:korvium")
    site = U.here(c, NOW)
    assert not G.start_mine(c, site, random.Random(1))[0]
    own_node(c, "mining", "ore_korvium")
    U.add_cargo(c, "veldite", U.cargo_capacity(c))
    assert "full" in G.start_mine(c, site, random.Random(1))[1]
    c.cargo = {}
    assert G.start_mine(c, site, random.Random(1))[0]


# ---------------------------------------------------------------- industry
def _copy(c, bp_id, now=NOW):
    """Buy an original here, copy it, and return the copy."""
    assert U.buy_blueprint(c, bp_id)[0]
    bpo = c.bps[-1]
    assert U.start_copy(c, bpo["uid"], now)[0]
    U.collect_jobs(c, now + 10 ** 6)
    return next(b for b in c.bps if b["kind"] == "bpc" and b["bp"] == bp_id)


def test_industry_job_consumes_materials_and_delivers():
    c = pilot(12, ship=True)
    dock_at(c, "aurel_exchange")
    assert U.buy_blueprint(c, "bp_med_gel")[0]
    bpo = c.bps[-1]
    assert bpo["kind"] == "bpo" and bpo["at"] is None  # blueprints have no location
    assert "copy it first" in U.start_job(c, bpo["uid"], NOW)[1]  # originals can't build
    bpc = _copy(c, "bp_med_gel")
    assert bpc["runs"] == U.copy_runs("bp_med_gel") and bpc["at"] is None
    assert not U.start_job(c, bpc["uid"], NOW)[0]  # no materials yet
    c.cargo = {"tritan": 12}
    c.stash["aurel_exchange"] = {"pyron": 4, "bio_serum": 1}  # station storage counts too
    ok, _ = U.start_job(c, bpc["uid"], NOW)
    assert ok and not c.cargo and not c.stash.get("aurel_exchange") and len(c.jobs) == 1
    assert bpc["runs"] == U.copy_runs("bp_med_gel") - 1
    dock_at(c, "port_calder")  # finished jobs go to the station they ran at, wherever you are
    done = U.collect_jobs(c, NOW + 3600)
    assert done and U.stored(c, "aurel_exchange", "med_gel") == 4 and not c.jobs and not c.supplies.get("med_gel")
    assert not U.take_stored(c, "med_gel")[0]  # not stored here
    dock_at(c, "aurel_exchange")
    assert U.take_stored(c, "med_gel")[0] and c.supplies["med_gel"] == 4


def test_copies_run_out_and_originals_stay_put():
    c = pilot(12, ship=True, gold=10 ** 6)
    dock_at(c, "aurel_exchange")
    bpc = _copy(c, "bp_med_gel")
    bpc["runs"] = 1
    c.cargo = {"tritan": 12, "pyron": 4, "bio_serum": 1}
    assert U.start_job(c, bpc["uid"], NOW)[0] and bpc not in c.bps  # used up
    bpo = next(b for b in c.bps if b["kind"] == "bpo")
    dock_at(c, "kessra_complex")
    assert U.start_copy(c, bpo["uid"], NOW)[0]  # originals work at any industry office


def test_advanced_blueprints_need_the_industry_node():
    c = pilot(12, ship=True)
    dock_at(c, "aurel_exchange")
    bpc = _copy(c, "bp_plasma_cannon")
    c.cargo = {m: n for m, n in BLUEPRINTS["bp_plasma_cannon"]["mats"].items()}
    assert "license" in U.start_job(c, bpc["uid"], NOW)[1]
    own_node(c, "industry", "bp_tier2")
    assert U.start_job(c, bpc["uid"], NOW)[0]


def test_hull_blueprint_builds_a_ship():
    c = pilot(12, ship=True)
    dock_at(c, "aurel_exchange")
    c.gold = 10 ** 6
    bpc = _copy(c, "bp_mule")
    own_node(c, "industry", "bp_ships")
    c.ships[0]["rigs"] = []
    c.active_ship = 0
    c.cargo = {}
    for m, n in U.job_mats(c, "bp_mule").items():
        c.cargo[m] = n
    assert U.cargo_volume(c) <= U.cargo_capacity(c)
    assert U.start_job(c, bpc["uid"], NOW)[0]
    U.collect_jobs(c, NOW + 10**5)
    assert [s["hull"] for s in c.ships] == ["rustwing", "mule"] and c.ships[1]["at"] == "aurel_exchange"


# ---------------------------------------------------------------- wormholes: J-space, probes, towers
def _kspace_hole(start=NOW):
    """A time and a wormhole from known space into J-space."""
    from game import jspace as J
    for h in range(0, 24 * 7):
        t = start + h * 3600
        for w in J.connections(t):
            k = w["a"] if not J.is_j(w["a"]) else w["b"] if not J.is_j(w["b"]) else None
            if k and w["end"] - t > 6 * 3600:
                return t, w, k
    raise AssertionError("no k-space wormhole in a week")


def test_jspace_has_45_systems_and_shared_connections():
    from game import jspace as J
    classes = sorted(s["cls"] for s in J.JSYS.values())
    assert len(J.JSYS) == 45 and classes.count("3") == 10 and classes.count("6") == 5
    assert all(s["moons"] and s["gases"] for s in J.JSYS.values())
    assert J.connections(NOW) == J.connections(NOW)  # the same for everyone
    for j in J.JSYS:  # every J-system always has its static
        assert sum(w["static"] and w["a"] == j for w in J.connections(NOW)) == 1
    later = {w["id"] for w in J.connections(NOW + 30 * 3600)}
    assert not ({w["id"] for w in J.connections(NOW)} & later)  # a day and more later it's all new
    assert all(J.kind_of(w["b"]) == J.JSYS[w["a"]]["static"] for w in J.connections(NOW) if w["static"])


def test_probes_find_wormholes_and_get_used_up():
    from game import jspace as J
    t, w, k = _kspace_hole()
    c = pilot(16, ship=True)
    in_space(c, k)
    assert not U.scan(c, t, random.Random(1))[0] and "out of" in U.scan(c, t, random.Random(1))[1]
    c.cargo["probes"] = 30
    rng = random.Random(4)
    while w["id"] not in c.bookmarks:
        U.scan(c, t, rng)
    assert c.cargo["probes"] < 30
    assert any(x["id"] == f"sig:{w['id']}" for x in U.sites(c, t))


def test_jump_in_stay_when_it_collapses_and_self_destruct():
    from game import jspace as J
    t, w, k = _kspace_hole()
    c = pilot(16, ship=True)
    in_space(c, k, f"sig:{w['id']}")
    c.bookmarks = [w["id"]]
    ok, msg = U.enter_wormhole(c, w["id"], t)
    assert ok and J.is_j(c.location) and c.site == f"sig:{w['id']}" and U.system(c)["sec"] < 0
    j = c.location
    gases = [x for x in U.sites(c, t) if x["kind"] == "belt"]
    assert gases and all(x["ore"] in ("hollow_gas", "ember_haze", "veil_mist") for x in gases)
    assert [x for x in U.sites(c, t) if x["kind"] == "moon"]
    assert not U.travel(c, "teshra", t)[0]  # no gates out here
    note = U.check_collapse(c, w["end"] + 1)
    assert note and "stranded" in note and c.location == j and J.stranded(c, w["end"] + 1)
    ok, msg, lost, wreck = U.self_destruct(c, w["end"] + 1, random.Random(1))
    assert ok and not U.in_wormhole(c) and c.docked == "port_calder" and lost["ship"] == "Rustwing"


def test_tower_burns_fuel_mines_the_moon_and_holds_your_clone(tmp_path):
    from game import jspace as J, pos as P
    db = Database(str(tmp_path / "p.db"))
    c = pilot(16, ship=True, gold=100_000)
    j = next(iter(J.JSYS))
    in_space(c, j, "moon:0")
    c.ships[0]["hull"] = "mule"
    assert not P.anchor(c, 0, NOW, False)[0]  # no kit
    c.cargo.update(tower_kit=1, fuel_blocks=32, addon_moon_drill=1, addon_clone_bay=1)
    in_space(c, "teshra")
    assert not P.anchor(c, 0, NOW, False)[0]  # known space
    in_space(c, j, "moon:0")
    ok, msg, t = P.anchor(c, 0, NOW, False)
    t = db.add_tower(t)
    assert ok and "tower_kit" not in c.cargo and db.towers(j)[0]["id"] == t["id"]
    assert P.fit_addon(c, t, "moon_drill")[0] and not P.fit_addon(c, t, "clone_bay")[0]  # an Outpost has 1 slot
    assert not P.fit_addon(c, t, "refinery")[0]
    assert P.add_fuel(c, t)[0] and t["fuel"] == 32 and P.fuel_rate(t) == 4
    P.settle(t, NOW + 5 * 3600)
    mat = P.material(t)
    assert t["fuel"] == 32 - 5 * 4 and t["hangar"][mat] == 5 * P.MOON_RATE[mat]
    P.settle(t, NOW + 20 * 3600)  # ran dry after 8 h
    assert not P.online(t) and t["hangar"][mat] == 8 * P.MOON_RATE[mat]
    assert P.remove_addon(t, "moon_drill")[0] and t["hangar"]["addon_moon_drill"] == 1
    assert not P.clone_here(c, t, t["id"], 100)[0]  # no clone bay yet
    assert P.fit_addon(c, t, "clone_bay")[0]
    t["fuel"] = 50
    db.save_tower(t)
    assert P.clone_here(c, t, t["id"], 100)[0] and c.clone["pos"]["id"] == t["id"]
    assert db.clone_tower(c, NOW + 20 * 3600)
    lost, _ = U.die(c, NOW + 20 * 3600, random.Random(1), pos=db.clone_tower(c, NOW + 20 * 3600))
    assert lost.get("pos") and c.location == j and c.site == "moon:0" and not c.docked
    assert "tower" in U.death_note(c, lost)
    assert db.clone_tower(c, NOW + 80 * 3600) is None  # out of fuel again: you'd wake in known space


def test_stranded_pilots_can_be_helped(tmp_path):
    from game import jspace as J
    db = Database(str(tmp_path / "h.db"))
    t, w, k = _kspace_hole()
    a, b = pilot(16, ship=True), pilot(16, ship=True)
    b.user_id, b.name = 2, "Helper"
    for c in (a, b):
        in_space(c, k, f"sig:{w['id']}")
        c.bookmarks = [w["id"]]
        U.enter_wormhole(c, w["id"], t)
    a.bookmarks = []
    db.save(a), db.save(b)
    assert [p.name for p in db.pilots_in(a.location, exclude=1)] == ["Helper"]
    assert J.stranded(a, t) and not J.stranded(b, t)


def test_loot_goes_to_cargo_or_is_sold_without_a_ship():
    loot = {"salvaged_parts": 3}
    c = pilot(5)
    gold = c.gold
    assert "sold" in U.take_loot(c, loot) and c.gold > gold
    c = pilot(12, ship=True)
    U.take_loot(c, loot)
    assert c.cargo == {"salvaged_parts": 3}


# ---------------------------------------------------------------- professions
def test_professions_level_and_unlock_nodes():
    c = pilot()
    from game.professions import STARTING_PP, prof_available, prof_price
    assert c.pp == STARTING_PP and "mining_root" in c.prof_nodes and "prof_root" in c.prof_nodes
    note = earn_pp(c, "mining", 2)
    assert "+80 PP" in note and c.pp == STARTING_PP + 80 and earn_pp(c, "mining", 0) == ""
    assert prof(c, "mining") == {"level": 1, "xp": 2}
    ranked = next(n for n in prof_available(c) if PROF_TREE.nodes[n].get("ranks", 1) == 5
                  and PROF_TREE.nodes[n]["region"] == "mining")
    paid = []
    c.pp = 10_000
    for _ in range(5):
        paid.append(prof_price(c, ranked))
        assert unlock_prof(c, ranked)[0]
    assert paid == [100, 200, 300, 400, 500] and not unlock_prof(c, ranked)[0] and c.prof_nodes.count(ranked) == 5
    assert perk(c, "mining_yield") + perk(c, "refine_yield") + perk(c, "mining_minutes") > 0
    # deep nodes need rank in the profession, however much PP you have
    gated = next(n for n, node in PROF_TREE.nodes.items() if node["region"] == "mining" and node.get("rank"))
    path = []
    n = gated
    while PROF_TREE.nodes[n].get("parent"):
        n = PROF_TREE.nodes[n]["parent"]
        path.append(n)
    c.prof_nodes += [p for p in path if p not in c.prof_nodes]
    ok, msg = unlock_prof(c, gated)
    assert not ok and "rank" in msg
    prof(c, "mining").update(level=10, xp=999)
    assert unlock_prof(c, gated)[0]


# ---------------------------------------------------------------- space, docking and factions
def test_jumping_drops_you_at_the_gate_not_a_station():
    c = pilot(12, ship=True)
    ok, msg = U.travel(c, "aurel", NOW)
    U.transit_tick(c, NOW + 999)
    assert ok and c.location == "aurel" and c.docked is None and c.site == "gate:teshra"
    kinds = {x["kind"] for x in U.sites(c, NOW)}
    assert {"station", "gate", "combat"} <= kinds
    assert warp_now(c, "station:aurel_consulate", NOW)[0]
    assert U.dock(c)[0] and U.station(c)["owner"] == "compact"
    assert not U.has_service(c, "shipyard")  # the consulate has no shipyard; the Exchange does
    U.undock(c)
    warp_now(c, "gate:kessra", NOW)
    assert U.jump_gate(c, NOW)[0] and U.transit_tick(c, NOW + 999)
    assert c.location == "kessra" and c.site == "gate:aurel"


def test_no_undocking_without_a_ship():
    c = pilot(5)
    assert not U.undock(c)[0] and c.docked == "port_calder"


def test_standing_follows_the_triangle():
    from game.data import FACTIONS
    c = pilot()
    lines = U.work_for(c, "concord", 1.0)
    target, third = U.triangle("concord")
    assert FACTIONS["concord"]["target"] == target
    assert U.standing(c, "concord") == 1.0 and U.standing(c, target) == -1.0 and U.standing(c, third) > 0
    assert len(lines) == 3 and prof(c, "diplomacy")["xp"] > 0  # standing gained is Diplomacy practice, not PP
    # the triangle closes: each faction's target is a different faction
    assert sorted(f["target"] for f in FACTIONS.values()) == sorted(FACTIONS)


def test_hated_pilots_cant_dock_and_friends_get_discounts():
    c = pilot(12, ship=True)
    in_space(c, "aurel", "station:aurel_exchange")
    c.standing["concord"] = -6
    assert not U.dock(c)[0]
    c.standing["concord"] = 5
    assert U.dock(c)[0]
    friendly = U.buy_price(c, "aurel", "data_cores", NOW)
    c.standing["concord"] = 0
    assert friendly < U.buy_price(c, "aurel", "data_cores", NOW)


def test_compact_friends_pay_no_sales_tax():
    c = pilot(12, ship=True)
    dock_at(c, "vashti_port")
    assert U.sales_tax(c) > 0
    c.standing["compact"] = 3
    assert U.sales_tax(c) == 0


def test_anomalies_are_daily_and_the_same_for_everyone():
    day = U.day_of(NOW)
    a = U.anomalies("grave_drift", day)
    assert len(a) == 3 and a == U.anomalies("grave_drift", day)
    assert U.anomalies("teshra", day) == []


def test_relic_sites_once_a_day():
    c = pilot(16, ship=True)
    relic = {"id": "anom:x", "kind": "relic", "anomaly": "x", "name": "Cache"}
    in_space(c, "grave_drift", "anom:x")
    assert U.analyze(c, relic, NOW, random.Random(0))[0]
    assert not U.analyze(c, relic, NOW, random.Random(0))[0]
    assert U.analyze(c, relic, NOW + 86400, random.Random(0))[0]


def test_ore_pockets_mine_faster():
    c = pilot(12, ship=True)
    from game import minigames as G
    in_space(c, "kessra", "anom:x")
    assert G.start_mine(c, {"kind": "ore", "ore": "veldite", "name": "Pocket"}, random.Random(1))[0]
    pocket = c.game["unit"]
    c.game = None
    in_space(c, "kessra", "belt:veldite")
    assert G.start_mine(c, U.here(c, NOW), random.Random(1))[0]
    assert pocket == 2 * c.game["unit"]


def test_influence_moves_control(tmp_path):
    db = Database(str(tmp_path / "i.db"))
    start = db.influence("morrows_rest")
    assert U.controller(start) == "covenant"
    db.add_influence("morrows_rest", "concord", 20)
    assert U.controller(db.influence("morrows_rest")) == "concord"


def test_screens_docked_and_in_space(tmp_path):
    """The hub draws as a station when docked and as an overview in space, at every kind of site."""
    import cogs.menu as M

    class Bot:
        db = Database(str(tmp_path / "t.db"))

    class User:
        id, guild = 1, None

    def rows(screen):
        count = {}
        for it in screen["view"].children:
            count[it.row] = count.get(it.row, 0) + (5 if hasattr(it, "options") else 1)
        return count

    bot = Bot()
    c = pilot(level=12, ship=True)
    bot.db.save(c)
    screen = M.hub_screen(bot, User())
    assert "PORT CALDER" in screen["content"] and all(n <= 5 for n in rows(screen).values())
    ok, _ = U.undock(c)
    assert ok
    for site in U.sites(c, NOW):
        c.site = site["id"]
        bot.db.save(c)
        screen = M.hub_screen(bot, User())
        assert "In space" in screen["content"] and len(screen["content"]) <= 2000
        assert all(n <= 5 for n in rows(screen).values()), (site["id"], rows(screen))
    assert "Halcyon Concord" in str(M.standings_screen(bot, c)["embed"].to_dict())


# ---------------------------------------------------------------- death, wrecks, ambushes, mini-games, class combos
def test_death_loses_ship_and_drops_a_wreck():
    c = pilot(level=12, ship=True)
    c.ships.append(dict(U.new_ship("mule"), at="port_calder"))  # parked where the clone is
    in_space(c, "kessra")
    U.add_cargo(c, "veldite", 100)
    U.add_cargo(c, "spirits", 10)
    lost, wreck = U.die(c, NOW, random.Random(1))
    assert lost["ship"] == "Rustwing" and [s["hull"] for s in c.ships] == ["mule"] and not c.cargo
    assert c.docked == "port_calder" and c.location == "teshra"  # woke up at the clone
    if wreck:
        assert wreck["system"] == "kessra" and all(0 < n <= 100 for n in wreck["items"].values())
    assert "Rustwing" in U.death_note(c, lost)


def test_dying_on_foot_keeps_your_ship_and_flies_it_to_the_clone():
    c = pilot(level=12, ship=True)
    dock_at(c, "kessra_complex")
    U.add_cargo(c, "veldite", 100)
    lost, wreck = U.die(c, NOW, random.Random(1), on_foot=True)
    assert wreck is None and lost["ship"] is None and lost["towed"] == "Rustwing"
    assert U.active_ship(c)["name"] == "Rustwing" and c.cargo == {"veldite": 100}  # hold and all
    assert c.docked == "port_calder" and len(c.ships) == 1  # no free Skiff: you still have your ship
    assert "flown to your clone" in U.death_note(c, lost)


def test_last_ship_lost_gets_a_skiff_and_wrecks_can_be_looted(tmp_path):
    c = pilot(level=12, ship=True)
    in_space(c, "kessra")
    U.add_cargo(c, "veldite", 200)
    rng = random.Random(0)
    while True:  # find a seed where cargo survives
        test = pilot(level=12, ship=True)
        U.add_cargo(test, "veldite", 200)
        lost, wreck = U.die(test, NOW, rng)
        if wreck:
            break
    assert lost["skiff"] and test.ships[0]["hull"] == "skiff" and "Calder Skiff" in U.death_note(test, lost)
    db = Database(str(tmp_path / "t.db"))
    w = db.add_wreck(dict(wreck, system="kessra"))
    other = pilot(level=12, ship=True)
    in_space(other, "kessra")
    site = next(x for x in U.sites(other, NOW, wrecks=db.wrecks("kessra", NOW)) if x["kind"] == "wreck")
    assert not U.loot_wreck(other, site["wreck"])[0]  # not there yet
    assert warp_now(other, site["id"], NOW, wrecks=db.wrecks("kessra", NOW))[0]
    ok, msg, left = U.loot_wreck(other, site["wreck"])
    assert ok and other.cargo["veldite"] == wreck["items"]["veldite"] and not left
    db.set_wreck_items(w["id"], left)
    assert db.wrecks("kessra", NOW) == []
    assert db.wrecks("kessra", NOW + U.WRECK_MINUTES * 60 + 1) == []


def test_low_security_is_more_dangerous():
    hi, lo = pilot(ship=True), pilot(ship=True)
    in_space(hi, "aurel")
    in_space(lo, "grave_drift")
    assert U.threat_step(hi) == 0 and U.threat_step(lo) > 0.01
    assert U.gate_camp_chance("aurel") == 0 < U.gate_camp_chance("kessra") < U.gate_camp_chance("grave_drift")


def test_gate_camp_stops_the_autopilot():
    class Always(random.Random):
        def random(self):
            return 0.0
    c = pilot(level=12, ship=True)
    in_space(c, "teshra")
    ok, msg = U.travel(c, "grave_drift", NOW, Always())
    assert ok and not c.ambush  # you meet the camp when you get there
    lazy = pilot(level=12, ship=True)
    in_space(lazy, "teshra")
    U.travel(lazy, "grave_drift", NOW, Always())
    assert "moved on" in U.transit_tick(lazy, NOW + 9999, camps=False) and not lazy.ambush  # bot restarted mid-trip
    assert "GATE CAMP" in U.transit_tick(c, NOW + 9999) and c.ambush and c.ambush["ambush"]
    assert c.location != "grave_drift" and SYSTEMS[c.location]["sec"] < 1  # stopped at the first camped system
    c2 = pilot(level=12, ship=True)
    in_space(c2, "teshra")
    assert U.travel(c2, "grave_drift", NOW)[0] and U.transit_tick(c2, NOW + 9999)
    assert c2.location == "grave_drift" and not c2.ambush  # no rng, no camps


def test_hacking_game():
    from game import minigames as G
    c = pilot(level=12, ship=True)
    in_space(c, "aurel")  # 1.0 security: no pirates
    site = {"kind": "relic", "name": "Test Cache", "anomaly": "a1"}
    rng = random.Random(3)
    assert G.start_hack(c, site, NOW, rng)[0]
    assert not G.start_hack(c, site, NOW, rng)[0]  # once a day
    g = c.game
    assert g["cells"].count("core") == 1 and g["cells"].count("firewall") == 3 and len(g["open"]) == 1
    core = g["cells"].index("core")
    far = next(i for i in range(G.CELLS) if i not in G.hack_clickable(g) and i not in g["open"])
    assert not G.hack(c, far, rng)[0] and len(g["open"]) == 1  # can't reach it yet
    over = False
    while not over:  # walk towards the core, always picking the reachable node closest to it
        step = min(G.hack_clickable(c.game), key=lambda i: G.dist(i, core))
        over, msg = G.hack(c, step, rng)
    assert c.game is None and ("Core cracked" in msg or "purged" in msg)
    if "Core cracked" in msg:
        assert sum(c.cargo.values()) > 0


def test_mining_game():
    from game import minigames as G
    c = pilot(level=12, ship=True)
    in_space(c, "teshra", "belt:veldite")
    site = U.here(c, NOW)
    pp = c.pp
    assert G.start_mine(c, site, random.Random(5))[0]
    g = c.game
    assert len(g["rich"]) == G.CELLS and g["cycles"] == G.MINE_CYCLES and max(g["rich"]) == 3
    best = g["rich"].index(3)
    over, msg = G.mine(c, best, random.Random(5))
    assert "Rich vein" in msg and c.cargo["veldite"] == 3 * g["unit"]
    assert not G.mine(c, best, random.Random(5))[0] and c.game["cycles"] == G.MINE_CYCLES - 1  # can't mine it twice
    while c.game:
        i = next(i for i in range(G.CELLS) if i not in c.game["mined"])
        G.mine(c, i, random.Random(5))
    assert c.cargo["veldite"] > 3 * g["unit"]
    assert c.pp == pp and prof(c, "mining")["xp"] > 0  # mining pays ore and rank, never PP


def test_pirates_end_the_game_in_nullsec():
    from game import minigames as G
    c = pilot(level=12, ship=True)
    in_space(c, "grave_drift", "belt:korvium")
    c.game = {"type": "mine", "site": c.site, "name": "x", "ore": "veldite", "rich": [1] * G.CELLS, "volatile": [],
              "mined": [], "cycles": 99, "unit": 1, "threat": 0.0, "got": 0, "log": ""}
    rng = random.Random(2)
    for i in range(G.CELLS):
        if not c.game:
            break
        G.mine(c, i, rng)
    assert c.ambush or c.game  # very likely ambushed within 20 cycles in 0.0
    if c.ambush:
        assert c.ambush["kind"] == "combat" and c.game is None and c.cargo.get("veldite", 0) > 0


def test_every_class_combo_has_a_name():
    import itertools
    from game.character import combo_title
    from game.data import CLASSES
    names = set()
    for n in (2, 3):
        for combo in itertools.combinations(CLASSES, n):
            names.add(combo_title(combo))
    assert None not in names and len(names) == 28 + 56
    c = pilot()
    assert c.title == "Gunner"
    c.unlocked |= {CLASSES["medic"]["keystone"]}
    assert c.title == "Combat Corpsman" and c.licenses == ["gunner", "medic"]


# ---------------------------------------------------------------- the market: spreads, news, pressure, orders
def test_flipping_in_place_loses_money():
    from game import market as M
    c = pilot(12, ship=True, gold=100_000)
    dock_at(c, "port_calder")
    book = M.MemoryBook()
    U.buy_goods(c, "spirits", 100, NOW, book)
    U.sell_goods(c, "spirits", 100, NOW, book)
    assert c.gold < 100_000 - 100 * 40 * 0.1  # spread + tax


def test_dumping_cargo_pushes_the_price_down_and_it_recovers():
    from game import market as M
    book = M.MemoryBook()
    c = pilot(12, ship=True, gold=0)
    dock_at(c, "port_calder")
    c.cargo["spirits"] = 40000  # about 1.4M Cr: a load that size really does crash a market
    first = U.sell_price(c, "teshra", "spirits", NOW, book.get("teshra", "spirits", NOW))
    ok, msg = U.sell_goods(c, "spirits", 40000, NOW, book)
    assert ok and "dropped the price" in msg and c.gold < first * 40000
    after = U.sell_price(c, "teshra", "spirits", NOW, book.get("teshra", "spirits", NOW))
    assert after < first * 0.6
    assert abs(book.get("teshra", "spirits", NOW + 36 * 3600)) < abs(book.get("teshra", "spirits", NOW)) / 50


def test_news_events_move_prices_and_are_rumored_first():
    from game import market as M
    slot = int(NOW // M.EVENT_SLOT)
    e = next(M._event(s) for s in range(slot, slot + 40) if M._event(s)["kind"] == "shortage")
    assert e == M._event(e["id"])  # the same news for everyone
    t = (e["start"] + e["end"]) / 2
    assert e in M.events(t)
    assert M.event_mod(e["system"], e["item"], t) == pytest.approx(e["mult"])
    assert M.event_mod(e["system"], e["item"], e["end"] + 1) == pytest.approx(1.0)
    assert any(r["id"] == e["id"] for r in M.events(e["start"] - 3600, rumors=True))
    assert not any(r["id"] == e["id"] for r in M.events(e["start"] - 3600))


def test_station_trading_takes_time_and_pays():
    from game import market as M
    c = pilot(12, ship=True, gold=50_000)
    dock_at(c, "port_calder")
    c.cargo["spirits"] = 300
    assert U.place_order(c, "buy", "spirits", 0, 300, NOW)[0]
    assert U.place_order(c, "sell", "spirits", 0, 300, NOW)[0]
    bid, ask = (o["price"] for o in c.orders)
    gold = c.gold
    U.settle_orders(c, NOW + 600)
    assert len(c.orders) == 2  # nothing completes in ten minutes
    notes = U.settle_orders(c, NOW + 2 * 86400)
    assert not c.orders and sum("complete" in n for n in notes) == 2
    assert c.stash["port_calder"]["spirits"] == 300 and "spirits" not in c.cargo
    assert c.gold - gold == pytest.approx(300 * ask * (1 - U.order_tax(c)), abs=10)  # paid as it fills
    profit = 300 * (ask * (1 - U.order_tax(c)) - bid) - 300 * (ask + bid) * M.BROKER_FEE
    assert profit > 300 * 40 * 0.03  # a few % per cycle, for waiting
    ok, msg = U.collect_stash(c)
    assert ok and c.cargo["spirits"] == 200 and c.stash["port_calder"]["spirits"] == 100  # the hold holds 200


def test_orders_far_from_the_market_barely_fill_and_can_be_cancelled():
    from game import market as M
    c = pilot(12, ship=True, gold=50_000)
    dock_at(c, "port_calder")
    U.place_order(c, "buy", "spirits", 3, 300, NOW)  # 7% under the best bid
    o = c.orders[0]
    assert M.fill_rate("buy", o["price"], "teshra", "spirits", NOW) < M.flow("spirits") * 0.1
    gold = c.gold
    ok, _ = U.cancel_order(c, o["id"])
    assert ok and c.gold == gold + int(300 * o["price"]) and not c.orders
    for _ in range(M.MAX_ORDERS):
        assert U.place_order(c, "buy", "spirits", 0, 10, NOW)[0]
    assert not U.place_order(c, "buy", "spirits", 0, 10, NOW)[0]


def test_remote_prices_are_only_what_you_saw():
    c = pilot(12, ship=True)
    dock_at(c, "port_calder")
    U.see_market(c, NOW)
    assert c.intel["teshra"]["_t"] == NOW and "spirits" in c.intel["teshra"] and "aurel" not in c.intel


# ---------------------------------------------------------------- corp jobs
def _find_job(station, kind, start=NOW):
    from game import missions as MS
    for k in range(60):
        t = start + k * MS.BOARD_HOURS * 3600
        job = next((j for j in MS.offers(station, t) if j["kind"] == kind), None)
        if job:
            return job, t
    raise AssertionError(f"no {kind} job at {station}")


def test_corp_boards_are_shared_and_refresh():
    from game import missions as MS
    a = MS.offers("port_calder", NOW)
    assert a == MS.offers("port_calder", NOW) and len(a) == MS.OFFERS
    assert {j["corp"] for j in a} == {"ferrocline", "lantern"}
    later = MS.offers("port_calder", NOW + MS.BOARD_HOURS * 3600)
    assert [j["id"] for j in later] != [j["id"] for j in a]
    assert MS.offers("morrow_mission", NOW) == []  # no corp office there


def test_delivery_job_pays_credits_and_pp():
    from game import missions as MS
    c = pilot(12, ship=True, gold=10_000)
    dock_at(c, "port_calder")
    job, t = _find_job("port_calder", "deliver")
    ok, _ = MS.accept(c, job["id"], t)
    assert ok and not MS.accept(c, job["id"], t)[0]  # once
    assert not MS.deliver(c, job["id"], t)[0]  # nothing to deliver yet
    c.cargo[job["item"]] = job["qty"] + 5
    gold, pp, xp = c.gold, c.pp, prof(c, job["prof"])["xp"]
    ok, msg = MS.deliver(c, job["id"], t + 60)
    assert ok and c.gold == gold + job["reward"] and c.pp == pp + round(job["pp"] * 40)
    assert prof(c, job["prof"])["xp"] == xp + job["pp"]
    assert c.cargo[job["item"]] == 5 and not c.missions


def test_courier_job_needs_collateral_and_fails_if_late():
    from game import missions as MS
    c = pilot(12, ship=True, gold=10_000)
    dock_at(c, "port_calder")
    job, t = _find_job("port_calder", "courier")
    ok, _ = MS.accept(c, job["id"], t)
    assert ok and c.cargo[MS.CRATES] == job["qty"] and c.gold == 10_000 - job["collateral"]
    assert not MS.deliver(c, job["id"], t)[0]  # wrong station
    dock_at(c, job["to"])
    ok, _ = MS.deliver(c, job["id"], t + 3600)
    assert ok and c.gold == 10_000 + job["reward"] and MS.CRATES not in c.cargo
    late = pilot(12, ship=True, gold=10_000)
    dock_at(late, "port_calder")
    MS.accept(late, job["id"], t)
    notes = MS.expire(late, t + MS.COURIER_HOURS * 3600 + 1)
    assert notes and not late.missions and late.gold == 10_000 - job["collateral"] and MS.CRATES not in late.cargo


def test_job_limit_and_abandon():
    from game import missions as MS
    c = pilot(12, ship=True, gold=100_000)
    dock_at(c, "aurel_exchange")
    taken = 0
    for k in range(10):
        for j in MS.offers("aurel_exchange", NOW + k * MS.BOARD_HOURS * 3600):
            if j["kind"] != "courier" and taken < MS.MAX_ACTIVE:
                assert MS.accept(c, j["id"], NOW + k * MS.BOARD_HOURS * 3600)[0]
                taken += 1
    extra = MS.offers("aurel_exchange", NOW + 20 * MS.BOARD_HOURS * 3600)[0]
    assert not MS.accept(c, extra["id"], NOW + 20 * MS.BOARD_HOURS * 3600)[0]
    assert MS.abandon(c, c.missions[0]["id"])[0] and len(c.missions) == MS.MAX_ACTIVE - 1


def test_old_saves_get_their_lp_scaled_to_the_new_costs(tmp_path):
    import json
    db = Database(str(tmp_path / "t.db"))
    c = pilot(5)
    c.ap = 7
    db.save(c)
    state = json.loads(db.conn.execute("SELECT state FROM characters").fetchone()[0])
    del state["lp_v"]  # as saved before the change
    db.conn.execute("UPDATE characters SET state = ?", (json.dumps(state),))
    assert db.get(1).ap == 700
    db.save(db.get(1))
    assert db.get(1).ap == 700  # only once


# ---------------------------------------------------------------- ships, ship licenses, ground vs ship fights
def test_every_hull_license_is_on_the_ship_board():
    from game.professions import SHIP_TREE
    keys = {k for n in SHIP_TREE.nodes.values() for k in n.get("passive", {})}
    for hid, h in HULLS.items():
        assert not h.get("license") or h["license"] in keys, hid
    for pid, p in PARTS.items():
        assert not p.get("license") or p["license"] in keys, pid
    for f in ("concord", "compact", "covenant"):
        mine = {h["class"].split()[-1] for h in HULLS.values() if h.get("faction") == f and not h.get("flagship")}
        assert mine == {"Frigate", "Cruiser", "Battlecruiser", "Battleship", "Marauder", "Titan"}, f  # Cruiser: the role hull
    licenses = ([h["license"] for h in HULLS.values() if h.get("license")]
                + [p["license"] for p in PARTS.values() if p.get("license")])
    hull_lic = [h["license"] for h in HULLS.values() if h.get("license") and not h.get("quest")]
    assert len(hull_lic) == len(set(hull_lic))  # a node of its own for every ship (modules of a kind share one)
    assert all(h.get("license") for h in HULLS.values() if h.get("price") and not h.get("quest"))  # cheap story ships need none
    for pid, p in PARTS.items():  # every T1 module and rig has a T2 (charges have their own T2 kinds)
        assert p["tier"] != 1 or p["type"] == "charge" or f"{pid}_t2" in PARTS, pid


def test_t1_hulls_are_free_and_everything_else_costs_lp():
    from game.professions import SHIP_TREE
    c = pilot(1)
    for hull in ("lancer", "mule", "prospector", "wayfinder"):
        assert U.can_fly(c, hull)[0], hull
    for hull in ("halberd", "bedrock", "siphon", "aegis_throne"):
        assert not U.can_fly(c, hull)[0], hull
    paid = [n for n in SHIP_TREE.nodes if n not in c.ship_nodes]
    assert paid and all(SHIP_TREE.cost(n) > 0 for n in paid)


def _in_hull(c, hull):
    c.ships.append(U.new_ship(hull))
    c.ships[-1]["upgrades"] = ["pulse_laser"] * U.hardpoints(hull)  # armed, so its damage counts
    c.active_ship = len(c.ships) - 1
    return c


def test_each_faction_has_its_own_ship_style():
    """Concord: lasers, armor and remote repair. Covenant: autocannons, drones, the hardest hits. Compact: missiles,
    shields and speed. Their perks count only in that faction's hulls."""
    from game.professions import SHIP_TREE, grant_ship_node

    def fighter(hull, region):
        c = _in_hull(pilot(12, ship=True), hull)
        before = U.ship_combat(c), U.ship_passives(c)
        for n, node in SHIP_TREE.nodes.items():
            if node["region"] == region:
                grant_ship_node(c, n)
        return before, (U.ship_combat(c), U.ship_passives(c))

    (s0, p0), (s1, p1) = fighter("halberd", "concord")
    assert p1["remote_repair"] > 0 and s1["armor"] > s0["armor"] * 1.15 and s1["def"] > s0["def"]
    assert s1["str"] > s0["str"]  # lasers
    (s0, p0), (s1, p1) = fighter("cinder", "covenant")
    assert s1["str"] > s0["str"] and s1["crit"] > s0["crit"] and p1["pierce"] > 0 and p1["drones"] > 0
    (s0, p0), (s1, p1) = fighter("gadfly", "compact")
    assert s1["shield"] > s0["shield"] * 1.15 and s1["spd"] > s0["spd"] and s1["eva"] > s0["eva"]
    (s0, p0), (s1, p1) = fighter("cinder", "concord")  # Concord perks in a Covenant hull: nothing
    assert p1 == p0 and s1 == s0


def test_piloting_skills_add_ship_fight_stats():
    from game.professions import grant_ship_node
    c = pilot(12, ship=True)
    before = U.ship_combat(c)
    for n in ("sk_gunnery2", "sk_motion", "sk_evasive", "sk_shield2"):
        grant_ship_node(c, n)
    after = U.ship_combat(c)
    assert after["str"] > before["str"] and after["acc"] == before["acc"] + 4
    assert after["eva"] > before["eva"] and after["spd"] > before["spd"] and after["hp"] > before["hp"]


def test_drones_and_remote_repair_work_in_ship_fights():
    import random
    from game import combat as C
    from game.data import ENEMIES
    from game.professions import grant_ship_node
    c = _in_hull(pilot(12, ship=True), "penitent")
    for n in ("cov_zealot2", "con_drones"):  # Covenant drones, Concord remote repair
        grant_ship_node(c, n)
    me = C.Fighter.from_character(c, in_ship=True)
    assert me.passives["drones"] > 0 and "remote_repair" not in me.passives  # Concord repair: not in a Penitent
    _in_hull(c, "halberd")
    me = C.Fighter.from_character(c, in_ship=True)
    assert me.passives["remote_repair"] > 0 and "drones" not in me.passives
    _in_hull(c, "penitent")
    me = C.Fighter.from_character(c, in_ship=True)
    foe = C.Fighter.from_enemy(ENEMIES[0])
    log = []
    C._ship_extras(me, [me], [foe], log, random.Random(1), {})
    assert foe.hp < foe.max_hp and any("drones" in line for line in log)
    me.passives["remote_repair"] = 0.05
    me.hp -= 50
    hp = me.hp
    C._ship_extras(me, [me], [foe], log, random.Random(1), {})
    assert me.hp > hp


def test_old_ship_board_saves_move_across():
    from game.data import SHIP_BOARD_V1
    from game.professions import SHIP_TREE, migrate_ship_board, perk
    c = pilot(12, ship=True)
    old = SHIP_BOARD_V1["nodes"]
    frig = next(n for n, node in old.items() if node["passive"].get("hull_frigate"))
    stat = next(n for n, node in old.items() if node["kind"] == "stat")
    c.ship_nodes = ["ship_root", frig, stat]
    c.parts = ["shield_booster"]
    c.ships[0]["rigs"] = ["cargo_rig"]
    c.ap = 0
    refund = migrate_ship_board(c, SHIP_BOARD_V1)
    assert refund == SHIP_BOARD_V1["costs"]["stat"] and c.ap == refund
    assert all(n in SHIP_TREE.nodes for n in c.ship_nodes)
    for hull in ("halberd", "cinder", "gadfly"):
        assert U.can_fly(c, hull)[0]
    assert perk(c, "part_shield_booster") and perk(c, "part_cargo_rig")


def test_ship_board_costs_lp():
    from game.professions import SHIP_TREE, perk, unlock_ship
    c = pilot(12, ship=True)
    c.ap = 1000
    ok, _ = unlock_ship(c, "lic_halberd")
    assert ok and c.ap == 1000 - SHIP_TREE.cost("lic_halberd") and perk(c, "hull_halberd") == 1
    assert U.can_fly(c, "halberd")[0] and not U.can_fly(c, "rampart")[0]
    c.ap = 0
    assert not unlock_ship(c, SHIP_TREE.available(set(c.ship_nodes))[0])[0]


def test_faction_hulls_need_license_standing_and_their_shipyard():
    from game.professions import SHIP_TREE
    c = pilot(20, ship=True, gold=10**7)
    dock_at(c, "aurel_exchange")  # a Concord shipyard
    ok, msg = U.buy_hull(c, "halberd")
    assert not ok and "friends" in msg  # no standing yet
    c.standing["concord"] = 3
    ok, msg = U.buy_hull(c, "halberd")
    assert not ok and "License board" in msg
    c.ship_nodes = list(SHIP_TREE.nodes)  # every license
    assert U.buy_hull(c, "halberd")[0]
    assert not U.buy_hull(c, "gadfly")[0]  # a Compact hull: only at Compact shipyards
    dock_at(c, "vashti_port")
    c.standing["compact"] = 3
    assert U.buy_hull(c, "gadfly")[0]
    c.ship_nodes = ["ship_root"]
    i = next(i for i, s in enumerate(c.ships) if s["hull"] == "gadfly")
    assert not U.switch_ship(c, i)[0]  # can own it, can't fly it without the license


def test_gas_ships_harvest_gas_better_and_titans_skip_wormholes():
    from game import jspace as J
    c = pilot(20, ship=True)
    c.ships[0]["hull"] = "prospector"
    ore, gas = U.mining_power(c, "veldite"), U.mining_power(c, "hollow_gas")
    c.ships[0]["hull"] = "vortex"
    assert U.mining_power(c, "hollow_gas") > gas * 4 and U.mining_power(c, "veldite") < ore
    t, w, k = _kspace_hole()
    c.ships[0]["hull"] = "last_rite"
    in_space(c, k, f"sig:{w['id']}")
    ok, msg = U.enter_wormhole(c, w["id"], t)
    assert not ok and "too massive" in msg
    c.ships[0]["hull"] = "cinder"
    assert U.enter_wormhole(c, w["id"], t)[0]


def test_ground_missions_pay_sp_and_ship_fights_pay_lp():
    from game.combat import Fighter, merc_lp, merc_sp
    c = pilot(10, ship=True)
    ship = Fighter.from_character(c, in_ship=True)
    assert ship.name == "Test's Rustwing" and ship.stats == U.ship_combat(c) and "sh_overheat" in ship.abilities
    assert merc_sp(10, 1) > 50 and merc_sp(10, 4) == pytest.approx(1.75 * merc_sp(10, 1), abs=4) and merc_lp(1) == 25


def test_junos_last_run_is_three_fights_with_juno_and_the_third_gives_the_rustwing():
    import random
    from game import juno as J
    from game.combat import contract_enemies, run_battle, Fighter
    c = pilot(STARTER_CAP)
    for i, cid in enumerate(J.CHAPTERS):
        assert J.chapter(c) == cid and not c.flags.get("rustwing")
        assert not J.clear(c, J.CHAPTERS[-1]) or i == 2  # can't skip ahead
        enemies = J.enemies(cid, [c.level], random.Random(i))
        assert len(enemies) == (1, 3, 3)[i]  # the lieutenant alone, then the boss and two escorts
        juno = J.ally(c.level)
        assert juno.side == "players" and juno.user_id is None and juno.sprite["shape"] == "pilot"
        run_battle([Fighter.from_character(c), juno], enemies, seed=i)  # plays without errors
        if i < 2:
            assert J.clear(c, cid)
    assert c.flags.get("rustwing") and J.chapter(c) is None
    assert any(s["hull"] == "rustwing" for s in c.ships)


def test_juno_fights_scale_with_level_and_get_harder_each_chapter():
    import random
    from game import juno as J
    c = pilot(2)
    assert J.chapter(c) == "juno_1"
    low = J.enemies("juno_3", [2], random.Random(1))[0].stats["hp"]
    high = J.enemies("juno_3", [20], random.Random(1))[0].stats["hp"]
    assert low < high  # scaled to the squad's level
    assert all(CONTRACTS[cid]["difficulty"] > 1 for cid in J.CHAPTERS)


def test_combat_priority_order_is_followed_and_skips_useless_moves():
    import random
    from cogs.priority import move
    from game.combat import Fighter, _choose_action
    from game.data import ABILITIES, ENEMIES
    c = pilot(10)
    order = c.ability_order()
    assert len(order) >= 2 and not c.priority
    last = order[-1]
    assert move(c, last, "top") and c.ability_order()[0] == last and c.priority
    assert move(c, last, "down") and c.ability_order()[1] == last
    me = Fighter.from_character(c)
    assert me.priority == c.ability_order()
    foe = Fighter.from_enemy(ENEMIES[0])
    first = next(a for a in me.priority if ABILITIES[a]["kind"] == "damage")
    c.priority = [first] + [a for a in c.ability_order() if a != first]
    me = Fighter.from_character(c)
    assert _choose_action(me, [me], [foe], random.Random(1))[0] == first
    me.cooldowns[first] = 2  # on cooldown: the next useful one in the order
    pick = _choose_action(me, [me], [foe], random.Random(1))[0]
    assert pick != first
    c.priority = []
    assert Fighter.from_character(c).priority == []  # smart auto


def test_each_faction_has_a_highsec_home_walled_off_by_low_and_null():
    from game.data import SYSTEMS
    def owner(sid):
        infl = SYSTEMS[sid]["influence"]
        return max(infl, key=infl.get)
    hi = {sid for sid, s in SYSTEMS.items() if s["sec"] >= 0.5}
    for f in ("concord", "compact", "covenant"):
        assert 3 <= sum(1 for sid in hi if owner(sid) == f) <= 5, f
    for sid in hi:  # high-sec gates lead to your own faction's high-sec or to a low-sec border, never across
        for g in SYSTEMS[sid]["gates"]:
            assert g not in hi or owner(g) == owner(sid), (sid, g)
            assert SYSTEMS[g]["sec"] > 0, (sid, g)  # no high-sec system opens straight onto null-sec
            assert sid in SYSTEMS[g]["gates"]  # gates go both ways
    assert any(s["sec"] <= 0 for s in SYSTEMS.values())
    for sid in SYSTEMS:  # everything is reachable from where pilots start
        assert sid == U.HOME or U.route(U.HOME, sid), sid
    for f in ("concord", "compact", "covenant"):  # each faction's capital has its shipyard
        assert any(st["owner"] == f and "shipyard" in st["services"]
                   for sid in hi if owner(sid) == f for st in SYSTEMS[sid]["stations"]), f


def test_unread_juno_story_shows_the_next_time_you_open_the_menu(tmp_path):
    """Clearing Juno's last chapter and missing the screen after the fight: her story waits for the next menu."""
    import cogs.menu as M
    from game import juno as JR

    class Bot:
        db = Database(str(tmp_path / "t.db"))

    class User:
        id, guild = 1, None

    bot = Bot()
    c = pilot(level=12)
    c.flags.update(juno=2, juno_seen=2)
    assert JR.clear(c, "juno_3") and c.flags.get("rustwing")
    bot.db.save(c)
    assert M.story_pending(c) == "l"
    screen = M.hub_screen(bot, User())
    assert "PORT CALDER" not in screen["content"] and "Voss" in screen["content"]  # the story, not the station
    c.flags.update(juno_seen=3, last_run_seen=True)
    bot.db.save(c)
    assert "PORT CALDER" in M.hub_screen(bot, User())["content"]


def test_ships_need_fitted_weapons_and_miners():
    c = pilot(12, ship=True)
    rw = U.active_ship(c)
    assert rw["upgrades"] == U.STARTER_FIT and U.armed(c)  # Juno's ship comes with a laser and a miner
    assert U.mining_power(c) > 0 and U.ship_combat(c)["str"] > 0
    dock_at(c, "aurel_exchange")
    c.gold = 50_000
    assert U.buy_hull(c, "mule")[0]
    bare = c.ships[-1]
    assert bare["upgrades"] == [] and bare["rigs"] == []  # bought hulls are bare
    c.active_ship = len(c.ships) - 1
    assert not U.armed(c) and U.mining_power(c) == 0 and U.ship_combat(c)["str"] == 0
    assert U.ship_fight(c)[2].get("unarmed")  # no guns: it can only tank
    in_space(c, "teshra", "belt:veldite")
    from game import minigames as G
    ok, msg = G.start_mine(c, U.here(c, NOW), random.Random(1))
    assert not ok and "No mining laser" in msg
    bare["upgrades"] = ["civilian_miner", "miner"]
    assert U.miner_power(bare) == 1.0 + 0.5 * 0.6  # best in full, extras at half
    lancer = U.new_ship("lancer")
    lancer["upgrades"] = ["pulse_laser", "civilian_laser", "civilian_laser"]  # 2 hardpoints: the third does nothing
    assert U.hardpoints("lancer") == 2 and U.firepower(lancer) == (1.0 + 0.5) / 2


def test_dying_issues_a_fitted_skiff_and_old_saves_get_civilian_fits():
    c = pilot(12, ship=True)
    in_space(c, "kessra")
    c.ships.append(dict(U.new_ship("mule"), at="aurel_exchange"))  # parked somewhere else
    lost, _ = U.die(c, NOW, random.Random(1))
    skiff = U.active_ship(c)
    assert lost["skiff"] and skiff["hull"] == "skiff" and skiff["upgrades"] == U.STARTER_FIT
    assert HULLS["skiff"]["combat"] == HULLS["rustwing"]["combat"] and HULLS["skiff"]["slots"] == HULLS["rustwing"]["slots"]
    old = pilot(12, ship=True)
    old.ships[0]["upgrades"] = ["afterburner"]
    old.ships.append(U.new_ship("lancer"))
    state = old.to_state()
    del state["fit_v"]
    fresh = Character.new(old.user_id, old.name, old.cls)
    fresh.load_state(state)
    assert fresh.ships[0]["upgrades"] == ["afterburner", "civilian_laser", "civilian_miner"]
    home = fresh.docked
    assert U.stored(fresh, home, "civilian_laser") == 1 and U.stored(fresh, home, "civilian_miner") == 1  # for the Lancer
    again = Character.new(old.user_id, old.name, old.cls)
    again.load_state(fresh.to_state())
    assert again.store == fresh.store  # only once


def test_skill_board_nodes_cost_more_the_further_they_are_from_your_class_start():
    c = Character.new(1, "Far", "gunner")
    home = c.home_node
    near = next(n for n, d in TREE.hops(home).items() if d == 1)
    far = max(TREE.hops(home), key=lambda n: TREE.hops(home)[n])
    assert c.node_price(near) == round(TREE.cost(near) * 1.2 / 10) * 10
    assert c.node_price(far) > 4 * TREE.cost(far)  # the far rim is over 4x the base price
    assert c.node_price("ks_vanguard") > Character.new(2, "V", "vanguard").node_price("ks_gunner") * 0 + 3000


def test_boards_reset_once_refunding_a_third(tmp_path):
    import json
    db = Database(str(tmp_path / "r.db"))
    c = Character.new(1, "Old", "gunner")
    c.sp = 99_999
    for _ in range(8):
        c.unlock(TREE.available(c.unlocked)[0])
    spent = c.board_spent()
    c.sp = 500
    db.save(c)
    state = json.loads(db.conn.execute("SELECT state FROM characters").fetchone()[0])
    state["sp_v"] = 2  # saved before the rebalance
    db.conn.execute("UPDATE characters SET state = ?", (json.dumps(state),))
    back = db.get(1)
    assert back.unlocked == {"ks_gunner"} and back.level == 1 and back.sp == 500 + round(spent / 3)
    assert "reset" in back.flags["notice"]
    db.save(back)
    again = db.get(1)
    assert again.sp == back.sp and again.sp_v == 3  # only once


def test_ships_keep_their_own_holds_and_stations_keep_stored_cargo():
    c = pilot(12, ship=True, gold=50_000)
    dock_at(c, "aurel_exchange")
    U.add_cargo(c, "veldite", 100)
    assert U.buy_hull(c, "mule")[0]
    mule = len(c.ships) - 1
    assert U.switch_ship(c, mule)[0] and c.cargo == {}  # the ore stayed in the Rustwing
    assert U.ship_hold(c, c.ships[0]) == {"veldite": 100}
    U.add_cargo(c, "veldite", 30)
    assert U.switch_ship(c, 0)[0] and c.cargo == {"veldite": 100} and c.ships[mule]["cargo"] == {"veldite": 30}
    ok, msg = U.store_cargo(c, "veldite", 40)
    assert ok and c.cargo == {"veldite": 60} and c.stash["aurel_exchange"] == {"veldite": 40}
    assert U.store_cargo(c)[0] and c.cargo == {} and c.stash["aurel_exchange"] == {"veldite": 100}
    dock_at(c, "port_calder")
    assert not U.load_cargo(c)[0]  # it stays where you left it
    dock_at(c, "aurel_exchange")
    assert U.load_cargo(c, "veldite")[0] and c.cargo == {"veldite": 100} and "aurel_exchange" not in c.stash
    assert not U.jettison(c, "veldite")[0]  # docked: store it instead
    in_space(c, "aurel")
    assert U.jettison(c, "veldite")[0] and c.cargo == {}


def test_cargo_screen_draws_docked_and_in_space(tmp_path):
    import cogs.station as S

    class Bot:
        db = Database(str(tmp_path / "c.db"))

    c = pilot(12, ship=True)
    U.add_cargo(c, "veldite", 50)
    c.stash["aurel_exchange"] = {"korvium": 5}
    screen = S.cargo_screen(Bot(), c)
    text = screen["embed"].description
    assert "Veldite" in text and "Aurel Prime Exchange" in text
    in_space(c, "teshra")
    assert "Veldite" in S.cargo_screen(Bot(), c)["embed"].description



def test_gas_pockets_damage_the_hull_and_can_break_it():
    from game import minigames as G
    c = pilot(level=12, ship=True)
    in_space(c, "teshra", "belt:veldite")
    assert G.start_mine(c, U.here(c, NOW), random.Random(5))[0]
    gas = c.game["volatile"][0]
    over, msg = G.mine(c, gas, random.Random(1))
    hull = U.hull_integrity(U.active_ship(c))
    assert "Gas pocket" in msg and 0.7 < hull < 0.95 and not over
    U.active_ship(c)["dmg"] = 0.99
    c.game["mined"].remove(gas)
    over, msg = G.mine(c, gas, random.Random(1))
    assert over and "breaks apart" in msg and c.game is None
    assert U.active_ship(c)["hull"] == "skiff" and not U.active_ship(c).get("dmg")  # a fresh clone-issue ship


def test_hull_damage_stays_until_you_pay_for_repairs():
    c = pilot(level=12, ship=True, gold=100)
    U.set_hull(c, 0.4)
    ship = U.active_ship(c)
    assert U.hull_integrity(ship) == pytest.approx(0.4)
    in_space(c, "teshra")
    assert not U.repair_ships(c)[0]  # in space
    dock_at(c, "aurel_exchange")
    assert U.repair_cost(ship) == round(U.REPAIR_FLOOR * 0.6)
    ok, msg = U.repair_ships(c)  # 100 Cr only goes part of the way
    assert ok and "partly" in msg and c.gold == 0 and 0.4 < U.hull_integrity(ship) < 1
    c.gold = 10_000
    assert U.repair_ships(c)[0] and U.hull_integrity(ship) == 1 and "dmg" not in ship
    assert not U.repair_ships(c)[0]


def test_pp_comes_from_jobs_not_from_doing_the_work():
    c = pilot(level=12, ship=True)
    assert "+24 PP" in earn_pp(c, "trade", 0.6)
    pp = c.pp
    c.cargo["tritan"] = 5
    in_space(c, "teshra")
    assert U.travel(c, "grave_drift", NOW)[0]
    for _ in range(10):
        U.transit_tick(c, NOW + 10_000, camps=False)
    # hauling cargo through gates is navigation practice, never PP
    assert c.location == "grave_drift" and c.pp == pp and prof(c, "navigation")["xp"] > 0


def test_corp_jobs_pay_each_profession_and_stay_buildable():
    import random
    from game import missions as MS
    profs, plans = set(), set()
    for cid, corp in MS.CORPS.items():
        for i in range(300):
            j = MS._make(cid, corp["stations"][0], random.Random(f"{cid}{i}"), "x")
            profs.add(j["prof"])
            if j["kind"] == "build":
                plans.add(j["bp"])
                assert j["reward"] < 60_000
    assert profs == {"mining", "industry", "research", "trade", "navigation", "hacking", "salvaging"}
    for b in plans:  # no structure kits, hulls or Tech III; Tech II only through invention
        bp = BLUEPRINTS[b]
        assert bp["makes"][0] != "hull" and not bp.get("drop_only")
        assert bp["makes"][0] != "goods" or COMMODITIES[bp["makes"][1]]["cat"] != "structure"


def test_research_commission_takes_a_researched_copy():
    import random
    from game import missions as MS
    c = pilot(level=12, ship=True, gold=100_000)
    dock_at(c, "aurel_exchange")
    job = next(j for i in range(400) for j in [MS._make("halvorsen", "aurel_exchange", random.Random(i), "x")]
               if j["kind"] == "bpc" and j["lvl"] == 1)
    job = dict(job, to="aurel_exchange", accepted=NOW, expires=NOW + 3600)
    c.missions.append(job)
    assert U.buy_blueprint(c, job["bp"])[0]
    bpo = c.bps[-1]
    U.start_copy(c, bpo["uid"], NOW)
    U.collect_jobs(c, NOW + 100_000)
    assert MS.have(c, job) == 0  # a level 0 copy doesn't count
    U.add_cargo(c, "data_cores", 10)
    assert U.start_research(c, bpo["uid"], NOW)[0]
    U.collect_jobs(c, NOW + 100_000)
    assert U.start_copy(c, bpo["uid"], NOW)[0]
    U.collect_jobs(c, NOW + 200_000)
    assert MS.have(c, job) == 1
    pp, copies = c.pp, len(c.bps)
    ok, msg = MS.deliver(c, job["id"], NOW + 1000)
    assert ok and c.pp > pp and len(c.bps) == copies - 1 and bpo in c.bps


def test_profession_guides_fit_discord():
    from game.profguide import page
    from game.professions import PROF_INFO
    for pid in ["", *PROF_INFO]:
        title, text = page(pid)
        assert len(text) <= 4096 and len(title) <= 256, pid


def test_research_makes_a_blueprint_cheaper_and_faster():
    c = pilot(level=12, ship=True, gold=50_000)
    dock_at(c, "aurel_exchange")
    bp = next(b for b in BLUEPRINTS if not BLUEPRINTS[b].get("needs"))
    assert U.buy_blueprint(c, bp)[0]
    bpo = c.bps[-1]
    minutes = U.job_minutes(c, bp, bpo["lvl"])
    assert not U.start_research(c, bpo["uid"], NOW)[0]  # no data cores
    U.add_cargo(c, "data_cores", 10)
    ok, msg = U.start_research(c, bpo["uid"], NOW)
    assert ok and len(U.research_jobs(c)) == 1 and c.cargo["data_cores"] == 10 - U.RESEARCH_CORES
    assert not U.start_research(c, bpo["uid"], NOW)[0]  # already in the lab
    assert not U.start_copy(c, bpo["uid"], NOW)[0]  # and busy for copying too
    done = U.collect_jobs(c, NOW + 10_000)
    assert "Research done" in done[0] and bpo["lvl"] == 1 and not c.jobs
    assert U.job_minutes(c, bp, bpo["lvl"]) < minutes
    U.start_copy(c, bpo["uid"], NOW)
    U.collect_jobs(c, NOW + 10 ** 6)
    assert next(b for b in c.bps if b["kind"] == "bpc")["lvl"] == 1  # copies keep the original's level
    assert sum(U.job_mats(c, bp, 1).values()) <= sum(U.job_mats(c, bp).values())
    assert prof(c, "research")["xp"] >= 1.5 and c.pp == 200  # lab work is practice, not PP


def test_salvaging_and_diplomacy_perks():
    c = pilot(level=12, ship=True)
    in_space(c, "grave_drift")
    rng = random.Random(3)
    assert U.salvage_drops(c, {"salvaged_parts": 10}, 3, rng) == {"salvaged_parts": 10}
    own_slice(c, "salvaging")
    out = U.salvage_drops(c, {"salvaged_parts": 10}, 3, rng)
    assert out["salvaged_parts"] > 13  # yield bonus plus the drones
    xp = prof(c, "salvaging")["xp"]
    U.salvage_pp(c, {"reaver_tags": 100})
    assert prof(c, "salvaging")["xp"] > xp
    own_slice(c, "diplomacy")
    U.work_for(c, "concord", 1.0)
    target, _ = U.triangle("concord")
    assert U.standing(c, "concord") > 1.0 and U.standing(c, target) > -1.0
    c.standing["concord"] = 1.0
    assert U.good_standing(c, "concord")  # Ambassador lowers the bar from 2 to 1


def test_territory_home_turf_and_hostile_space(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    sid = next(s for s in SYSTEMS if SYSTEMS[s]["sec"] < 0.5 and any(st["owner"] for st in SYSTEMS[s]["stations"]))
    st = next(st for st in SYSTEMS[sid]["stations"] if st["owner"])
    fac = st["owner"]
    for f in list(db.influence(sid)):  # hand the system to the station's faction
        db.add_influence(sid, f, -10_000)
    db.add_influence(sid, fac, 500)
    assert U.control_of(sid) == fac
    c = pilot(level=12, ship=True)
    c.location = sid
    assert U.territory(c) is None
    c.standing[fac] = 3.0
    dock_at(c, st["id"])
    assert U.territory(c) == "home" and "Friendly" in U.territory_note(c)
    assert U.price_discount(c) == pytest.approx(0.03 + U.HOME_DISCOUNT)
    U.set_hull(c, 0.5)
    home = U.repair_cost(U.active_ship(c), c)
    assert home < U.repair_cost(U.active_ship(c))
    c.standing[fac] = -2.0
    assert U.territory(c) == "hostile"
    assert U.gate_camp_chance(sid, c) > U.gate_camp_chance(sid)
    calm = U.AMBUSH_RATE * (1 - max(0.0, SYSTEMS[sid]["sec"])) ** 2
    assert U.threat_step(c) == pytest.approx(calm * U.HOSTILE_THREAT)
    c.standing[fac] = -3.5
    c.docked, c.site = None, f"station:{st['id']}"
    ok, msg = U.dock(c)
    assert not ok and "hold this system" in msg


def test_squads_need_you_in_the_right_place_and_not_busy(tmp_path):
    import asyncio
    from types import SimpleNamespace
    from cogs.battle import LobbyView
    db = Database(str(tmp_path / "s.db"))
    lead, mate = pilot(12, ship=True), pilot(12, ship=True)
    lead.user_id, mate.user_id = 1, 2
    dock_at(lead, "aurel_exchange")
    db.save(lead)
    cog = SimpleNamespace(bot=SimpleNamespace(db=db), busy=set())

    async def check():
        foot = LobbyView(cog, SimpleNamespace(id=1, display_name="Lead"))
        in_space(mate, "aurel")
        assert "dock there" in foot.not_here(mate)  # same system, but not at the station
        dock_at(mate, "aurel_exchange")
        assert foot.not_here(mate) is None
        mate.game = {"type": "mine", "site": "x"}
        assert "mining run" in foot.not_here(mate)
        mate.game = None
        ship = LobbyView(cog, SimpleNamespace(id=1, display_name="Lead"), site={"id": "s", "name": "Site", "level": 5})
        assert "undock" in ship.not_here(mate)
        in_space(mate, "aurel")
        assert ship.not_here(mate) is None
        mate.transit = {"kind": "warp", "legs": [NOW + 30], "to": "x", "name": "x"}
        assert "mid-warp" in ship.not_here(mate)
    asyncio.run(check())


def test_belts_are_shared_run_dry_and_regrow(tmp_path):
    import time as _t
    from game import minigames as G
    db = Database(str(tmp_path / "b.db"))
    assert U.BELTS is db
    now = _t.time()
    size = U.belt_size("teshra")
    assert U.belt_left("teshra", "veldite", now) == size and "100% left" in U.belt_note("teshra", "veldite", now)
    a, b = pilot(12, ship=True), pilot(12, ship=True)
    in_space(a, "teshra", "belt:veldite")
    assert G.start_mine(a, U.here(a, now), random.Random(5))[0]
    G.mine(a, a.game["rich"].index(3), random.Random(5))
    taken = size - U.belt_left("teshra", "veldite", now)
    assert taken == a.cargo["veldite"] > 0  # what one pilot mines is gone for everyone
    U.belt_take("teshra", "veldite", size, now)  # the rest of the server strips it
    assert U.belt_left("teshra", "veldite", now) == 0 and "mined out" in U.belt_note("teshra", "veldite", now)
    in_space(b, "teshra", "belt:veldite")
    assert "mined out" in G.start_mine(b, U.here(b, now), random.Random(1))[1]
    tomorrow = now + 86400
    assert U.belt_left("teshra", "veldite", tomorrow) == size  # regrows at the daily reset
    assert U.belt_size("grave_drift") > size  # dangerous space holds more ore


def test_mining_game_stops_when_the_belt_runs_dry(tmp_path):
    import time as _t
    from game import minigames as G
    Database(str(tmp_path / "b2.db"))
    now = _t.time()
    c = pilot(12, ship=True)
    in_space(c, "teshra", "belt:veldite")
    assert G.start_mine(c, U.here(c, now), random.Random(5))[0]
    U.belt_take("teshra", "veldite", U.belt_size("teshra") - 5, now)  # only 5 units left
    best = c.game["rich"].index(3)
    over, msg = G.mine(c, best, random.Random(5))
    assert over and "mined out" in msg and c.cargo["veldite"] == 5


def test_an_old_timed_mining_run_pays_out_once(tmp_path):
    db = Database(str(tmp_path / "o.db"))
    c = pilot(12, ship=True)
    c.mining = {"system": "teshra", "ore": "veldite", "start": NOW, "mult": 1.0}
    db.save(c)
    back = db.get(c.user_id)
    assert back.mining is None and back.cargo.get("veldite", 0) > 0 and "old mining run" in back.flags["notice"]
    assert db.get(c.user_id).cargo["veldite"] == back.cargo["veldite"]  # only once


def test_space_fights_are_ship_against_ship():
    from game.combat import Fighter, pick_enemies
    from game.data import ENEMIES
    ships = {e["id"] for e in ENEMIES if e.get("ship")}
    c = pilot(12, ship=True)
    me = Fighter.from_character(c, in_ship=True)
    c.level, c.unlocked = 40, set(c.unlocked)
    assert Fighter.from_character(c, in_ship=True).stats == me.stats  # level, class and gear stay on foot
    assert me.sprite["shape"] == "runner" and "sh_overheat" in me.abilities and not me.passives.get("unarmed")
    for region in ("high", "low", "null"):  # space enemies are ships, foot enemies never are
        pool = U.ship_enemy_pool({"sec": {"high": 0.8, "low": 0.3, "null": 0.0}[region]}, None, 5)
        assert set(pool) <= ships
        assert all(f.enemy_id in ships for f in pick_enemies(5, 1, random.Random(1), pool_ids=pool))
    assert all(f.enemy_id not in ships for f in pick_enemies(20, 4, random.Random(1)))
    assert set(U.ship_enemy_pool({"id": "wh-abc"})) >= {"sleeper_sentry", "sleeper_watchman", "sleeper_guardian",
                                                         "sleeper_preserver"}
    drones = U.ship_enemy_pool({"sec": 0.7}, {"enemies": ["scrap_drone", "rogue_ai"]})
    assert all("drone" in x or x == "scav_raider" for x in drones)
    assert "reaver_bs" in U.ship_enemy_pool({"sec": 0.8}, None, 20)  # a battleship in high-sec draws heavier pirates


def test_what_you_fit_is_what_your_ship_can_do():
    from game.combat import Fighter, run_battle, pick_enemies
    c = pilot(12, ship=True)
    rw = U.active_ship(c)
    rw["upgrades"] = ["civilian_miner", "shield_booster", "afterburner"]  # no guns
    stats, moves, passives = U.ship_fight(c)
    assert stats["str"] == 0 and stats["mag"] > 0 and passives["unarmed"]
    assert set(moves) == {"sh_shield_boost", "sh_afterburn"}
    me = Fighter.from_ship(c)
    r = run_battle([me], pick_enemies(1, 1, random.Random(0), pool_ids=["rogue_drone"]), seed=0)
    assert not any("Rustwing fires on" in ln for ln in r.log) and any("no guns" in ln or "Shield Boost" in ln
                                                                       for ln in r.log)
    rw["upgrades"] = ["pulse_laser", "pulse_laser"]
    big = U.new_ship("sovereign")
    big["upgrades"] = ["pulse_laser"] * U.hardpoints("sovereign")
    c.ships.append(big)
    c.active_ship = len(c.ships) - 1
    assert "sh_broadside" in U.ship_abilities(c) and U.ship_level(c) > 15
    mule = U.new_ship("mule")
    mule["upgrades"] = ["civilian_laser"]
    c.ships.append(mule)
    c.active_ship = len(c.ships) - 1
    assert U.ship_level(c) <= 3  # haulers aren't matched against warships


def test_space_danger_comes_from_the_place_and_the_hull():
    assert U.space_danger(1.0) == 1 and U.space_danger(0.5) == 4  # high-sec: a Rustwing can cope
    assert U.space_danger(0.4) == 20 and U.space_danger(0.0) == 30  # low and null: bring a warship
    for sid, s in SYSTEMS.items():  # every fight type respects the band floors
        lo, _ = U.anomaly_levels(s["sec"])
        assert lo >= U.BAND_FLOOR[U.sec_band(s)]
    from game import security as SEC
    m = next(x for x in SEC.offers("vashti_port", NOW))
    assert SEC.site_for(m)["level"] >= U.danger_floor(SYSTEMS[m["system"]]) >= 20


def test_security_missions_levels_pay_and_standing():
    from game import security as SEC
    now = NOW
    assert SEC.office("port_calder") is None and SEC.offers("port_calder", now) == []
    high = SEC.offers("teshra_customs", now)
    assert [m["level"] for m in high] == [1, 1, 1, 2, 2, 3] and all(m["faction"] == "concord" for m in high)
    assert {m["level"] for m in SEC.offers("vashti_port", now)} == {4, 5, 6, 7, 8, 9}
    c = pilot(12, ship=True)
    dock_at(c, "teshra_customs")
    l1 = high[0]
    ok, msg = SEC.accept(c, l1["id"], now)
    assert ok and "Rustwing" in msg
    assert not SEC.accept(c, l1["id"], now)[0]
    in_space(c, l1["system"])
    site = next(x for x in U.sites(c, now) if x.get("mission") == l1["id"])
    assert site["kind"] == "combat" and site["level"] == SEC.ENEMY_LEVEL[1]
    other = pilot(12, ship=True)
    in_space(other, l1["system"])
    assert not any(x.get("mission") for x in U.sites(other, now))  # only the holder sees the pocket
    gold, ap, before = c.gold, c.ap, U.standing(c, "concord")
    note = SEC.complete(c, l1["id"])
    assert "Mission complete" in note and c.gold == gold + l1["credits"] and c.ap == ap + l1["lp"]
    assert U.standing(c, "concord") > before and not SEC.active(c)
    dock_at(c, "teshra_customs")
    assert not SEC.accept(c, l1["id"], now)[0]  # done is done
    c.standing["concord"] = -2
    assert "standing" in SEC.accept(c, high[1]["id"], now)[1]
    c.standing["concord"] = 0.5
    assert SEC.accept(c, high[1]["id"], now)[0]
    assert SEC.abandon(c, high[1]["id"])[0] and U.standing(c, "concord") < 0.5


def test_level_1_security_missions_are_shared_and_respawn_elsewhere():
    from game import security as SEC
    now = NOW
    board = SEC.offers("teshra_customs", now)
    l1 = [m for m in board if m["level"] == 1]
    assert len(l1) == 3 and SEC.site_for(l1[0])["toughness"] > 1
    c, other = pilot(12, ship=True), pilot(12, ship=True)
    dock_at(c, "teshra_customs")
    dock_at(other, "teshra_customs")
    ok, msg = SEC.accept(c, l1[0]["id"], now)
    assert ok and "new level 1 mission" in msg
    assert all(m["id"] != l1[0]["id"] for m in SEC.offers("teshra_customs", now))  # gone for everyone
    assert not SEC.accept(other, l1[0]["id"], now)[0]
    new = [m for sid in SEC.high_offices() for m in SEC.offers(sid, now) if m["id"].startswith("r")]
    assert len(new) == 1 and new[0]["station"] != "teshra_customs" and new[0]["level"] == 1
    dock_at(other, new[0]["station"])
    assert SEC.accept(other, new[0]["id"], now)[0]  # the replacement can be taken, and makes another
    assert sum(m["id"].startswith("r") for sid in SEC.high_offices() for m in SEC.offers(sid, now)) == 1
    later = now + SEC.BOARD_HOURS * 3600
    assert not any(m["id"].startswith("r") for m in SEC.offers("teshra_customs", later))  # boards turn over


def test_combat_anomalies_vary_and_harder_fights_pay_more_lp():
    from game.combat import merc_lp
    seen = set()
    for day in range(40):
        for sid in ("teshra", "kessra", "brightwater", "grave_drift"):
            for a in U.anomalies(sid, day):
                if a["kind"] == "combat":
                    lo, hi = U.anomaly_levels(SYSTEMS[sid]["sec"])
                    assert lo <= a["level"] <= hi
                    seen.add((sid, a["level"]))
    assert len({lv for s, lv in seen if s == "kessra"}) >= 4  # high-sec anomalies come in different sizes
    assert merc_lp(1, 1.0, 1) < merc_lp(1, 1.0, 4) == merc_lp(1) < merc_lp(1, 1.0, 20)


def test_every_ship_has_its_own_battle_sprite():
    from game.art import sprite
    from game.combat import Fighter
    from game.data import ENEMIES
    from game.ship_sprites import SHIP_SHAPES
    for hull, h in HULLS.items():
        spec = {"shape": h.get("faction") or h["shape"], "size": h.get("size", 1), "color": h["color"], "ship": True}
        assert spec["shape"] in SHIP_SHAPES
        img = sprite(spec, 120)
        assert img.getbbox() and sprite(spec, 120, flip=True, dead=True).getbbox()
    for e in ENEMIES:
        if e.get("ship"):
            assert e["sprite"]["shape"] in SHIP_SHAPES and 1 <= e["sprite"]["size"] <= 5
            assert sprite(dict(e["sprite"], ship=True), 120).getbbox()
    c = pilot(12, ship=True)
    f = Fighter.from_ship(c)
    assert f.sprite["shape"] == "runner" and f.sprite["ship"] and f.sprite["label"] == c.name
    assert f.sprite["sub"] == "Rustwing" and f.name == f"{c.name}'s Rustwing"  # the log still says whose ship


def test_fight_odds_guide_but_never_change_a_fight():
    c = pilot(12, ship=True)
    mine = U.ship_level(c)
    assert U.fight_odds(c, mine)[1] == "fair" and U.fight_odds(c, mine + 3)[1] == "tough"
    assert U.fight_odds(c, mine + 8)[1] == "deadly"
    from game import security as SEC
    m = SEC.offers("teshra_customs", NOW)[0]
    assert "for your Rustwing" in SEC.describe(m, c)


def test_ship_balance_guards():
    """Coarse guards from the phase 4 balance pass: the starter can do level 1 missions, a fitted faction frigate
    clears level 2 ones, and ship bounties outgrow repairs as fights get bigger."""
    from game import security as SEC
    from game.combat import Fighter, pick_enemies, run_battle

    def wins(hull, upgrades, level, sec, n=20, toughness=1.0):
        won = 0
        for i in range(n):
            c = pilot(12)
            s = U.new_ship(hull)
            s["upgrades"] = upgrades
            c.ships, c.active_ship = [s], 0
            en = pick_enemies(level, 1, random.Random(i), [level],
                              pool_ids=U.ship_enemy_pool({"sec": sec}, None, level), squad_bonus=0,
                              toughness=toughness)
            won += run_battle([Fighter.from_ship(c)], en, seed=i).winner == "players"
        return won / n

    assert 0.6 <= wins("rustwing", list(U.STARTER_FIT), SEC.ENEMY_LEVEL[1], 0.9, n=40, toughness=SEC.TOUGHNESS[1]) < 0.95
    assert wins("halberd", ["pulse_laser", "pulse_laser", "shield_booster", "weapon_battery"],
                SEC.ENEMY_LEVEL[2], 0.8) >= 0.9
    assert wins("rustwing", list(U.STARTER_FIT), SEC.ENEMY_LEVEL[3], 0.8) <= 0.1  # level 3 is not for starters
    bounties = [U.ship_bounty(lv) for lv in (3, 9, 16, 21)]
    assert bounties == sorted(bounties) and bounties[0] > U.repair_cost(dict(U.new_ship("rustwing"), dmg=0.6))


def test_skill_board_pace():
    """SP per fight stays nearly flat with level (no snowball), and a third class license costs a lot more."""
    from game.combat import merc_sp
    from game.skilltree import THIRD_LICENSE_SP, TREE
    assert 50 <= merc_sp(1, 1) <= 60 and merc_sp(40, 1) < 1.4 * merc_sp(1, 1)
    c = pilot(5)
    second, third = [k for k in sorted(TREE.keystones) if k not in c.unlocked][:2]
    plain = c.node_price(third)
    c.unlocked.add(second)
    assert c.node_price(third) == plain + THIRD_LICENSE_SP
    c.unlocked.add(third)
    assert all(c.node_price(k) < THIRD_LICENSE_SP for k in TREE.keystones)  # no surcharge once you hold 3


def test_license_board_prices_layout_and_ranks():
    import itertools
    import math
    from game.professions import SHIP_TREE as T, ship_available, ship_price, ship_rank, unlock_ship
    # cheap to start: basic module licenses 100, Tech II 400; only the big hulls cost thousands
    assert T.cost("lic_pulse_laser") == 100 and T.cost("lic_pulse_laser_t2") == 400
    assert T.cost("sk_gunnery2") <= 300 and T.cost("lic_aegis_throne") >= 6000
    # layout: every branch runs outward from the centre, and no two nodes sit on top of each other
    r = {n: math.dist(v["pos"], (50, 50)) for n, v in T.nodes.items()}
    assert all(r[n] > r[v["parent"]] for n, v in T.nodes.items() if v.get("parent"))
    assert min(math.dist(T.nodes[a]["pos"], T.nodes[b]["pos"]) for a, b in itertools.combinations(T.nodes, 2)) > 5
    for n, v in T.nodes.items():  # ...and each region stays in its own wedge
        if v.get("parent") and v["parent"] != "ship_root":
            assert T.nodes[v["parent"]]["region"] == v["region"], n
    # a ranked license: 5 ranks at 100-500 LP, each +10% missile damage
    c = pilot(5)
    c.ap = 10_000
    assert unlock_ship(c, "sk_combat_mods")[0] and unlock_ship(c, "lic_missile_launcher")[0]
    ship = U.new_ship("lancer")
    ship["upgrades"] = ["missile_launcher"]
    c.ships, c.active_ship = [ship], 0
    base = U.ship_combat(c)["str"]
    paid = []
    for _ in range(5):
        price = ship_price(c, "rk_missile_spec")
        ok, msg = unlock_ship(c, "rk_missile_spec")
        assert ok, msg
        paid.append(price)
    assert paid == [100, 200, 300, 400, 500] and ship_rank(c, "rk_missile_spec") == 5
    assert not unlock_ship(c, "rk_missile_spec")[0] and "rk_missile_spec" not in ship_available(c)
    assert U.ship_combat(c)["str"] > base * 1.45
    assert unlock_ship(c, "lic_missile_launcher_t2")[0]  # the ranked skill leads on to Tech II


def test_faction_hull_skills_boost_only_that_faction_and_size():
    from game.professions import grant_ship_node, unlock_ship
    c = _in_hull(pilot(20, ship=True), "halberd")
    grant_ship_node(c, "lic_rampart")
    c.ap = 100_000
    base = U.ship_combat(c)
    for _ in range(5):
        assert unlock_ship(c, "hs_concord_1")[0]
    after = U.ship_combat(c)
    assert after["str"] > base["str"] * 1.2 and after["armor"] > base["armor"] * 1.2  # +25% lasers and armor
    _in_hull(c, "rampart")  # a Concord battlecruiser: the frigate skill doesn't count there
    cruiser = U.ship_combat(c)
    for _ in range(5):
        assert unlock_ship(c, "hs_concord_2")[0]
    assert U.ship_combat(c)["str"] > cruiser["str"] * 1.2


def test_license_revamp_refunds_overpaid_lp():
    from game.data import LICENSE_PRICES_V3
    from game.professions import refund_license_prices
    c = pilot(5)
    c.ship_nodes += ["sk_combat_mods", "lic_pulse_laser", "lic_pulse_laser_t2"]
    c.ap = 0
    back = refund_license_prices(c, LICENSE_PRICES_V3)
    assert back == LICENSE_PRICES_V3["lic_pulse_laser_t2"] - 400 and c.ap == back


def test_capitals_are_crafted_and_insurance_is_a_sink():
    from game.data import BLUEPRINTS
    c = pilot(5)
    c.gold = 10 ** 8
    ok, why = U.buy_hull(c, "aegis_throne")
    assert not ok and "blueprint" in why
    assert all(f"bp_{h}" in BLUEPRINTS for h in ("arbiter", "liberator", "pyre_saint", "aegis_throne", "open_sky", "last_rite"))
    s = U.new_ship("rampart")
    c.ships.append(s)
    c.active_ship = len(c.ships) - 1
    gold = c.gold
    ok, _ = U.insure_ship(c, NOW)
    premium, payout = U.insurance(s)
    assert ok and c.gold == gold - premium and payout > premium and U.insured(s, NOW + 86400)
    lost, _ = U.lose_ship(c, NOW + 3600, random.Random(1))
    assert lost["insurance"] == payout and c.gold == gold - premium + payout
    assert U.ship_bounty(28) < U.ship_bounty(21) * 2.5  # late bounties grow slower


def test_afk_mining_is_slow_banked_on_stop_or_warp(tmp_path):
    import time as _t
    from game import minigames as G
    Database(str(tmp_path / "afk.db"))  # fresh belts
    now = _t.time()
    c = pilot(12, ship=True)
    in_space(c, "teshra", "belt:veldite")
    ok, msg = G.start_afk(c, U.here(c, now), now, random.Random(1))
    assert ok and "auto-mine" in msg and c.mining["afk"] and c.game is None
    assert not G.start_mine(c, U.here(c, now), random.Random(1))[0]  # one or the other
    unit, cycles = c.mining["unit"], c.mining["cycles"]
    one_game = U.AFK_GAME_POINTS * cycles / 8 * unit
    assert abs(U.afk_units(c, now + U.AFK_GAME_MINUTES * 60) - one_game) <= 1  # a game's worth per 7.5 minutes
    assert U.afk_units(c, now + 99 * 3600) == U.afk_units(c, now + U.AFK_MAX_HOURS * 3600)  # shuts down
    note = U.stop_afk(c, now + 1800, random.Random(1))
    assert c.mining is None and c.cargo.get("veldite", 0) > 0 and "Auto-mining stopped" in note
    # warping off banks it too
    G.start_afk(c, U.here(c, now), now, random.Random(1))
    before = c.cargo.get("veldite", 0)
    ok, _ = U.warp(c, next(s["id"] for s in U.sites(c, now) if s["kind"] == "station"), now + 900)
    assert ok and c.mining is None and c.cargo["veldite"] > before


def test_every_station_screen_draws_docked_and_in_space():
    """A screen that crashes shows players "Something went wrong drawing that screen" (the Mining screen did)."""
    import inspect
    from cogs import station as S
    screens = [f for n, f in vars(S).items() if n.endswith("_screen") and callable(f)
               and list(inspect.signature(f).parameters)[:2] in (["c"], ["c", "note"])]
    assert S.mining_screen in screens
    for where in ("cinder_foundry", "port_calder", "space"):
        c = pilot(12, ship=True)
        c.flags["rustwing"] = True
        c.cargo = {"veldite": 500}
        if where == "space":
            in_space(c, "teshra", "belt:veldite")
        else:
            c.docked, c.location = where, STATIONS[where]["system"]
        for screen in screens:
            screen(c)


def test_old_saves_move_into_station_storage():
    old = pilot(12, ship=True)
    old.ships.append(U.new_ship("mule"))
    state = old.to_state()
    del state["store_v"]
    state.update(parts=["shield_booster", "shield_booster"], blueprints=["bp_med_gel", "bp_mule"], store={}, bps=[],
                 jobs=[{"bp": "bp_med_gel", "done_at": NOW + 60, "research": True},
                       {"bp": "bp_mule", "done_at": NOW + 60}])
    state["flags"] = dict(state["flags"], bp_lvl={"bp_med_gel": 2})
    c = Character.new(old.user_id, old.name, old.cls)
    c.load_state(state)
    home = c.docked
    assert U.stored(c, home, "shield_booster") == 2 and not c.parts and not c.blueprints
    assert {b["bp"]: (b["kind"], b["lvl"], b["at"]) for b in c.bps} == {"bp_med_gel": ("bpo", 2, None),
                                                                        "bp_mule": ("bpo", 0, None)}
    assert c.ships[1]["at"] == home and "at" not in c.ships[0]
    U.collect_jobs(c, NOW + 120)
    assert c.bps[0]["lvl"] == 3 and [s["hull"] for s in c.ships] == ["rustwing", "mule", "mule"]


def test_ships_stay_parked_where_you_leave_them():
    c = pilot(12, ship=True, gold=10 ** 6)
    dock_at(c, "aurel_exchange")
    assert U.buy_hull(c, "mule")[0] and c.ships[1]["at"] == "aurel_exchange"
    assert U.switch_ship(c, 1)[0] and c.ships[0]["at"] == "aurel_exchange" and "at" not in c.ships[1]
    dock_at(c, "kessra_complex")
    ok, msg = U.switch_ship(c, 0)
    assert not ok and "parked at" in msg  # the Rustwing is back at Aurel
    assert U.ships_here(c) == [1]


def test_how_to_play_fits_discord_limits():
    import cogs.menu as M
    pages = M.how_pages()
    assert "".join(p.replace("\n", "") for p in pages) == M.HOW_TO_PLAY.replace("\n", "")  # nothing lost
    for i in range(len(pages)):
        e = M._how_embed(i)
        assert len(e.description) <= 4096 and len(e) <= 6000


def test_blueprints_drop_better_in_harder_places():
    rng = random.Random(3)
    def tiers(level):
        got = [U.roll_blueprint(level, rng, 1.0) for _ in range(600)]
        return {U.bp_tier(d[0]) for d in got}, sum(d[1] == "bpo" for d in got)
    easy, easy_bpo = tiers(3)
    hard, _ = tiers(26)
    assert easy <= {1, 2} and 1 in easy and 0 < easy_bpo < 150  # mostly copies, some originals
    assert 4 in hard and 1 not in hard
    assert U.roll_blueprint(10, rng, 0.0) is None
    assert U.bp_tier("bp_aegis_throne") == 5 and U.bp_tier("bp_med_gel") == 1


def test_dropped_blueprints_are_yours_anywhere_and_survive_your_ship():
    c = pilot(12, ship=True)
    in_space(c, "teshra", "station:port_calder")
    note = U.grant_blueprint(c, ("bp_med_gel", "bpc", 3))
    assert "any industry office" in note and c.bps[-1]["at"] is None
    in_space(c, "kessra")
    U.grant_blueprint(c, ("bp_mule", "bpo", None))
    lost, _ = U.die(c, NOW, random.Random(1))
    assert not lost.get("bps") and sorted(b["bp"] for b in c.bps) == ["bp_med_gel", "bp_mule"]


def test_security_missions_point_the_way_and_show_up_in_the_warp_list(tmp_path):
    """Player report: an accepted mission's site wasn't in the warp list. It's in a neighbouring system, so the
    space screen now names the gate to take, and the site is there once you arrive."""
    import cogs.menu as M
    from game import security as SEC

    class Bot:
        db = Database(str(tmp_path / "t.db"))

    class User:
        id, guild = 1, None

    bot, c = Bot(), pilot(12, ship=True)
    c.flags["rustwing"] = True
    dock_at(c, "halcyon_bastion")
    m = next(x for x in SEC.offers("halcyon_bastion", NOW) if x["system"] != c.location)
    assert SEC.accept(c, m["id"], NOW)[0] and U.undock(c)[0]
    bot.db.save(c)

    def warp_options():
        screen = M.hub_screen(bot, User())
        sel = next(i.item for i in screen["view"].children if getattr(i.item, "options", None))
        return screen["content"], sel.options
    text, opts = warp_options()
    gate = next(o for o in opts if o.value == f"gate:{m['system']}")
    assert m["name"] in text and "🎯" in gate.label and m["name"] in gate.description
    c = bot.db.get(1)
    c.location, c.site = m["system"], None
    bot.db.save(c)
    text, opts = warp_options()
    assert any(o.value == f"mission:{m['id']}" for o in opts) and "is here" in text


# ---------------------------------------------------------------- 🏪 Exchange: the player market
def _traders(tmp_path):
    from game.db import Database as DB
    db = DB(str(tmp_path / "x.db"))
    a = pilot(12, ship=True, gold=10 ** 5)
    a.user_id, a.name = 11, "Seller"
    b = pilot(12, ship=True, gold=10 ** 5)
    b.user_id, b.name = 12, "Buyer"
    dock_at(a, "aurel_exchange")
    dock_at(b, "kessra_complex")  # same region (Concord Core), another system
    return db, a, b


def test_exchange_lists_in_the_region_and_delivers_to_the_listing_station(tmp_path):
    from game import exchange as X
    db, a, b = _traders(tmp_path)
    U.store_add(a, "aurel_exchange", "shield_booster", 3)
    val = X.value("item", "shield_booster")
    gold = a.gold
    ok, msg = X.create(db, a, "s-shield_booster", 3, val, NOW)
    assert ok and not U.stored(a, "aurel_exchange", "shield_booster") and a.gold < gold  # fee paid
    x = db.listings("concord_core")[0]
    ok, msg = X.buy(db, b, x["id"], 2, NOW + 60)
    assert ok and U.stored(b, "aurel_exchange", "shield_booster") == 2 and "fly there" in msg
    assert not X.buy(db, a, x["id"], 1, NOW + 60)[0]  # your own
    far = pilot(12, ship=True, gold=10 ** 5)
    far.user_id = 13
    dock_at(far, "cinder_foundry")  # Ashen Marches: another region
    assert "region" in X.buy(db, far, x["id"], 1, NOW + 60)[1]
    gold = a.gold
    notes = X.collect(db, a, NOW + 120)
    assert a.gold == gold + int(2 * val * (1 - X.SALES_TAX)) and notes


def test_npc_buyers_are_slow_and_stop_above_value(tmp_path):
    from game import exchange as X
    db, a, b = _traders(tmp_path)
    val = X.value("item", "shield_booster")
    U.store_add(a, "aurel_exchange", "shield_booster", 20)
    X.create(db, a, "s-shield_booster", 10, val, NOW)
    X.create(db, a, "s-shield_booster", 10, int(val * 1.5), NOW)
    X.settle_region(db, "concord_core", NOW + 86400)
    fair, dear = sorted(db.listings_of(a.user_id), key=lambda x: x["price"])
    assert 0 < 10 - fair["qty"] <= 4  # about 2 a day per region at the value
    assert dear["qty"] == 10  # too dear for NPCs
    X.settle_region(db, "concord_core", NOW + 86400)  # settling twice changes nothing
    assert db.listing(fair["id"])["qty"] == fair["qty"]


def test_listings_expire_back_into_storage_and_can_be_cancelled(tmp_path):
    from game import exchange as X
    db, a, b = _traders(tmp_path)
    U.store_add(a, "aurel_exchange", "pulse_rifle", 1)
    X.create(db, a, "s-pulse_rifle", 1, 10 ** 6, NOW)
    notes = X.collect(db, a, NOW + (X.LIST_DAYS + 1) * 86400)
    assert U.stored(a, "aurel_exchange", "pulse_rifle") == 1 and "expired" in notes[0] and not db.listings_of(a.user_id)
    assert U.buy_blueprint(a, "bp_mule")[0]
    bpo = a.bps[-1]
    ok, _ = X.create(db, a, f"b-{bpo['uid']}", 1, 5000, NOW)
    assert ok and bpo not in a.bps
    x = db.listings_of(a.user_id)[0]
    assert X.demand_class("bp", "bp_mule") is None  # blueprints: players only
    assert X.cancel(db, a, x["id"], NOW)[0] and a.bps[-1]["bp"] == "bp_mule" and a.bps[-1]["at"] is None


def test_ships_sell_parked_and_arrive_parked(tmp_path):
    from game import exchange as X
    db, a, b = _traders(tmp_path)
    assert U.buy_hull(a, "mule")[0]
    i = len(a.ships) - 1
    assert X.create(db, a, f"p-{U.active_ship(a) and a.active_ship}", 1, 100, NOW)[0] is False  # not the one you fly
    ok, _ = X.create(db, a, f"p-{i}", 1, 3000, NOW)
    assert ok and len(a.ships) == 1
    x = db.listings_of(a.user_id)[0]
    assert X.buy(db, b, x["id"], 1, NOW)[0]
    assert b.ships[-1]["hull"] == "mule" and b.ships[-1]["at"] == "aurel_exchange"


def test_crafting_pays_and_shops_never_undercut_crafters():
    from game import exchange as X
    from game.data import ITEMS as IT, PARTS as PT, build_cost
    for bp in BLUEPRINTS.values():
        kind, pid, _ = bp["makes"]
        table = {"item": IT, "part": PT, "hull": HULLS}.get(kind)
        if not table:
            continue
        xkind = "ship" if kind == "hull" else "item"
        val = X.value(xkind, pid)
        assert val > build_cost(kind, pid) * 1.3, pid  # worth making
        price = table[pid].get("price")
        if price and not table[pid].get("crafted"):
            assert price > val * 1.4, pid  # the shop costs more than a crafted one
    for k, it in IT.items():  # nothing bought in a shop sells to NPCs at a profit
        if it.get("price") and not it.get("crafted"):
            assert X.value("item", k) * X.NPC_MAX < it["price"], k
    for k, p in PT.items():
        if p.get("price") and not p.get("crafted"):
            assert X.value("item", k) * X.NPC_MAX < p["price"], k
    c = pilot(12, ship=True, gold=10 ** 6)
    dock_at(c, "aurel_exchange")
    assert not U.buy_part(c, "gravimetric_rig")[0] and not c.buy("plasma_cannon")[0]  # craft-only


def test_exchange_screens_draw(tmp_path):
    from game import exchange as X
    import cogs.trade as TR
    db, a, b = _traders(tmp_path)

    class Bot:
        pass
    bot = Bot()
    bot.db = db
    U.store_add(a, "aurel_exchange", "med_gel", 4)
    U.store_add(a, "aurel_exchange", "shield_booster", 1)
    X.create(db, a, "s-shield_booster", 1, 300, NOW)
    for screen in (TR.exchange_screen(bot, a), TR.exchange_screen(bot, b),
                   TR.exchange_buy_screen(bot, b, db.listings_of(a.user_id)[0]["id"]),
                   TR.exchange_sell_screen(bot, a, "s-med_gel")):
        e = screen["embed"]
        assert len(e.description) <= 4096
        rows = {}
        for i in screen["view"].children:
            rows[i.item.row] = rows.get(i.item.row, 0) + 1
            if hasattr(i.item, "options"):
                vals = [o.value for o in i.item.options]
                assert len(vals) == len(set(vals)) <= 25
        assert all(n <= 5 for n in rows.values())


def test_exchange_sells_goods_and_carried_gear(tmp_path):
    """Player request: players can sell anything to each other: goods, colony goods, clothes, blueprints, ships."""
    from game import exchange as X
    import cogs.trade as TR
    db, a, b = _traders(tmp_path)
    a.stash["aurel_exchange"] = {"alloy_plating": 30}
    a.cargo["tritan"] = 50
    a.gear += ["kevlite_vest", "kevlite_vest"]
    a.equipped["armor"] = "kevlite_vest"
    a.supplies["med_gel"] = 3
    codes = {code: n for code, _, n in X.listable(a)}
    assert codes["g-alloy_plating"] == 30 and codes["g-tritan"] == 50
    assert codes["k-kevlite_vest"] == 1 and codes["k-med_gel"] == 3  # the worn vest stays on
    assert X.create(db, a, "g-alloy_plating", 20, 100, NOW)[0] and a.stash["aurel_exchange"]["alloy_plating"] == 10
    assert X.create(db, a, "k-kevlite_vest", 1, 500, NOW)[0]
    assert a.gear.count("kevlite_vest") == 1 and a.equipped["armor"] == "kevlite_vest"
    X.settle_region(db, "concord_core", NOW + 5 * 86400)  # NPCs leave player goods alone
    goods = next(x for x in db.listings_of(a.user_id) if x["kind"] == "goods")
    assert goods["qty"] == 20 and X.eta_text(goods) == "players only"
    assert X.buy(db, b, goods["id"], 20, NOW + 60)[0] and b.stash["aurel_exchange"]["alloy_plating"] == 20
    vest = next(x for x in db.listings_of(a.user_id) if x["kind"] == "item")
    assert X.buy(db, b, vest["id"], 1, NOW + 60)[0] and U.stored(b, "aurel_exchange", "kevlite_vest") == 1

    class Bot:
        pass
    bot = Bot()
    bot.db = db
    for screen in (TR.exchange_screen(bot, a), TR.exchange_sell_screen(bot, a, "g-tritan"), TR.ptrade_screen(bot, a)):
        ids = [i.item.custom_id for i in screen["view"].children]
        assert len(ids) == len(set(ids))
        for i in screen["view"].children:
            assert len(getattr(i.item, "options", [])) <= 25


def test_pilots_can_hand_over_goods(tmp_path):
    from game import trading as TD
    db, a, b = _traders(tmp_path)
    dock_at(b, "aurel_exchange")
    db.save(a)
    db.save(b)
    a.stash["aurel_exchange"] = {"bio_serum": 8}
    ok, msg = TD.make_offer(db, a, "g-bio_serum", b.user_id, 8, 0, NOW)
    assert ok, msg
    assert not a.stash.get("aurel_exchange", {}).get("bio_serum")
    db.save(a)
    t = next(t for t in db.trades_of(b.user_id) if t["to_id"] == b.user_id)
    ok, msg = TD.accept(db, b, t["id"], NOW + 60)
    assert ok, msg
    assert b.stash["aurel_exchange"]["bio_serum"] == 8


# ---------------------------------------------------------------- invention and Tech II
def test_invention_turns_a_tech1_copy_into_a_tech2_copy():
    c = pilot(12, ship=True, gold=10 ** 6)
    dock_at(c, "aurel_exchange")
    assert not U.buy_blueprint(c, "bp_shield_booster_t2")[0]  # not for sale
    t1 = _copy(c, "bp_shield_booster")
    runs = t1["runs"]
    assert "Data Cores" in U.start_invent(c, t1["uid"], NOW)[1]
    U.add_cargo(c, "data_cores", 20)
    t2, fee, cores, minutes, chance, t2_runs = U.invent_cost(c, t1)
    assert t2 == "bp_shield_booster_t2" and 0.4 <= chance <= 0.5 and t2_runs == 2
    ok, msg = U.start_invent(c, t1["uid"], NOW, random.Random(0))
    assert ok and t1["runs"] == runs - 1 and c.cargo["data_cores"] == 20 - cores
    assert not U.start_invent(c, t1["uid"], NOW)[0]  # one science slot
    c.jobs[-1]["ok"] = True
    done = U.collect_jobs(c, NOW + 10 ** 5)
    new = c.bps[-1]
    assert "worked" in done[0] and new["bp"] == "bp_shield_booster_t2" and new["kind"] == "bpc" and new["runs"] == 2
    U.start_invent(c, t1["uid"], NOW)
    c.jobs[-1]["ok"] = False
    assert "failed" in U.collect_jobs(c, NOW + 10 ** 5)[0]
    c.cargo = dict(BLUEPRINTS["bp_shield_booster_t2"]["mats"])
    assert "license" in U.start_job(c, new["uid"], NOW)[1]  # building Tech II needs Advanced Industry
    own_node(c, "industry", "bp_tier2")
    assert U.start_job(c, new["uid"], NOW)[0]
    U.collect_jobs(c, NOW + 10 ** 5)
    assert U.stored(c, "aurel_exchange", "shield_booster_t2") == 1


def test_tech2_is_craft_only_and_drops_only_as_copies():
    for k, p in PARTS.items():
        if k.endswith("_t2"):
            t2 = f"bp_{k}"
            assert p.get("crafted") and BLUEPRINTS[t2]["invented_from"] and U.t2_of(BLUEPRINTS[t2]["invented_from"]) == t2
    c = pilot(12, ship=True, gold=10 ** 6)
    dock_at(c, "aurel_exchange")
    assert not U.buy_part(c, "shield_booster_t2")[0]
    rng = random.Random(5)
    drops = [U.roll_blueprint(26, rng, 1.0) for _ in range(3000)]
    assert not any(d[1] == "bpo" and BLUEPRINTS[d[0]].get("invented_from") for d in drops)
    assert any(BLUEPRINTS[d[0]].get("invented_from") for d in drops)


def test_industry_menus_fit_discord():
    from cogs import station as S
    c = pilot(12, ship=True, gold=10 ** 7)
    dock_at(c, "aurel_exchange")
    for f in ("concord", "compact", "covenant"):
        c.standing[f] = 10.0
    for b in ("bp_med_gel", "bp_shield_booster", "bp_mule"):
        _copy(c, b)
    screen = S.industry_screen(c)
    for i in screen["view"].children:
        if hasattr(i.item, "options"):
            vals = [o.value for o in i.item.options]
            assert len(vals) == len(set(vals)) <= 25, i.item.placeholder
    every = {o.value for i in screen["view"].children if hasattr(i.item, "options") for o in i.item.options}
    plans = S.structure_plans_screen(c)
    every |= {o.value for i in plans["view"].children if hasattr(i.item, "options") for o in i.item.options}
    assert all(len(i.item.options) <= 25 for i in plans["view"].children if hasattr(i.item, "options"))
    assert {b for b in BLUEPRINTS if not BLUEPRINTS[b].get("invented_from")
            and not BLUEPRINTS[b].get("drop_only")} <= every  # every plan is on sale (not Tech II or III)
    assert any(v.startswith("iv.") for v in every)


# ---------------------------------------------------------------- 🤝 direct trades at one station
def _two_docked(tmp_path):
    from game.db import Database as DB
    db = DB(str(tmp_path / "trade.db"))
    a, b = pilot(12, ship=True, gold=5000), pilot(12, ship=True, gold=5000)
    a.user_id, a.name, b.user_id, b.name = 21, "Ana", 22, "Bo"
    dock_at(a, "aurel_exchange")
    dock_at(b, "aurel_exchange")
    db.save(a)
    db.save(b)
    return db, a, b


def test_trade_needs_both_pilots_at_the_station_and_holds_the_goods(tmp_path):
    from game import trading as TD
    db, a, b = _two_docked(tmp_path)
    assert [p.name for p in TD.pilots_here(db, a)] == ["Bo"]
    U.store_add(a, "aurel_exchange", "shield_booster", 3)
    ok, msg = TD.make_offer(db, a, "s-shield_booster", b.user_id, 2, 900, NOW)
    assert ok and U.stored(a, "aurel_exchange", "shield_booster") == 1  # two held for the offer
    db.save(a)
    t = db.trades_of(b.user_id)[0]
    dock_at(b, "kessra_complex")
    assert "Dock at" in TD.accept(db, b, t["id"], NOW)[1]
    dock_at(b, "aurel_exchange")
    a2 = db.get(a.user_id)
    dock_at(a2, "kessra_complex")
    db.save(a2)
    assert "docked here too" in TD.accept(db, b, t["id"], NOW)[1]  # the seller left
    dock_at(a2, "aurel_exchange")
    db.save(a2)
    ok, msg = TD.accept(db, b, t["id"], NOW)
    assert ok and b.gold == 5000 - 900 and U.stored(b, "aurel_exchange", "shield_booster") == 2
    seller = db.get(a.user_id)
    assert seller.gold == 5000 + 900 and "accepted" in seller.flags["notice"] and not db.trades_of(a.user_id)


def test_trade_declines_cancels_lapses_and_gifts(tmp_path):
    from game import trading as TD
    db, a, b = _two_docked(tmp_path)
    U.store_add(a, "aurel_exchange", "med_gel", 4)
    TD.make_offer(db, a, "s-med_gel", b.user_id, 4, 0, NOW)
    db.save(a)
    t = db.trades_of(b.user_id)[0]
    assert TD.decline(db, b, t["id"])[0]
    assert U.stored(db.get(a.user_id), "aurel_exchange", "med_gel") == 4  # back with the offering pilot
    a = db.get(a.user_id)
    TD.make_offer(db, a, "s-med_gel", b.user_id, 1, 0, NOW)
    assert TD.decline(db, a, db.trades_of(a.user_id)[0]["id"])[0] and U.stored(a, "aurel_exchange", "med_gel") == 4
    TD.make_offer(db, a, "s-med_gel", b.user_id, 4, 50, NOW)
    notes = TD.expire(db, a, NOW + TD.TRADE_HOURS * 3600 + 1)
    assert "lapsed" in notes[0] and U.stored(a, "aurel_exchange", "med_gel") == 4
    assert not TD.make_offer(db, a, "cr", b.user_id, 10 ** 6, 0, NOW)[0]  # not that rich
    ok, _ = TD.make_offer(db, a, "cr", b.user_id, 1000, 0, NOW)
    assert ok and a.gold == 4000
    db.save(a)
    assert TD.accept(db, b, db.trades_of(b.user_id)[0]["id"], NOW)[0] and b.gold == 6000


def test_trade_screens_draw(tmp_path):
    from game import trading as TD
    import cogs.trade as TR
    db, a, b = _two_docked(tmp_path)

    class Bot:
        pass
    bot = Bot()
    bot.db = db
    U.store_add(a, "aurel_exchange", "med_gel", 4)
    TD.make_offer(db, a, "s-med_gel", b.user_id, 2, 40, NOW + 10 ** 7)
    db.save(a)
    for screen in (TR.ptrade_screen(bot, a), TR.ptrade_screen(bot, b), TR.ptrade_to_screen(bot, a, "s-med_gel"),
                   TR.ptrade_to_screen(bot, a, "cr")):
        assert len(screen["embed"].description) <= 4096
        ids = [i.item.custom_id for i in screen["view"].children]
        assert len(ids) == len(set(ids))
        rows = {}
        for i in screen["view"].children:
            rows[i.item.row] = rows.get(i.item.row, 0) + 1
        assert all(n <= 5 for n in rows.values())
    assert "Accept" in str([o.label for i in TR.ptrade_screen(bot, b)["view"].children for o in getattr(i.item, "options", [])])


# ---------------------------------------------------------------- player structures: Outposts, Citadels, Fortresses
def _citadel(tmp_path, public=False):
    from game import jspace as J, pos as P
    db = Database(str(tmp_path / "s.db"))
    c = pilot(16, ship=True, gold=10 ** 7)
    c.user_id = 31
    j = next(iter(J.JSYS))
    in_space(c, j, "moon:0")
    c.cargo.update(citadel_kit=1, fuel_blocks=500, addon_refinery=1, addon_factory=1, addon_lab=1, addon_moon_drill=1)
    ok, msg, t = P.anchor(c, 0, NOW, False, "citadel")
    t = db.add_tower(t)
    for a in ("refinery", "factory", "lab"):
        assert P.fit_addon(c, t, a)[0]
    assert not P.fit_addon(c, t, "moon_drill")[0]  # 3 slots
    P.add_fuel(c, t)
    t["updated"] = time.time()
    P.set_public(t, public)
    db.save_tower(t)
    db.save(c)
    return db, c, t, j


def test_citadels_are_stations_you_dock_at(tmp_path):
    from game import pos as P
    from game.data import STATIONS
    db, c, t, j = _citadel(tmp_path)
    sid = P.station_id(t)
    assert sid in STATIONS and STATIONS[sid]["system"] == j
    site = next(s for s in U.sites(c, time.time(), towers=db.towers(j)) if s.get("station") == sid)
    c.site = site["id"]
    other = pilot(12, ship=True)
    other.user_id = 32
    in_space(other, j, site["id"])
    assert "private" in U.dock(other)[1]
    assert U.dock(c)[0] and U.undock(c)[0]  # the owner always can
    P.set_public(t, True)
    db.save_tower(t)
    assert U.dock(other)[0] and other.docked == sid
    assert U.dock(c)[0] and U.has_service(c, "refinery") and U.has_service(c, "industry")
    c.cargo["veldite"] = 100
    ok, msg = U.refine(c, "veldite")
    assert ok and "115%" in msg  # beats NPC refineries
    U.store_add(c, sid, "shield_booster")
    assert U.stored(c, sid, "shield_booster") == 1  # station storage works here
    assert U.job_minutes(c, "bp_mule") < BLUEPRINTS["bp_mule"]["minutes"]  # Manufacturing Array
    t["fuel"] = 0
    t["updated"] = time.time()
    db.save_tower(t)
    assert not U.has_service(c, "refinery")  # offline: no services
    db.delete_tower(t["id"])
    assert sid not in STATIONS


def test_titans_need_a_citadel_or_fortress(tmp_path):
    db, c, t, j = _citadel(tmp_path)
    own_node(c, "industry", "bp_ships")
    own_node(c, "industry", "bp_tier2")
    c.standing.update(concord=10.0, compact=10.0, covenant=10.0)
    dock_at(c, "aurel_exchange")
    titan = _copy(c, "bp_aegis_throne")
    c.cargo = dict(BLUEPRINTS["bp_aegis_throne"]["mats"])
    c.ships[0]["hull"] = "atlas"
    assert "Citadel or Fortress" in U.start_job(c, titan["uid"], NOW)[1]


def test_structure_screens_draw(tmp_path):
    from game import pos as P
    import cogs.wspace as W
    import cogs.menu as M
    db, c, t, j = _citadel(tmp_path, public=True)

    class Bot:
        pass
    bot = Bot()
    bot.db = db

    class User:
        id, guild = 31, None
    for docked in (False, True):
        if docked:
            c.docked, c.site = P.station_id(t), None
        db.save(c)
        for screen in (W.tower_screen(bot, c), M.hub_screen(bot, User())):
            text = (screen.get("embed").description if screen.get("embed") else screen.get("content")) or ""
            assert len(text) <= 4096
            rows = {}
            for i in screen["view"].children:
                rows[i.item.row] = rows.get(i.item.row, 0) + 1
            assert all(n <= 5 for n in rows.values()), rows
        assert "Manage structure" in str([getattr(i.item, "label", "") for i in M.hub_screen(bot, User())["view"].children]) or not docked


def test_license_board_buttons_draw(tmp_path, monkeypatch):
    """The License board once failed to draw (its handler took the wrong arguments)."""
    import asyncio
    import cogs.station as S
    from cogs.common import ACTIONS
    db = Database(str(tmp_path / "s.db"))
    c = pilot(5, ship=True)
    c.user_id = 41
    db.save(c)
    drawn = []

    async def fake_show(interaction, build, **k):
        drawn.append(build())
    monkeypatch.setattr(S, "show", fake_show)

    class IA:
        client = type("B", (), {"db": db})()
        user = type("U", (), {"id": 41, "guild": None})()
    node = next(iter(S.SHIP_TREE.nodes))
    for name, arg in (("ship_board", ""), ("ship_board", "full"), ("ship_node", node)):
        asyncio.run(ACTIONS[name](IA(), arg))
    assert len(drawn) == 3 and all(d.get("view") for d in drawn)


# ---------------------------------------------------------------- 🛡️ structure defenses and Sleeper raids
def _full_defense(t, gas=5000):
    from game import pos as P
    s = P.size(t)
    n = s["defense"]
    nb, ns = -(-n // 2), -(-n * 3 // 10)
    t["defenses"] = ["battery"] * nb + ["shield"] * ns + ["capacitor"] * (n - nb - ns)
    t["rigs"] = (["damage", "shield", "capacitor"] * 3)[:s["rigs"]]
    t["hangar"].update(ember_haze=gas, hollow_gas=gas)


def test_defenses_fit_and_rigs_burn_out(tmp_path):
    from game import raids as R, pos as P
    db, c, t, j = _citadel(tmp_path)
    rate = P.fuel_rate(t)
    c.cargo.update(def_battery=6, rig_struct_fuel=1, rig_struct_damage=2)
    for _ in range(5):
        assert R.fit(c, t, "def", "battery")[0]
    assert not R.fit(c, t, "def", "battery")[0]  # a Citadel has 5 defense slots
    assert R.fit(c, t, "rig", "fuel")[0] and P.fuel_rate(t) == rate * 0.75
    assert R.fit(c, t, "rig", "damage")[0] and not R.fit(c, t, "rig", "damage")[0]  # 2 rig slots
    assert R.full_defense(t)
    assert R.unfit(t, "def", "battery")[0] and t["hangar"]["def_battery"] == 1  # back to the hangar
    assert R.unfit(t, "rig", "damage")[0] and "rig_struct_damage" not in t["hangar"]  # rigs are destroyed
    assert not P.unanchor(c, t)[0]  # defenses have to come off first


def test_raid_clock_warns_reinforces_and_destroys(tmp_path):
    from game import raids as R, pos as P
    db, c, t, j = _citadel(tmp_path, public=True)
    sid = P.station_id(t)
    other = pilot(12, ship=True)
    other.user_id, other.clone["station"] = 33, "aurel_exchange"
    U.store_add(other, sid, "shield_booster", 2)
    db.save(other)
    t0 = time.time()
    assert R.run_clock(db, t0) == []  # the clock starts: a grace period
    t = db.tower(t["id"])
    t["fuel"] = 10 ** 5
    db.save_tower(t)
    first = t["raid"]["next"]
    assert first >= t0 + R.FIRST_RAID_DAYS * 86400 - 1
    pings = R.run_clock(db, first + 1)
    assert [o for o, _ in pings] == [c.user_id] and "raid incoming" in pings[0][1]
    t = db.tower(t["id"])
    assert R.can_start(t) and not P.unanchor(c, t)[0]
    due = t["raid"]["due"]
    pings = R.run_clock(db, due + 1)  # nobody came, and it has no defenses
    assert "reinforced" in pings[0][1]
    t = db.tower(t["id"])
    assert P.under_siege(t)
    c.docked, c.site = sid, None
    assert not U.has_service(c, "refinery")  # services are offline under siege
    pings = R.run_clock(db, t["raid"]["until"] + 1)
    assert "destroyed" in pings[0][1]
    assert db.tower(t["id"]) is None and sid not in STATIONS
    assert any(w["name"].startswith("Wreck of") for w in db.wrecks(j, time.time()))
    other = db.get(33)
    assert U.stored(other, "aurel_exchange", "shield_booster") == 2 and sid not in other.store  # moved to safety


def test_full_defense_holds_on_its_own(tmp_path):
    from game import raids as R
    db, c, t, j = _citadel(tmp_path)
    t["fuel"] = 10 ** 5
    _full_defense(t)
    db.save_tower(t)
    R.run_clock(db, time.time())
    t = db.tower(t["id"])
    first = t["raid"]["next"]
    R.run_clock(db, first + 1)
    t = db.tower(t["id"])
    pings = R.run_clock(db, t["raid"]["due"] + 1)
    assert "beat off" in pings[0][1]
    t = db.tower(t["id"])
    assert t["raid"]["state"] == "quiet" and t["raid"]["n"] == 1
    assert t["hangar"]["ember_haze"] < 5000  # it burned gas
    # half a defense never holds alone
    t["defenses"] = t["defenses"][:2]
    assert not R.auto_defend(t, R.raid_plan(t), 9)


def test_raid_minigame_fight(tmp_path):
    from game import raids as R
    db, c, t, j = _citadel(tmp_path)
    _full_defense(t)
    f = R.new_fight(t, R.raid_plan(t), "test")
    assert f["intent"] in R.INTENT_TEXT
    t["hangar"].pop("ember_haze")
    R.step(t, f, "fire")
    assert "Ember Haze" in " ".join(f["log"]) and f["enemy_hp"] == f["enemy_max"]  # no gas, no guns
    t["hangar"]["ember_haze"] = 5000
    f["enemy_hp"] = f["enemy_max"] = hp = 10 ** 4  # a tough wave, so one volley doesn't end it
    R.step(t, f, "overload")
    assert f["enemy_hp"] == hp - 2 * R.stats(t)["dmg"] and f["heat"]
    cap = f["cap"]
    R.step(t, f, "overload")  # still hot: a normal volley
    assert "overheated" in " ".join(f["log"])
    f = R.new_fight(t, R.raid_plan(t), "test2")
    while not f["over"]:
        R.step(t, f, R.autopilot(t, f))
    assert f["over"] == "won"


def test_raid_screens_draw(tmp_path):
    from game import raids as R, pos as P
    import cogs.wspace as W
    db, c, t, j = _citadel(tmp_path)
    _full_defense(t)
    c.cargo.update(def_shield=1, rig_struct_cap=1)
    t["raid"] = {"state": "warned", "due": time.time() + 3600, "plan": R.raid_plan(t), "n": 0}
    db.save_tower(t)

    class Bot:
        pass
    bot = Bot()
    bot.db = db
    screen = W.tower_screen(bot, c)
    labels = [getattr(i.item, "label", None) for i in screen["view"].children]
    assert "Defend" in labels and "raid incoming" in screen["embed"].description
    t["fight"] = R.new_fight(t, t["raid"]["plan"], "x")
    for _ in range(3):
        R.step(t, t["fight"], "fire")
        s = W.raid_screen(bot, c, t)
        assert len(s["embed"].description) <= 4096 and len(s["view"].children) <= 25


# ---------------------------------------------------------------- 🌀 the Wormhole Generator
def test_wormhole_generator(tmp_path):
    from game import pos as P, jspace as J
    db, c, t, j = _citadel(tmp_path)
    assert P.remove_addon(t, "lab")[0]
    t["hangar"].pop("addon_lab")
    c.cargo["addon_wh_generator"] = 1
    assert P.fit_addon(c, t, "generator")[0]
    now = time.time()
    assert not P.generate(t, "hi", now)[0]  # no picking a security level
    assert "Veil Mist" in P.generate(t, "k", now)[1]  # needs gas in the hangar
    t["hangar"]["veil_mist"] = 100
    t["fuel"] = 500
    ok, msg = P.generate(t, "k", now)
    assert ok and t["hangar"]["veil_mist"] == 20 and t["fuel"] == 440
    assert not P.generate(t, "j", now)[0]  # one at a time
    db.save_tower(t)
    g = t["gen"]
    assert not J.is_j(g["b"])
    kinds = set()
    for n in range(40):  # known space at every security level, chosen at random
        x = dict(t, id=900 + n, gen=None, fuel=500, hangar={"veil_mist": 100})
        P.generate(x, "k", now)
        kinds.add(J.kind_of(x["gen"]["b"]))
    assert len(kinds) >= 2
    in_space(c, j, None)
    assert not any(w.get("generated") for w in J.known(c, now))  # still spinning up
    later = g["start"] + 60
    assert any(w["id"] == g["id"] for w in J.known(c, later))  # a beacon: no scanning needed
    site = next(s for s in U.sites(c, later) if s.get("sig", {}).get("id") == g["id"])
    assert "generated" in site["name"]
    c.site = site["id"]
    c.ships[0]["hull"] = next(h for h, v in HULLS.items() if v.get("size") == 4)  # too big for a Class 1 hole
    ok, msg = U.enter_wormhole(c, g["id"], later)
    assert ok and c.location == g["b"], msg
    db2 = Database(str(tmp_path / "s.db"))  # a restart: the wormhole is still open
    J.GENERATED.clear()
    db2.register_towers()
    assert J.find(g["id"], later)
    assert J.find(g["id"], g["end"] + 1) is None  # closes on time
    t = db2.tower(t["id"])
    assert P.remove_addon(t, "generator")[0]
    db2.save_tower(t)
    assert J.find(g["id"], later) is None  # removing the generator collapses it


def test_mission_log(tmp_path):
    import cogs.menu as M
    from game import security as SEC, missions as MS, raids as R
    db, c, t, j = _citadel(tmp_path)
    t["raid"] = {"state": "warned", "due": time.time() + 3600, "plan": R.raid_plan(t), "n": 0}
    db.save_tower(t)
    dock_at(c, "aurel_exchange")
    now = time.time()
    board = SEC.offers("aurel_exchange", now) or next(SEC.offers(s, now) for s in STATIONS if SEC.offers(s, now))
    assert SEC.accept(c, board[0]["id"], now)[0]
    station = next(s for s in STATIONS if MS.offers(s, now))
    dock_at(c, station)
    ok, msg = MS.accept(c, MS.offers(station, now)[0]["id"], now)
    assert ok, msg
    dock_at(c, "aurel_exchange")
    db.save(c)

    class Bot:
        pass
    bot = Bot()
    bot.db = db
    text = M.mission_log_screen(bot, c)["embed"].description
    assert board[0]["name"] in text and c.missions[0]["title"] in text and "raid hits" in text
    assert "Juno" not in text or not c.flags.get("rustwing")

    class User:
        id, guild = c.user_id, None
    for where in ("aurel_exchange", None):
        if not where:
            U.undock(c)
            db.save(c)
        screen = M.hub_screen(bot, User())
        labels = [getattr(i.item, "label", None) for i in screen["view"].children]
        assert ("Mission log" in labels) if not where else ("Missions" in labels)  # docked: inside ⚔️ Missions
        rows = {}
        for i in screen["view"].children:
            rows[i.item.row] = rows.get(i.item.row, 0) + 1
        assert max(rows.values()) <= 5


# ---------------------------------------------------------------- 🌌 deep wormhole space: Classes 4-6
def test_deep_wormholes_never_touch_known_space():
    from game import jspace as J
    deep = {j for j, s in J.JSYS.items() if int(s["cls"]) >= 4}
    assert len(deep) == 15
    for t in (NOW, NOW + 7 * 3600, NOW + 50 * 3600):
        for w in J.connections(t):
            ends = {w["a"], w["b"]}
            if ends & deep and not w.get("generated"):
                assert all(J.is_j(x) for x in ends), w  # no natural wormhole from known space into deep space
                assert all(int(J.JSYS[x]["cls"]) >= 3 for x in ends), w  # only from Class 3 and deeper
    reach = {w["a"] if w["b"] in deep else w["b"] for t in range(int(NOW), int(NOW) + 3 * 86400, 4 * 3600)
             for w in J.connections(t) if (w["a"] in deep) != (w["b"] in deep)}
    assert reach and all(J.JSYS[x]["cls"] == "3" for x in reach)  # Class 3 is the way in


def test_deep_sites_materials_and_boss():
    from game import jspace as J
    c5 = next(s for s in J.JSYS.values() if s["cls"] == "5")
    names = {s["name"] for s in c5["sites"]}
    assert {"Sleeper Stronghold", "Sleeper Citadel Core"} <= names
    assert "dusk_plasma" in c5["gases"] and set(c5["moons"]) <= {"voidglass", "neutronium"}
    shallow = {m for s in J.JSYS.values() if int(s["cls"]) <= 3 for m in s["moons"] + s["gases"]}
    assert not shallow & {"voidglass", "neutronium", "dusk_plasma", "aether_vapor"}  # deep space only
    c = pilot(30, ship=True)
    in_space(c, c5["id"], None)
    core = next(s for s in U.sites(c, NOW) if s.get("boss"))
    assert core["anomaly"] and core["level"] == c5["level"] + 6  # once a day, and hard
    assert U.ship_enemy_pool(U.system(c), core) == J.BOSS_POOL
    rng = random.Random(1)
    loot = U.site_loot(core, rng)
    assert loot["sleeper_core"] >= 1
    plans = [U.roll_structure_plan(core, random.Random(n)) for n in range(200)]
    got = [p for p in plans if p]
    assert 40 < len(got) < 100 and all(BLUEPRINTS[p[0]]["makes"][0] == "goods" for p in got)
    assert U.roll_structure_plan(next(s for s in c5["sites"] if s["id"] == "enclave"), rng) is None
    # what the deep materials are for
    assert "neutronium" in BLUEPRINTS["bp_fortress_kit"]["mats"] and "aether_vapor" in BLUEPRINTS["bp_open_sky"]["mats"]


# ---------------------------------------------------------------- derelicts, distress calls, relic hunts
def test_derelicts_two_of_each_size_per_band_and_a_station_in_every_wormhole():
    from collections import Counter
    from game import expeditions as X
    from game import jspace as J
    ds = X.derelicts(NOW)
    for b in ("high", "low", "null"):
        mine = [d for d in ds if d["band"] == b]
        assert Counter(d["size"] for d in mine) == {"small": 2, "medium": 2, "large": 2}
        assert all(X.band(d["system"]) == b for d in mine)
    stations = [d for d in ds if d["station"]]
    assert sorted(d["system"] for d in stations) == sorted(J.JSYS)
    # bigger stations are likelier deeper in: over many rotations, class 6 has more large ones than class 1
    big = Counter()
    for k in range(200):
        for d in X.derelicts(NOW + k * X.STATION_HOURS * 3600):
            if d["station"] and d["size"] == "large":
                big[d["cls"]] += 1
    assert big["6"] / 5 > big["1"] / 10 * 3  # 5 class-6 systems vs 10 class-1 ones


def _go_aboard(c, d):
    from game import expeditions as X
    in_space(c, d["system"], f"der:{d['id']}")
    site = next(s for s in U.sites(c, NOW) if s["id"] == f"der:{d['id']}")
    ok, msg = X.start(c, site, NOW)
    assert ok, msg
    return site


def test_derelict_run_keeps_hp_between_rooms_and_pays_out_on_leaving(monkeypatch):
    import random as R
    from game import expeditions as X
    c = pilot(10, ship=True)
    d = next(x for x in X.derelicts(NOW) if x["band"] == "low" and x["size"] == "medium")
    site = _go_aboard(c, d)
    e = X.run(c)
    assert e["rooms"] == 6 and e["hp"] == e["max"]
    # you can't warp off while you're inside, and you can't go back into the same wreck
    ok, msg = U.warp(c, "station:" + next(iter(SYSTEMS[d["system"]]["stations"]))["id"], NOW)
    assert not ok and "on foot" in msg
    # a hazard hurts and the hurt carries over
    e["doors"] = [{"event": "hazard", "label": "Door 1", "hint": "x"}]
    X.choose(c, 0, R.Random(1))
    hurt = X.run(c)["hp"]
    assert 0 < hurt < e["max"]
    e["doors"] = [{"event": "loot", "label": "Door 1", "hint": "x"}]
    X.choose(c, 0, R.Random(2))
    assert X.run(c)["hp"] == hurt and X.run(c)["cr"] > 0
    carried = X.run(c)["cr"]
    gold = c.gold
    ok, msg = X.leave(c, R.Random(3))
    assert ok and c.gold == gold + carried and not X.run(c)
    ok, msg = X.start(c, site, NOW)
    assert not ok and "already" in msg


def test_survivors_can_be_helped_or_robbed(monkeypatch):
    import random as R
    from game import expeditions as X
    c = pilot(10, ship=True)
    d = next(x for x in X.derelicts(NOW) if x["band"] == "high" and x["size"] == "large")
    _go_aboard(c, d)
    e = X.run(c)
    e["doors"] = [{"event": "survivor", "label": "Door 1", "hint": "x"}]
    X.choose(c, 0, R.Random(1))
    assert X.run(c)["survivor"]
    ok, _ = X.choose(c, 0)
    assert not ok  # deal with them first
    X.survivor(c, "help", R.Random(1))
    assert len(X.run(c)["rescued"]) == 1
    e["doors"] = [{"event": "survivor", "label": "Door 1", "hint": "x"}]
    X.choose(c, 0, R.Random(5))
    monkeypatch.setattr(X, "ROB_FIGHT", 0.0)
    before = X.run(c)["cr"]
    X.survivor(c, "rob", R.Random(1))
    assert X.run(c)["cr"] > before
    # rescued survivors either pay or just thank you on the way out
    monkeypatch.setattr(X, "HELP_REWARD", 1.0)
    gold = c.gold
    ok, msg = X.leave(c, R.Random(9))
    assert c.gold > gold and ("insist on paying" in msg or "blueprint" in msg)


def test_dying_inside_loses_the_haul(monkeypatch):
    import random as R
    from game import expeditions as X
    c = pilot(1, ship=True)
    d = next(x for x in X.derelicts(NOW) if x["band"] == "null" and x["size"] == "large")
    _go_aboard(c, d)
    e = X.run(c)
    e["cr"] = 5000
    e["hp"] = 1
    e["doors"] = [{"event": "pirates", "label": "Door 1", "hint": "x"}]
    X.choose(c, 0, R.Random(1))
    assert X.run(c)["over"] == "dead"
    gold = c.gold
    U.die(c, NOW, R.Random(1))
    assert not X.run(c) and c.gold <= gold


def test_distress_call_pays_when_the_settlement_is_safe(monkeypatch):
    import random as R
    from game import expeditions as X
    calls = X.distress_calls(NOW)
    assert len(calls) == X.DISTRESS_PER_SLOT
    p = calls[0]
    c = pilot(10, ship=True)
    in_space(c, p["system"], f"pd:{p['id']}")
    site = next(s for s in U.sites(c, NOW) if s["id"] == f"pd:{p['id']}")

    def win(c, e, rng, scale, what):
        e["fights"] += 1
        return True, [f"⚔️ {what}: won."]
    monkeypatch.setattr(X, "_fight", win)
    assert X.start(c, site, NOW)[0]
    while not X.run(c).get("over"):
        doors = X.run(c)["doors"]
        pick = next((i for i, x in enumerate(doors) if x["event"] == "evac"), 0)
        X.choose(c, pick, R.Random(1))
    e = X.run(c)
    assert e["over"] == "cleared" and e["rooms"] == p["stages"]
    gold = c.gold
    ok, msg = X.leave(c, R.Random(1))
    assert ok and "is safe" in msg and c.gold > gold + 1000


def test_relic_hunt_signal_only_the_holder_sees_dig_and_deliver():
    import random as R
    from game import jspace as J
    from game import relichunt as RH
    c = pilot(10, ship=True)
    dock_at(c, "port_calder")
    board = RH.offers("port_calder", NOW)
    h = next(x for x in board if x["tier"] == 1)
    ok, msg = RH.accept(c, h["id"], NOW)
    assert ok, msg
    U.add_cargo(c, J.PROBE, 20)
    in_space(c, h["system"])
    other = pilot(10, ship=True)
    other.user_id = 2
    in_space(other, h["system"])
    scans = 0
    while RH.find(c, h["id"])["fix"] < 100:
        U.scan(c, NOW, R.Random(scans))
        scans += 1
        assert scans < 20
    assert scans >= 2  # it takes some probing
    mine = [s for s in U.sites(c, NOW) if s["kind"] == "relic_hunt"]
    assert len(mine) == 1 and not [s for s in U.sites(other, NOW) if s["kind"] == "relic_hunt"]
    ok, _ = U.warp(c, mine[0]["id"], NOW)
    U.transit_tick(c, NOW + 999)
    assert ok and c.site == mine[0]["id"]
    assert RH.start_dig(c, h["id"], R.Random(1))[0]
    while RH.find(c, h["id"]).get("dig"):
        d = RH.find(c, h["id"])["dig"]
        RH.dig(c, h["id"], "brace" if d["reading"] == "quake" or d["integrity"] < 25 else "brush", R.Random(d["progress"]))
    assert RH.find(c, h["id"])["has"]
    from game.data import STATIONS
    in_space(c, STATIONS["port_calder"]["system"], "station:port_calder")
    gold = c.gold
    ok, msg = U.dock(c)
    assert ok and c.gold == gold + h["pay"] and not RH.active(c), msg


def test_faint_relic_signals_need_scan_strength_and_die_with_your_ship():
    import random as R
    from game import jspace as J
    from game import relichunt as RH
    c = pilot(10, ship=True)
    dock_at(c, "port_calder")
    h = next(x for x in RH.offers("port_calder", NOW) if x["tier"] == 3)
    RH.accept(c, h["id"], NOW)
    U.add_cargo(c, J.PROBE, 5)
    in_space(c, h["system"])
    _, msg = U.scan(c, NOW, R.Random(1))
    assert "need scan strength" in msg and RH.find(c, h["id"])["fix"] == 0
    RH.find(c, h["id"])["has"] = True
    lost, _ = U.die(c, NOW, R.Random(1))
    assert not RH.active(c) and "went down with your ship" in U.death_note(c, lost)


def test_station_screen_draws_everywhere_when_opened_in_a_server(tmp_path):
    """Every station screen has a Party button; with an Outfitter and a Security office the bottom row overflowed."""
    import cogs.menu as M
    from game.data import STATIONS
    from game.db import Database

    class Bot:
        db = Database(str(tmp_path / "t.db"))
    guild = type("G", (), {"id": 5})()
    user = type("U", (), {"id": 1, "guild": guild, "name": "T", "display_name": "T", "mention": "@T"})()
    for sid, st in STATIONS.items():
        if st.get("pos_id"):
            continue
        c = pilot(20, ship=True)
        c.flags["rustwing"] = True
        dock_at(c, sid)
        Bot.db.save(c)
        screen = M.hub_screen(Bot(), user)
        rows = {}
        for i in screen["view"].children:
            rows[i.item.row] = rows.get(i.item.row, 0) + 1
        assert all(n <= 5 for n in rows.values()), (sid, rows)
        labels = [getattr(i.item, "label", "") for i in screen["view"].children]
        assert any(x.startswith("Party") for x in labels), sid
        for key in M._station_groups(c, st, set(st["services"]), True):
            g = M.group_screen(Bot(), user, c, key)
            assert len(g["view"].children) <= 25, (sid, key)


def test_a_full_row_moves_a_button_instead_of_breaking_the_screen():
    from cogs.common import NavButton, nav_view
    view = nav_view(*[NavButton("hub", str(k), label=f"B{k}", row=4) for k in range(7)])
    assert len(view.children) == 7


def test_what_can_i_do_fits_one_screen():
    import cogs.menu as M
    s = M.guide_screen()
    assert len(s["embed"].description) <= 4096 and "Relic hunts" in s["embed"].description


def test_ship_catalog_lists_every_hull_and_draws():
    import cogs.shipcatalog as S
    c = pilot(10, ship=True)
    assert sorted(x for v in S.LINES.values() for x in v[3]) == sorted(HULLS)
    assert len(S.catalog_screen(c)["embed"].description) <= 4096
    for key in S.LINES:
        assert len(S.line_screen(c, key)["embed"].description) <= 4096
    for hull in HULLS:
        assert "How to get one" in S.ship_screen(c, hull)["embed"].description


def test_station_mission_log_lives_in_the_missions_group(tmp_path):
    import cogs.menu as M
    from game.data import STATIONS
    c = pilot(10, ship=True)
    dock_at(c, "port_calder")
    st = STATIONS["port_calder"]
    groups = M._station_groups(c, st, set(st["services"]), True)
    labels = {k: [b.item.label for b in v] for k, v in groups.items()}
    assert "Mission log" in labels["missions"] and "Ship catalog" in labels["ships"] and any(l.startswith("Market") for l in labels["trade"])


def test_ship_catalog_web_api(tmp_path):
    import asyncio
    from aiohttp.test_utils import TestClient, TestServer
    from game.db import Database
    from web.server import WebServer
    db = Database(str(tmp_path / "w.db"))
    c = pilot(5, ship=True)
    db.save(c)
    srv = WebServer(db, public_url="http://test")

    async def go():
        client = TestClient(TestServer(srv.app()))
        await client.start_server()
        try:
            assert (await client.get("/api/ships")).status == 401
            link = srv.login_link(c.user_id, "ships")
            r = await client.get(link.replace("http://test", ""), allow_redirects=False)
            assert r.headers["Location"] == "/ships"
            client.session.cookie_jar.update_cookies(r.cookies)
            data = await (await client.get("/api/ships")).json()
            assert set(data["ships"]) == set(HULLS) and data["ships"]["rustwing"]["owned"] == 1
            assert (await client.get("/ships")).status == 200
        finally:
            await client.close()
    asyncio.run(go())


def test_every_web_page_and_api_answers(tmp_path):
    import asyncio
    from aiohttp.test_utils import TestClient, TestServer
    from web.server import WebServer
    db, c, t, j = _citadel(tmp_path)
    _full_defense(t)
    t["raid"] = {"state": "warned", "due": time.time() + 3600, "plan": {"waves": 3}, "next": time.time()}
    db.save_tower(t)
    srv = WebServer(db, public_url="http://test")

    async def go():
        client = TestClient(TestServer(srv.app()))
        await client.start_server()
        try:
            r = await client.get(srv.login_link(c.user_id, "trade").replace("http://test", ""), allow_redirects=False)
            assert r.headers["Location"] == "/trade"
            client.session.cookie_jar.update_cookies(r.cookies)
            for page in ("/trade", "/crafting", "/structures", "/leaders", "/ships", "/map"):
                assert (await client.get(page)).status == 200, page
            trade = await (await client.get("/api/trade")).json()
            assert trade["routes"] and trade["prices"]
            craft = await (await client.get("/api/crafting")).json()
            assert craft["blueprints"] and all(m in craft["materials"] for b in craft["blueprints"] for m in b["mats"]
                                               if m in COMMODITIES)
            mine = await (await client.get("/api/structures")).json()
            assert mine["structures"][0]["full_defense"] and mine["structures"][0]["raid"]["state"] == "warned"
            pins = await (await client.get("/api/map_pins")).json()
            assert len(pins["derelicts"]) == 18 and pins["structures"]
            leaders = await (await client.get("/api/leaders")).json()
            assert leaders["boards"]["level"]["rows"][0]["name"] == c.name
        finally:
            await client.close()
    asyncio.run(go())


def test_market_sells_from_station_storage():
    from game.market import MemoryBook
    c = pilot(5, ship=True)
    dock_at(c, "aurel_exchange")
    c.cargo.clear()
    c.stash[c.docked] = {"isogen": 30}
    c.cargo["isogen"] = 10
    gold = c.gold
    ok, msg = U.sell_goods(c, "isogen", 25, NOW, MemoryBook())
    assert ok and c.gold > gold
    assert c.stash[c.docked]["isogen"] == 5 and c.cargo.get("isogen") == 10  # storage first, hold untouched
    c.gold = 10 ** 6
    ok, msg = U.place_order(c, "sell", "isogen", 0, 15, NOW)
    assert ok
    assert U.mats_on_hand(c, "isogen") == 0


def test_ship_layers_weapons_and_charges():
    from game import combat as C
    c = licensed(pilot(20, ship=True), "pulse_laser", "autocannon", "missile_launcher", "shield_extender",
                 "armor_plates")
    s = U.active_ship(c)
    s["upgrades"] = ["pulse_laser", "pulse_laser"]
    st = U.ship_combat(c)
    assert st["hp"] == st["shield"] + st["armor"] + st["hull"] and st["cap"] > 0
    lasers = U.weapon_mix(s)
    s["upgrades"] = ["autocannon", "autocannon"]
    guns = U.weapon_mix(s)
    assert lasers[2]["s"] > lasers[2]["a"] and guns[2]["a"] > guns[2]["s"]  # rock-paper-scissors
    before = U.weapon_mix(s)[0]
    U.store_add(c, c.docked, "rounds_std")
    U.store_add(c, c.docked, "rounds_ap")
    assert U.fit_part(c, "rounds_std")[0] and U.weapon_mix(s)[0] > before  # a charge adds damage
    assert U.fit_part(c, "rounds_ap")[0] and s["charges"] == ["rounds_ap"]  # one charge per weapon kind
    assert U.stored(c, c.docked, "rounds_std") == 1
    # damage goes shield, then armor, then hull
    f = C.Fighter.from_character(c, True)
    shield = f.layers["s"]
    f.take(shield + 10, {"s": 1, "a": 1, "h": 1})
    assert f.layers["s"] == 0 and f.layers["a"] < f.layer_max["a"] and f.alive
    f.take(10 ** 7, {"s": 1, "a": 1, "h": 1})
    assert not f.alive


def test_old_fits_move_to_the_new_slots():
    c = pilot(12, ship=True)
    s = U.active_ship(c)
    s["upgrades"] = ["pulse_laser", "pulse_laser", "pulse_laser", "afterburner", "afterburner", "armor_plates"]
    c.slots_v = 0
    U.migrate_slots(c)
    sl = HULLS[s["hull"]]["slots"]
    assert sum(1 for p in s["upgrades"] if U.part_slot(p) == "high") <= sl["high"]
    assert sum(1 for p in s["upgrades"] if U.part_slot(p) == "mid") <= sl["mid"] + U.perk(c, "extra_upgrade")
    assert U.stored(c, c.docked, "pulse_laser") + U.stored(c, c.docked, "afterburner") >= 2  # nothing is lost


def test_every_button_action_is_registered_once():
    import re, pathlib
    from collections import Counter
    names = Counter()
    for f in pathlib.Path("cogs").glob("*.py"):
        names.update(re.findall(r'^@action\("([a-z_]+)"\)', f.read_text(encoding="utf-8"), re.M))
    assert [n for n, k in names.items() if k > 1] == []  # a second @action("x") silently replaces the first


def test_ship_insurance_is_paid_once_and_covers_until_destroyed():
    import random
    c = pilot(12, ship=True, gold=50_000)
    c.ships.append(U.new_ship("lancer"))
    c.active_ship = len(c.ships) - 1
    U.active_ship(c)["at"] = c.docked
    premium, payout = U.insurance(U.active_ship(c))
    assert premium and payout > premium
    gold = c.gold
    assert U.insure_ship(c, NOW)[0] and c.gold == gold - premium
    assert not U.insure_ship(c, NOW + 10 ** 8)[0]  # never expires, nothing to renew
    assert U.insured(U.active_ship(c), NOW + 10 ** 8)
    gold = c.gold
    lost, _ = U.lose_ship(c, NOW + 10 ** 8, random.Random(1))
    assert lost["insurance"] == payout and c.gold == gold + payout
    c.active_ship = 0
    assert not U.insurance(U.active_ship(c))[0] or U.active_ship(c)["hull"] != "rustwing"  # free hulls can't be insured


def test_no_screen_repeats_a_menu_id():
    import cogs.station as S
    c = pilot(30, ship=True, gold=10 ** 6)
    dock_at(c, "aurel_exchange")
    for f in ("concord", "compact", "covenant"):
        c.standing[f] = 10.0
    for screen in (S.industry_screen(c), S.structure_plans_screen(c), S.hangar_screen(c)):
        ids = [i.item.custom_id for i in screen["view"].children]
        assert len(ids) == len(set(ids))  # Discord refuses two components with the same ID


def test_module_shop_sells_every_t1_module_in_menus_that_fit():
    import cogs.station as S
    c = pilot(20, ship=True)
    dock_at(c, "aurel_exchange")
    screen = S.modshop_screen(c)
    menus = [i.item for i in screen["view"].children if hasattr(i.item, "options")]
    offered = {o.value[5:] for m in menus for o in m.options}
    assert all(len(m.options) <= 25 for m in menus)
    assert offered == {k for k, p in PARTS.items() if p.get("price") and not p.get("crafted")}


def test_phase2_ewar_capwar_logistics_and_drones():
    import random
    from game import combat as C
    mods = ("ecm_jammer", "energy_neut", "nosferatu", "remote_armor", "drone_bay", "stasis_web")
    c = licensed(pilot(20, ship=True), *mods)
    s = U.active_ship(c)
    s["hull"] = "halberd"
    s["upgrades"] = ["drone_bay", "remote_armor", "energy_neut", "ecm_jammer"]
    st, abilities, passives = U.ship_fight(c)
    assert {"sh_rr_armor", "sh_neut", "sh_ecm"} <= set(abilities) and passives["drones"] > 0
    assert passives.get("rr") == 0.25 and passives.get("laser_cap") == 0.25  # Concord hull bonuses
    me = C.Fighter.from_character(c, True)
    mate = C.Fighter.from_character(c, True)
    mate.name = "Mate"
    mate.take(mate.layer_max["s"] + mate.layer_max["a"] * 0.6, {"s": 1, "a": 1, "h": 1})
    a, t = C._choose_action(me, [me, mate], [mate], random.Random(1))
    assert a == "sh_rr_armor" and t is mate  # logistics mends the squadmate, not yourself
    log = []
    C._use(me, a, t, [me, mate], [], log, random.Random(1))
    assert mate.layers["a"] > mate.layer_max["a"] * 0.4
    foe = C.Fighter.from_character(c, True)
    foe.side = "enemies"
    foe.stats["res"] = 0
    before = foe.cap
    C._use(me, "sh_neut", foe, [me], [foe], log, random.Random(1))
    assert foe.cap == before - 40 and foe.has("jammed")
    me.cap = 10
    C._use(me, "sh_nos", foe, [me], [foe], log, random.Random(1))
    assert me.cap > 10
    for seed in range(40):  # ECM: about half the time the target loses its turn
        foe.effects = []
        C._use(me, "sh_ecm", foe, [me], [foe], log, random.Random(seed))
        if foe.has("lock_broken"):
            break
    assert foe.has("lock_broken")
    me.passives["drones"] = 0.3
    foe.stats.update(str=500, acc=500)
    C._strike(foe, me, "sh_broadside", random.Random(2), [me], area=True)
    assert me.drones_lost > 0  # area attacks shoot drones down
    s["style"] = "aggressive"
    assert C.Fighter.from_character(c, True).style == "aggressive"


def test_enemy_fits_and_site_intel():
    import random
    from game import combat as C
    from game.data import ENEMIES
    from game.professions import prof
    for e in ENEMIES:
        if e.get("ship"):
            assert e.get("layers") and e.get("weapons"), e["id"]  # every enemy ship has its own fit
            assert abs(sum(e["layers"]) - 1) < 0.02 and abs(sum(e["weapons"].values()) - 1) < 0.02, e["id"]
    c = pilot(20, ship=True)
    low = {"id": "x", "sec": 0.3}
    lines = U.site_intel(c, {"kind": "combat"}, 9, low)
    assert "Intel" in lines[0] and "shield" in lines[0] and "Exploration level" in lines[1]
    prof(c, "exploration")["level"] = 3
    assert "bring 🔆 lasers" in U.site_intel(c, {"kind": "combat"}, 9, low)[1]
    wh = U.site_intel(c, {"kind": "combat"}, 20, {"id": "wh-1", "wormhole": True})
    assert "adaptive" in wh[0] and "mix of weapon" in wh[1]
    # Sleepers harden against a single weapon type
    sleeper = C.Fighter.from_enemy(next(e for e in ENEMIES if e["id"] == "sleeper_guardian"))
    me = C.Fighter.from_character(c, True)
    me.mix = {"laser": 1.0}
    me.stats.update(acc=500, str=400, crit=0)
    mixed = C.Fighter.from_character(c, True)
    mixed.mix = {"laser": 0.5, "missile": 0.5}
    mixed.stats.update(acc=500, str=400, crit=0)
    def hit(f):
        s2 = C.Fighter.from_enemy(next(e for e in ENEMIES if e["id"] == "sleeper_guardian"))
        s2.stats["def"] = 0
        hp = s2.hp
        C._strike(f, s2, "attack", random.Random(5), [s2])
        return hp - s2.hp
    assert sleeper.passives.get("adaptive") and hit(me) < hit(mixed) * 1.05


def test_tech3_and_role_hulls():
    import random
    from game.data import BLUEPRINTS
    t3 = [b for b in BLUEPRINTS if BLUEPRINTS[b].get("drop_only") and b not in U.EXOTIC_BPS
          and not BLUEPRINTS[b].get("wardrobe")]
    assert len(t3) == 9 and all(U.bp_tier(b) == 6 for b in t3)
    c = pilot(30, ship=True, gold=10 ** 7)
    dock_at(c, "aurel_exchange")
    assert not U.buy_blueprint(c, t3[0])[0]  # never sold
    assert not PARTS["pulse_laser_t3"].get("price") or PARTS["pulse_laser_t3"].get("crafted")  # not in shops
    rng = random.Random(3)
    drops = [U.roll_blueprint(30, rng, 1.0) for _ in range(800)]
    deep = [d for d in drops if d and BLUEPRINTS[d[0]].get("drop_only")]
    assert deep and all(d[1] == "bpc" for d in deep)  # Tech III drops in the deepest fights, copies only
    shallow = [U.roll_blueprint(15, rng, 1.0) for _ in range(400)]
    assert not any(d and BLUEPRINTS[d[0]].get("drop_only") for d in shallow)
    # role hulls: their own slot layout and bonus
    assert [HULLS["whisper"]["slots"][k] for k in ("high", "mid", "low")] == [3, 5, 2]
    s = U.active_ship(c)
    s["hull"] = "mender"
    s["upgrades"] = []
    assert U.ship_fight(c)[2]["rr"] == 0.25 + 0.5  # Concord bonus + Mender role bonus
    assert not HULLS["mender"].get("shipyard") and "bp_mender" in BLUEPRINTS
    s["upgrades"], s["charges"] = ["pulse_laser"], []
    before = U.weapon_mix(s)[0]
    s["charges"] = ["crystal_sleeper"]
    assert U.weapon_mix(s)[0] > before


def test_warp_off_from_an_ambush():
    import random
    c = pilot(level=12, ship=True)
    in_space(c, "redline")
    site = U.ambush_site(c, "ambush")
    small = U.escape_chance(c, site)
    assert 0.05 <= small <= U.ESCAPE_MAX
    camp = dict(site, name="Pirate gate camp")
    assert U.escape_chance(c, camp) < small
    U.active_ship(c)["upgrades"] = list(U.active_ship(c).get("upgrades", [])) + ["afterburner"]
    assert U.escape_chance(c, site) > small
    assert U.site_scram(c, site) == 1 and U.site_scram(c, camp) == 2  # low-sec pirates bring a tackler
    assert not any(U.warp_off(c, site, random.Random(i))[0] for i in range(40))
    assert "scrambled" in U.warp_off(c, site, random.Random(0))[1]
    U.active_ship(c)["upgrades"].append("warp_stabilizer")  # cancels the point
    outcomes = {U.warp_off(c, site, random.Random(i))[0] for i in range(40)}
    assert outcomes == {True, False}
    assert not U.warp_off(c, camp, random.Random(0))[0]  # a gate camp brings two: one stabilizer isn't enough
    c.site = "x"
    ok, msg = next(r for r in (U.warp_off(c, site, random.Random(i)) for i in range(40)) if r[0])
    assert c.site is None and "warp off" in msg


def test_buying_a_ship_asks_first_and_space_shows_ship_hp():
    import cogs.menu as M
    import cogs.shipcatalog as SC
    c = pilot(level=12, ship=True, gold=100_000)
    dock_at(c, "aurel_exchange")
    s = SC.ship_screen(c, "mule", buying=True)
    buttons = [b.item for b in s["view"].children]
    assert buttons[0].custom_id == "neb:ship_buy:hull.mule" and not buttons[0].disabled
    assert len(c.ships) == 1  # nothing bought yet
    c.gold = 0
    assert [b.item for b in SC.ship_screen(c, "mule", buying=True)["view"].children][0].disabled
    spec = U.hull_specs("sovereign")
    assert spec["shield"] + spec["armor"] + spec["hull"] == spec["hp"] and spec["atk"] > 0
    U.active_ship(c)["dmg"] = 0.5
    in_space(c, "aurel")
    line = M._ship_hp_line(c)
    assert "Shields" in line and "(50%)" in line


def test_unknown_signatures_scan_down_and_play_once():
    import random as _r
    import time as _t
    from game import unknown as UK, jspace as J
    from game.data import SYSTEMS
    now = _t.time()
    found = next(((sid, s) for sid in SYSTEMS for s in UK.in_system(sid, now) if s["tier"] == 1), None)
    assert found, "some known system should hold a faint signature"
    sid, sig = found
    c = pilot(level=12, ship=True, gold=50_000)
    in_space(c, sid)
    c.cargo[J.PROBE] = 20
    assert U.hidden_sigs(c, now) >= 1
    assert not UK.sites_here(c, now)
    for i in range(20):
        U.scan(c, now, _r.Random(i))
        if UK.sites_here(c, now):
            break
    site = next(x for x in UK.sites_here(c, now) if x["unk"]["id"] == sig["id"])
    assert any(x["id"] == site["id"] for x in U.sites(c, now))
    assert not UK.play(c, sig["id"], UK.EVENTS[sig["event"]][4][0][0], now)[0]  # not there yet
    c.site = site["id"]
    choice = UK.EVENTS[sig["event"]][4][-1][0]
    ok, lines = UK.play(c, sig["id"], choice, now, _r.Random(3))
    assert ok and lines
    assert not any(x["unk"]["id"] == sig["id"] for x in UK.sites_here(c, now))  # each pilot plays it once
    assert U.active_ship(c).get("dmg", 0) < 1.0


def test_unknown_signature_hazards_never_destroy_a_ship():
    import random as _r
    from game import unknown as UK
    c = pilot(level=12, ship=True)
    in_space(c, "redline")
    U.active_ship(c)["dmg"] = 0.9
    s = {"id": "u0-x-0", "event": "gravity", "tier": 2, "system": "redline", "band": "low", "ends": 0}
    for i in range(30):
        UK.OUTCOMES["gravity"](c, s, "dive", 2000, _r.Random(i))
    assert U.active_ship(c)["dmg"] <= UK.MAX_HULL_LOSS + 1e-9


def test_unknown_signature_screens_draw(tmp_path):
    import time as _t
    import cogs.menu as M
    import cogs.unknown as CU
    from game import unknown as UK
    from game.data import SYSTEMS
    from game.db import Database

    class Bot:
        db = Database(str(tmp_path / "t.db"))

    class User:
        id, guild = 1, None

    now = _t.time()
    sid, sig = next((sid, s) for sid in list(SYSTEMS) for s in UK.in_system(sid, now))
    bot = Bot()
    c = pilot(level=12, ship=True)
    in_space(c, sid)
    UK._state(c)["fix"][sig["id"]] = 100
    c.site = f"unk:{sig['id']}"
    bot.db.save(c)
    screen = M.hub_screen(bot, User())
    assert "Unknown signatures" in screen["content"]
    assert any(getattr(i, "custom_id", "") == f"neb:unk:{sig['id']}" for i in screen["view"].children)
    ev = CU.event_screen(c, sig["id"])
    assert ev["embed"].title == UK.EVENTS[sig["event"]][0] and len(ev["view"].children) >= 2


def test_xeno_invasion_lifecycle(tmp_path, monkeypatch):
    import cogs.menu as M
    from game import incursion as INC, invasion as INV
    from game.db import Database
    monkeypatch.setattr(INC, "holding", lambda *a, **k: None)  # keep today's roaming incursion out of the way

    class Bot:
        db = Database(str(tmp_path / "t.db"))

    class User:
        id, guild = 1, None

    import time as _t
    t0 = _t.time() - INV.FIRST_DELAY_HOURS * 3600 - 60
    st = INV.state(t0)
    assert st["station"] is None  # the first one waits a little
    st = INV.state(t0 + INV.FIRST_DELAY_HOURS * 3600 + 1)
    sid = st["station"]
    assert sid and STATIONS[sid]["system"] not in INV.SAFE_SYSTEMS
    assert Bot.db.world("invasion")["station"] == sid  # shared, saved
    c = pilot(level=15, ship=True)
    dock_at(c, sid)
    assert INV.overrun(c.docked)
    assert not any(U.has_service(c, s) for s in STATIONS[sid]["services"])
    Bot.db.save(c)
    screen = M.hub_screen(Bot(), User())
    assert "OVERRUN" in screen["embed"].title
    assert any(getattr(i, "custom_id", "") == "neb:inv_fight" for i in screen["view"].children)
    now = _t.time()
    site = INV.site(INV.state(now))
    assert site["foot"] and site["invasion"] == "corridors" and site["bounty"] > 0
    news = []
    for key, _, need in INV.STAGES:
        for _ in range(need):
            news.append(INV.record_win(key, ["Ada"], now))
    assert "free" in news[-1] and not INV.overrun(sid, now)
    assert U.has_service(c, STATIONS[sid]["services"][0])
    assert any("free" in h for h in INV.headlines(now))
    later = INV.state(INV.state(now)["next"] + 1)
    assert later["station"]
    faded = INV.state(later["fade"] + 1)
    assert faded["station"] is None and "navy" in faded["news"][0]["text"]
    INV._STATE, INV.DB = None, None  # don't leave an invasion behind for other tests


def test_queen_fight_needs_a_squad():
    import random as _r
    from game import combat as C, invasion as INV
    solo = C.boss_group(INV.QUEEN, INV.POOLS["reactor"], [18], _r.Random(1), 20, INV.QUEEN_TOUGHNESS)
    trio = C.boss_group(INV.QUEEN, INV.POOLS["reactor"], [18, 18, 18], _r.Random(1), 20, INV.QUEEN_TOUGHNESS)
    assert len(solo) == 1 and len(trio) == 2 and trio[0].max_hp > solo[0].max_hp
    merc = C.pick_enemies(20, 1, _r.Random(1))
    assert not any("Xeno" in f.name and "Stalker" not in f.name for f in merc)  # Xeno only turn up in invasions


def test_news_ticker_cycles_through_alerts():
    import cogs.menu as M
    items = M.alerts(NOW)
    lines = [M.ticker_line(NOW) for _ in range(len(items) * 2)]
    if items:
        assert all(line.startswith("📰 ") for line in lines)
        assert len(set(lines)) == len(items)  # every alert comes round


def test_how_to_earn_fits_discord():
    import cogs.menu as M
    e = M.earn_screen()["embed"]
    assert len(e.fields) == 5 and all(len(v) <= 1024 and len(n) <= 256 for n, v in M.EARN)
    assert len(e) <= 6000
    assert any(getattr(i, "custom_id", "") == "neb:earn" for i in M.guide_screen()["view"].children)


def test_trade_page_lists_my_sales(tmp_path):
    import json as _json
    import time as _t
    from game import exchange as X
    from game.data import PARTS
    from game.db import Database
    from game.webdata import my_sales
    db = Database(str(tmp_path / "t.db"))
    c = pilot(level=12, ship=True, gold=100_000)
    dock_at(c, "aurel_exchange")
    part = next(iter(PARTS))
    c.store.setdefault(c.docked, {})[part] = 2
    c.cargo["scordane"] = 50
    ok, msg = X.create(db, c, f"s-{part}", 1, 999_999, _t.time())
    assert ok, msg
    ok, msg = U.place_order(c, "sell", "scordane", 3, 20, _t.time())
    assert ok, msg
    data = my_sales(db, c)
    _json.dumps(data, allow_nan=False)  # the browser can read it
    x, o = data["listings"][0], data["orders"][0]
    assert x["left"] == 1 and x["price"] == 999_999 and x["sold"] == 0
    assert o["side"] == "sell" and o["total"] == 20 and o["market"] > 0


def test_button_ids_with_dots_still_route():
    import re
    from cogs.common import NavButton
    pattern = NavButton.__discord_ui_compiled_template__
    for cid in ("neb:ship_buy:hull.lancer", "neb:unk_do:u124786-redline-0.ride", "neb:rdig_go:abc123.brush",
                "neb:hub", "neb:web:ships"):
        assert pattern.fullmatch(cid), cid


def test_market_has_module_ship_and_gear_tabs():
    import cogs.station as S
    import cogs.trade as TR
    import cogs.shop as SH
    from types import SimpleNamespace
    from game.db import Database
    import tempfile, os
    c = pilot(level=12, ship=True, gold=100_000)
    dock_at(c, "aurel_exchange")
    bot = SimpleNamespace(db=Database(os.path.join(tempfile.mkdtemp(), "t.db")))
    def ids(screen):
        return [getattr(ch, "custom_id", None) or ch.item.custom_id for ch in screen["view"].children]
    for screen in (TR.market_screen(bot, c), S.modshop_screen(c), S.shipyard_screen(c), SH.shop_screen(c)):
        got = ids(screen)
        assert any("shipyard" in i for i in got) and any("modshop" in i for i in got), got
    assert any(i.startswith("neb:sel:hull_buy") for i in ids(S.shipyard_screen(c)))
    assert len(S.shipyard_screen(c)["embed"].description) <= 4096


def test_high_sec_always_has_a_beginner_patrol():
    from game.data import SYSTEMS
    for sid, s in SYSTEMS.items():
        c = pilot(3, ship=True)
        if s.get("sec", 0) < 0.5 or not s.get("stations"):
            continue
        in_space(c, sid)
        patrol = next((x for x in U.sites(c, NOW) if x["id"] == "site:patrol"), None)
        assert patrol and 1 <= patrol["level"] <= 4 and not patrol.get("anomaly"), sid  # no daily lockout
    c = pilot(3, ship=True)
    in_space(c, "kessra")
    assert not any(x["id"] == "site:patrol" for x in U.sites(c, NOW + 1)) or SYSTEMS["kessra"]["sec"] >= 0.5


def test_every_guild_office_posts_jobs():
    from game.data import CONTRACTS, ENEMIES, STATIONS
    ids = {e["id"] for e in ENEMIES}
    for sid, st in STATIONS.items():
        if "guild" in st["services"]:
            jobs = [k for k, con in CONTRACTS.items() if con.get("station") == sid and not con.get("story")]
            assert jobs, f"{sid} has a guild office but no jobs"
    for k, con in CONTRACTS.items():
        assert set(con["enemies"]) | {con["boss"]} <= ids, k
        assert con["system"] == STATIONS[con["station"]]["system"], k


def test_module_catalog_lists_every_part_with_a_description():
    from game.shipcatalog import part_catalog
    mods = part_catalog(pilot())
    assert {m["id"] for m in mods} == set(PARTS)
    assert all(m["desc"] and m["get"] for m in mods)
    rig = next(m for m in mods if m["id"] == "shield_rig")
    assert rig["price"] and rig["slot"] == "rig" and not rig["licensed"]


def test_cleared_sites_leave_the_list_until_they_respawn():
    c = pilot(level=12, ship=True)
    fixed = next(sid for sid, sy in SYSTEMS.items() if sy.get("sites") and sy.get("sec", 0) >= 0.5)
    in_space(c, fixed)
    site = next(x for x in U.sites(c, NOW) if x["id"].startswith("site:") and not x.get("patrol"))
    patrol = next((x for x in U.sites(c, NOW) if x.get("patrol")), None)
    assert not U.cleared(c, site, NOW)
    U.mark_cleared(c, site, NOW)
    assert U.cleared(c, site, NOW + 60)
    assert not U.cleared(c, site, NOW + U.CLEARED_HOURS * 3600 + 1)  # pirates move back in
    if patrol:  # the beginner patrol never runs out
        U.mark_cleared(c, patrol, NOW)
        assert not U.cleared(c, patrol, NOW + 60)


def test_nearest_clone_bay_and_finder_screen():
    from cogs.station import clone_finder_screen
    c = pilot(level=5, ship=True)
    dock_at(c, "port_calder")
    st, path = U.nearest_clone(c)
    assert st["id"] == "port_calder" and path == []  # it has one itself
    in_space(c, "kessra")
    st, path = U.nearest_clone(c)
    assert "clone" in st["services"]
    text = clone_finder_screen(c)["embed"].description
    assert st["name"] in text


def test_derelicts_step_apart_by_size_at_any_level():
    from game import expeditions as E
    for lvl in (1, 12, 30, 50):
        c = pilot(lvl)
        for band in ("high", "low", "null"):
            lv = [E.enemy_level(c, {"size": s, "level": E.BAND_LEVEL[band] + E.SIZE_PLUS[s]})
                  for s in ("small", "medium", "large")]
            assert lv[0] < lv[1] < lv[2] and lv[2] - lv[0] >= 6 and lv[0] >= E.BAND_LEVEL[band]
    assert E.SIZE_FIGHT["small"] < E.SIZE_FIGHT["medium"] < E.SIZE_FIGHT["large"]


def test_guild_jobs_pay_credits_and_respect_the_band_floors():
    import cogs.contracts as K
    from game.data import CONTRACTS, STATIONS
    jobs = {k: j for k, j in CONTRACTS.items() if isinstance(j, dict) and not j.get("story")}
    assert len(jobs) >= 45
    for cid, j in jobs.items():
        floor = U.danger_floor(SYSTEMS[STATIONS[j["station"]]["system"]])
        assert j["min_level"] >= floor, cid  # a level 13 pilot isn't sent into a level 20 fight
    low, high = pilot(22), pilot(22)
    assert K.job_cr(high, "bastion_mutiny", 1) > 0 and K.job_cr(high, "juno_1", 1) == 0
    assert K.job_level(low, "brightwater_salvage") >= 22 and K.job_band("brightwater_salvage") == 2.0
    assert K.job_band("obsidian_cartel") == 3.0
    assert K.job_cr(low, "brightwater_salvage", 1) > 2 * K.job_cr(high, "bastion_mutiny", 1) * 0.9


def test_party_invites_limits_leaving_kicking_and_idle_breakup():
    from game import party as P
    now = NOW
    assert P.invite(1, 1, now)[0] is False
    assert P.invite(1, 2, now)[0] and P.invites_for(2, now) == [1]
    assert P.accept(3, 1, now)[0] is False  # not invited
    assert P.accept(2, 1, now)[0] and P.followers(1, now) == [2] and P.is_leader(1, now)
    assert P.invite(2, 9, now)[0] is False  # only the leader invites
    assert P.invite(1, 3, now)[0] and P.invite(1, 4, now)[0]
    assert not P.invite(1, 5, now)[0]  # 4 players, invites included
    P.accept(3, 1, now), P.accept(4, 1, now)
    assert len(P.party_of(1, now)["members"]) == 4
    assert P.kick(1, 3, now)[0] and 3 not in P.party_of(1, now)["members"] and "removed" in P.news(3)
    assert P.leave(4, now)[0] and P.party_of(4, now) is None
    assert P.invite(1, 5, now)[0] and P.decline(5, 1)[0] and not P.invites_for(5, now)
    P.touch(1, now + 600)
    assert P.party_of(2, now + 600 + 19 * 60)  # 19 idle minutes: still together
    assert P.party_of(2, now + 600 + 21 * 60) is None and "idle" in P.news(2)
    P.invite(1, 2, now), P.accept(2, 1, now)
    assert P.disband(1)[0] and P.party_of(2, now) is None and "disbanded" in P.news(2)


def test_party_members_fly_to_the_leader_and_are_warned_about_low_sec():
    from game import party as P
    leader, mate = pilot(25, ship=True), pilot(25, ship=True)
    leader.user_id, mate.user_id = 1, 2
    dock_at(leader, "vashti_port")  # low-sec
    dock_at(mate, "teshra_customs")
    assert P.risky_systems(mate, leader.location)  # the route crosses low-sec
    ok, msg = P.fly_to(mate, leader, NOW)
    assert ok and mate.transit and mate.transit["path"][-1] == leader.location
    assert P.catch_up(mate, leader, foot=True) == "still on the way"
    near = pilot(25, ship=True)
    dock_at(near, "teshra_customs")
    assert P.risky_systems(near, "teshra") == []


def test_a_leaders_fight_pulls_in_party_members_who_have_caught_up(tmp_path):
    import asyncio
    from cogs.battle import BattleCog, LobbyView
    from game import party as P
    from game.db import Database

    class Bot:
        db = Database(str(tmp_path / "p.db"))

        def get_cog(self, name):
            return None
    bot = Bot()
    cog = BattleCog.__new__(BattleCog)
    cog.bot, cog.busy, cog.logs = bot, set(), {}
    leader, near, far = (pilot(12, ship=True) for _ in range(3))
    for uid, c in ((1, leader), (2, near), (3, far)):
        c.user_id = uid
    dock_at(leader, "teshra_customs")
    dock_at(near, "port_calder")  # same system, another station
    dock_at(far, "vashti_port")
    for c in (leader, near, far):
        bot.db.save(c)
    for uid in (2, 3):
        P.invite(1, uid, NOW)
        P.accept(uid, 1, NOW)
    user = type("U", (), {"id": 1, "display_name": "Lead", "name": "Lead"})()

    async def run():
        view = LobbyView(cog, user)
        note = cog.pull_party(view, bot.db.get(1))
        return view, note
    view, note = asyncio.run(run())
    assert view.members == [1, 2] and 2 in cog.busy and 3 not in cog.busy
    assert bot.db.get(2).docked == "teshra_customs"  # came over to the leader's station
    assert "on the way" in note and near.name in note
    assert view.not_here(bot.db.get(2)) is None


def test_pilots_overheat_and_warp_out_mid_fight():
    import random
    from cogs.battle import BattleCog
    from game.combat import Fighter, pick_enemies, run_battle
    cog = BattleCog.__new__(BattleCog)
    cog.orders, cog.busy = {}, set()

    def fight(c, pool, orders, seed=1):
        hook, used = cog.pilot_orders(99, [c], {"id": "x"})
        me = Fighter.from_ship(c)
        enemies = pick_enemies(5, 1, random.Random(seed), [5], pool_ids=pool, squad_bonus=0)

        def wrapped(rnd, everyone, log, rng):
            if rnd == 2:
                cog.orders[99][c.user_id] = set(orders)
            hook(rnd, everyone, log, rng)
        return run_battle([me], enemies, seed=seed, before_round=wrapped), used, me

    c = pilot(20, ship=True)
    c.user_id = 7
    res, used, me = fight(c, ["rogue_drone"], {"heat"})
    assert used == {7: 1} and any("overheats" in ln for ln in res.log)
    U.active_ship(c)["heat"] = U.MAX_HEAT
    res, used, _ = fight(c, ["rogue_drone"], {"heat"})
    assert not used and any("burnt out" in ln for ln in res.log)
    # a tackler pins you down until you fit a stabilizer
    res, _, me = fight(c, ["reaver_scout"], {"warp"})
    assert any("scrambled" in ln for ln in res.log) and not me.fled
    U.active_ship(c)["upgrades"] += ["warp_stabilizer_t2", "warp_stabilizer_t2"]  # beats a pack of tacklers
    escaped = 0
    for seed in range(12):
        res, _, me = fight(c, ["reaver_scout"], {"warp"}, seed)
        escaped += me.fled
        assert res.winner != "fled" or me.fled
    assert escaped
    assert any(fight(c, ["reaver_scout"], {"warp"}, seed)[0].winner == "fled" for seed in range(12))
    # wear is repaired with the hull
    dock_at(c, "teshra_customs")
    c.gold = 10 ** 6
    assert U.needs_repair(U.active_ship(c)) and U.repair_ships(c)[0] and not U.heat(U.active_ship(c))


def test_blockade_runners_slip_gate_camps_and_scramblers():
    import random

    def camps(hull):
        hits = 0
        for i in range(300):
            c = pilot(30, ship=True, gold=10 ** 6)
            ship = U.new_ship(hull)
            c.ships, c.active_ship = [ship], 0
            in_space(c, "teshra")
            U.travel(c, "obsidian_gulf", NOW, random.Random(i))
            hits += bool(c.transit and c.transit.get("camp"))
        return hits
    assert camps("ghostline") < camps("packhorse") * 0.5
    c = pilot(30, ship=True)
    c.ships, c.active_ship = [U.new_ship("ghostline")], 0
    in_space(c, "redline")
    camp = dict(U.ambush_site(c, "camp"), name="Pirate gate camp")
    assert U.site_scram(c, camp) == 2 and U.warp_stability(U.active_ship(c)) == 2  # two points: still free
    assert U.escape_chance(c, camp) > 0.6
    assert any(U.warp_off(c, camp, random.Random(i))[0] for i in range(10))
    hp = lambda ch: sum(U.ship_fight(ch)[0].get(k, 0) for k in ("shield", "armor", "hull")) or U.ship_fight(ch)[0]["hp"]
    assert hp(c) > 1.5 * hp(pilot(30, ship=True))  # far tankier than a starter


def test_piracy_contacts_appear_and_play_once():
    import random as _r
    import time as _t
    from game import piracy as PIR
    from game.data import SYSTEMS
    now = _t.time()
    assert not any(PIR.in_system(sid, now) for sid in SYSTEMS if SYSTEMS[sid]["sec"] >= 1.0)
    sid, x = next((sid, x) for sid in SYSTEMS for x in PIR.in_system(sid, now))
    c = pilot(level=25, ship=True, gold=0)
    in_space(c, sid)
    assert any(s["id"] == f"pir:{x['id']}" for s in U.sites(c, now))
    assert not PIR.play(c, x["id"], "ignore", now)[0]  # not there yet
    c.site = f"pir:{x['id']}"
    ok, lines = PIR.play(c, x["id"], "ignore", now, _r.Random(1))
    assert ok and c.site is None
    assert not any(s["id"] == f"pir:{x['id']}" for s in U.sites(c, now)), "dealt-with contacts leave the list"
    ok, _ = PIR.play(c, x["id"], "help", now, _r.Random(1))
    assert not ok


def test_piracy_robbing_in_highsec_costs_standing_but_not_in_lowsec():
    import random as _r
    from game import piracy as PIR
    c = pilot(level=25, ship=True)
    hi = {"id": "p0-teshra-0", "kind": "hauler", "name": "Hauler", "system": "teshra", "band": "high", "tier": 1}
    holder = U.control_of("teshra")
    before = U.standing(c, holder)
    jumped = 0
    for i in range(40):
        c.ambush = None
        PIR._rob(c, hi, 2000, _r.Random(i))
        jumped += bool(c.ambush)
    assert U.standing(c, holder) < before
    assert jumped > 0, "police or the victim should fight back sometimes"
    lo = dict(hi, system="redline", band="low")
    c2 = pilot(level=25, ship=True)
    old = dict(c2.standing)
    for i in range(20):
        c2.ambush = None
        PIR._rob(c2, lo, 2000, _r.Random(i))
    assert c2.standing == old


def test_piracy_helping_pays_and_raises_standing():
    import random as _r
    from game import piracy as PIR
    c = pilot(level=25, ship=True, gold=0)
    x = {"id": "p0-redline-0", "kind": "miner", "name": "Miner", "system": "redline", "band": "low", "tier": 1}
    holder = U.control_of("redline")
    PIR._help(c, x, 2000, _r.Random(3))
    assert c.gold > 0
    if holder:
        assert U.standing(c, holder) > 0


def test_piracy_contact_screen_draws(tmp_path):
    import time as _t
    import cogs.menu as M
    import cogs.piracy as CP
    from game import piracy as PIR
    from game.data import SYSTEMS
    from game.db import Database

    class Bot:
        db = Database(str(tmp_path / "t.db"))

    class User:
        id, guild = 1, None

    now = _t.time()
    sid, x = next((sid, x) for sid in SYSTEMS for x in PIR.in_system(sid, now))
    bot = Bot()
    c = pilot(level=25, ship=True)
    in_space(c, sid)
    c.site = f"pir:{x['id']}"
    bot.db.save(c)
    screen = M.hub_screen(bot, User())
    assert "Haulers and miners" in screen["content"]
    assert any(getattr(i, "custom_id", "") == f"neb:pir:{x['id']}" for i in screen["view"].children)
    s = CP.contact_screen(c, x["id"])
    assert len(s["view"].children) == 5


@pytest.mark.incursion
def test_xeno_incursions_roam_daily_shut_ports_and_can_be_broken(tmp_path):
    from game import incursion as INC
    from game.data import STATIONS, SYSTEMS
    from game.db import Database
    import time as _t
    db = Database(str(tmp_path / "t.db"))  # noqa: F841  (attaches the incursion state)
    day = _t.time()
    st = INC.state(day)
    hi, lo = st["high"]["system"], st["low"]["system"]
    assert SYSTEMS[hi]["sec"] >= 0.5 and 0 < SYSTEMS[lo]["sec"] < 0.5 and "teshra" not in (hi, lo)
    station = next((s for s in STATIONS.values() if s["system"] == hi and s["services"]), None)
    if station:
        c = pilot(level=30, ship=True)
        dock_at(c, station["id"])
        assert not any(U.has_service(c, svc) for svc in station["services"])
    sites = INC.sites_here(hi, day)
    assert len(sites) == 1 and sites[0]["min_party"] == INC.MIN_PARTY and not sites[0].get("boss")
    for i in range(INC.WAVES):
        assert INC.record_win("high", [f"P{i}"], day) is None
    boss = INC.sites_here(hi, day)[0]
    assert boss["boss"] == INC.BOSS and boss["level"] > sites[0]["level"]
    assert "broken" in INC.record_win("high", ["Ace"], day)
    assert INC.holding(hi, day) is None and not INC.sites_here(hi, day)  # ports open again
    nxt = INC.state(day + 86400)
    assert nxt["high"]["system"] != hi and not nxt["high"]["beaten"]  # and it moves on the next day
    assert any("moved on" in n["text"] for n in nxt["news"])


def test_incursion_needs_a_party(tmp_path):
    import asyncio
    from types import SimpleNamespace
    from cogs.battle import BattleCog
    from game import incursion as INC
    from game.db import Database

    bot = SimpleNamespace(db=Database(str(tmp_path / "t.db")))
    cog = BattleCog(bot)
    c = pilot(level=30, ship=True)
    st = INC.state()
    in_space(c, st["high"]["system"])
    bot.db.save(c)
    site = INC.sites_here(c.location, __import__("time").time())[0]
    user = SimpleNamespace(id=c.user_id, mention="@p", display_name="P")
    ok, msg = asyncio.run(cog.open_lobby(SimpleNamespace(), user, site=site))
    assert not ok and "party" in msg and c.user_id not in cog.busy


def test_xeno_beacon_lights_only_in_nullsec_and_calls_a_leviathan(tmp_path):
    import time as _t
    from game import beacon as BC
    from game.data import SYSTEMS
    from game.db import Database
    db = Database(str(tmp_path / "t.db"))  # noqa: F841  (attaches the beacon state)
    now = _t.time()
    null = next(s for s in SYSTEMS if SYSTEMS[s]["sec"] <= 0)
    low = next(s for s in SYSTEMS if 0 < SYSTEMS[s]["sec"] < 0.5)
    c = pilot(level=50, ship=True)
    in_space(c, low)
    assert not BC.light(c, now)[0]  # no beacon in the hold
    c.cargo[BC.ITEM] = 1
    ok, msg = BC.light(c, now)
    assert not ok and "null-sec" in msg and c.cargo[BC.ITEM] == 1
    in_space(c, null)
    ok, msg = BC.light(c, now)
    assert ok and not c.cargo.get(BC.ITEM)
    site = next(x for x in U.sites(c, now) if x.get("beacon"))
    assert site["boss"] == BC.BOSS and site["min_party"] == BC.MIN_PARTY
    other = pilot(level=50, ship=True)
    in_space(other, null)
    assert any(x.get("beacon") for x in U.sites(other, now)), "everyone in the system sees the Leviathan"
    BC.killed(site["beacon"], now)
    assert not any(x.get("beacon") for x in U.sites(c, now))
    c.cargo[BC.ITEM] = 1
    BC.light(c, now)
    assert not BC.sites_here(null, now + BC.LIFE_HOURS * 3600 + 1), "unkilled Leviathans leave after a while"


def test_exotic_plans_only_come_from_xeno_bosses():
    import random as _r
    hits = {U.roll_blueprint(70, _r.Random(i), 1.0)[0] for i in range(400)}
    assert not hits & set(U.EXOTIC_BPS)
    bp = U.roll_exotic(_r.Random(1), 1.0)
    assert bp[0] in U.EXOTIC_BPS and bp[1] == "bpc"
    c = pilot(level=30, ship=True)
    dock_at(c, "port_calder")
    assert not U.buy_blueprint(c, "bp_xeno_carapace")[0]


def test_xeno_colony_runs_ship_fight_then_ground_assault(tmp_path):
    import time as _t
    import cogs.menu as M
    from game import colony as COL
    from game.data import SYSTEMS
    from game.db import Database

    class Bot:
        db = Database(str(tmp_path / "t.db"))

    class User:
        id, guild = 1, None

    now = _t.time()
    null = next(s for s in SYSTEMS if SYSTEMS[s]["sec"] <= 0)
    c = pilot(level=40, ship=True)
    in_space(c, "teshra")
    c.cargo[COL.ITEM] = 1
    ok, msg = COL.use(c, now)
    assert not ok and "low-sec" in msg
    in_space(c, null)
    ok, _ = COL.use(c, now)
    assert ok and not c.cargo.get(COL.ITEM)
    orbit = U.here(c, now)
    assert orbit["colony_stage"] == "orbit" and not orbit.get("foot") and orbit["ship_pool"]
    assert "orbit is clear" in COL.advance(orbit["colony"], now)
    ground = U.here(c, now)
    assert ground["colony_stage"] == "ground" and ground["foot"] and ground["landing"] and ground["boss"]
    Bot.db.save(c)
    screen = M.hub_screen(Bot(), User())
    labels = [getattr(getattr(i, "item", i), "label", "") for i in screen["view"].children]
    assert "Land and fight (on foot)" in labels
    assert "burns" in COL.advance(ground["colony"], now)
    assert U.here(c, now) is None and not COL.sites_here(null, now)


def test_landing_party_members_join_from_space_not_a_station():
    from game import party as PARTY
    lead, mate = pilot(level=40, ship=True), pilot(level=40, ship=True)
    mate.user_id = 2
    in_space(lead, "redline")
    in_space(mate, "redline")
    lead.site = "colony:x"
    assert PARTY.catch_up(mate, lead, foot=False) is None and mate.site == "colony:x" and not mate.docked


def test_codex_and_station_lore():
    import cogs.menu as M
    from game import lore as LORE
    from game.data import STATIONS
    assert all(st.get("blurb") for st in STATIONS.values() if not st.get("pos_id")), "every station has a description"
    for key in LORE.CODEX:
        s = M.codex_screen(key)
        assert len(s["embed"].description) < 4000 and len(s["view"].children) == 3
    assert M.codex_screen("nope")["embed"].title == M.codex_screen(None)["embed"].title
    assert any(a.startswith("🗨️ Rumour") for a in M.alerts(0))


def test_bot_starts_and_loads_every_extension(tmp_path, monkeypatch):
    """What the server does on startup: build the bot and load every cog (no Discord connection)."""
    import asyncio
    monkeypatch.setenv("DB_PATH", str(tmp_path / "boot.db"))
    monkeypatch.setenv("WEB_PORT", "18093")
    monkeypatch.delenv("DEV_GUILD_ID", raising=False)
    import bot as B

    async def boot():
        b = B.RPGBot()

        async def no_sync(*a, **k):
            return []
        b.tree.sync = no_sync
        try:
            await b.setup_hook()
            return set(b.extensions)
        finally:
            await b.web.stop()
    assert asyncio.run(boot()) == set(B.EXTENSIONS)


def test_gankers_tackle_afk_miners_outside_highsec(tmp_path):
    import time as _t
    from cogs.raids import gank_alerts
    from game import minigames as G
    db = Database(str(tmp_path / "gank.db"))
    now = _t.time()
    hi = pilot(30, ship=True)
    in_space(hi, "teshra", "belt:veldite")
    G.start_afk(hi, U.here(hi, now), now, random.Random(1))
    assert hi.mining["gank_at"] is None, "no gankers in high-sec"
    c = pilot(30, ship=True)
    c.user_id = 7
    belt = "scordane"  # no Mining license needed
    in_space(c, "morrows_rest", f"belt:{belt}")
    seen = [U.gank_at(c, now, random.Random(i)) for i in range(200)]
    hits = [t for t in seen if t]
    assert hits and min(hits) >= now + U.GANK_MIN_MINUTES * 60, "never in the first 20 minutes"
    ok, msg = G.start_afk(c, U.here(c, now), now, random.Random(1))
    assert ok and "Gankers" in msg
    c.mining["gank_at"] = gank = now + 1800
    assert not U.afk_ganked(c, gank - 1) and U.afk_ganked(c, gank + 1)
    assert U.afk_units(c, gank + 3600) == U.afk_units(c, gank), "the lasers stop when they tackle you"
    ok, msg = U.warp(c, f"gate:{SYSTEMS['morrows_rest']['gates'][0]}", gank + 60)
    assert not ok and "tackled" in msg and c.mining, "no warping off"
    assert not U.travel(c, "teshra", gank + 60)[0]
    db.save(c)
    alerts = gank_alerts(db, gank + 60)
    assert [uid for uid, _ in alerts] == [7] and "Fight the gankers" in alerts[0][1]
    assert not gank_alerts(db, gank + 120), "one message per rig"
    c = db.get(7)
    note = U.stop_afk(c, gank + 600, random.Random(1))  # the Fight button
    assert c.mining is None and c.cargo.get(belt, 0) > 0
    assert c.ambush and c.ambush["gank"] and c.ambush["ambush"] and "gankers" in note


def test_fights_play_out_in_a_private_thread_for_the_party_only(tmp_path):
    """A fight isn't posted to the whole channel: it gets a private thread holding only the pilots in it."""
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock
    import discord
    from cogs.battle import BattleCog, LobbyView
    from game.db import Database

    bot = SimpleNamespace(db=Database(str(tmp_path / "t.db")))
    cog = BattleCog(bot)
    c = pilot(level=5)
    bot.db.save(c)
    user = SimpleNamespace(id=c.user_id, mention="@p", display_name="P")
    view = LobbyView(cog, user)
    view.members.append(77)  # a party member who came along
    thread = MagicMock(spec=discord.Thread)
    thread.add_user, thread.edit, thread.mention = AsyncMock(), AsyncMock(), "<#9>"
    chan = MagicMock(spec=discord.TextChannel)
    chan.create_thread = AsyncMock(return_value=thread)

    chan.id = 500
    thread.id, thread.archived, thread.auto_archive_duration = 900, False, 10080
    chan.guild = MagicMock()
    chan.guild.get_thread = MagicMock(return_value=None)
    room = asyncio.run(cog.fight_room(chan, view, c))
    assert room is thread and view.thread is thread
    assert chan.create_thread.await_args.kwargs["type"] == discord.ChannelType.private_thread
    assert [a.args[0].id for a in thread.add_user.await_args_list] == [c.user_id, 77]
    assert chan.create_thread.await_args.kwargs["auto_archive_duration"] == 10080
    asyncio.run(cog.close_room(view, 0))
    thread.edit.assert_not_awaited()  # it stays open after the fight, pilots still in it

    # the next fight reuses the same thread (an old archived one is opened again), not a new one each time
    thread.archived = True
    chan.guild.get_thread = MagicMock(return_value=thread)
    chan.create_thread.reset_mock()
    view3 = LobbyView(cog, user)
    assert asyncio.run(cog.fight_room(chan, view3, bot.db.get(c.user_id))) is thread
    chan.create_thread.assert_not_awaited()
    thread.edit.assert_awaited_with(archived=False, auto_archive_duration=10080)

    chan.create_thread = AsyncMock(side_effect=discord.Forbidden(MagicMock(status=403), "no"))
    view2 = LobbyView(cog, user)
    assert asyncio.run(cog.fight_room(chan, view2, c)) is chan and view2.thread is None  # no button press to answer
    from cogs.battle import OnlyYou
    inter = SimpleNamespace(followup=SimpleNamespace(send=AsyncMock(return_value=SimpleNamespace(id=5))))
    room = asyncio.run(cog.fight_room(chan, view2, c, inter))  # no permission, from a button: only the leader sees it
    assert isinstance(room, OnlyYou) and view2.thread is None
    asyncio.run(room.send("hi", allowed_mentions=None))
    assert inter.followup.send.await_args.kwargs["ephemeral"] is True  # not the shared channel


def test_guild_jobs_warn_instead_of_locking_and_events_outpay_them():
    from cogs.contracts import blocked, contracts_screen, job_level, job_sp, under_level
    from game.combat import event_sp, guild_sp
    from game.data import CONTRACTS
    c = pilot(level=3)
    hard = next(cid for cid, con in CONTRACTS.items() if con["min_level"] >= 20 and not con.get("standing")
                and not con.get("story"))
    dock_at(c, CONTRACTS[hard]["station"])
    assert blocked(c, hard) is None  # level never locks a job...
    assert job_level(c, hard) >= CONTRACTS[hard]["min_level"] and "party" in under_level(c, hard)  # ...it's just hard
    assert contracts_screen(c, hard)["view"]
    # one-time events pay more SP per fight than the best repeatable guild job, at any level
    for lv in (1, 15, 40):
        best = max(guild_sp(cid, 1, lv) / len(con["stages"]) for cid, con in CONTRACTS.items() if not con.get("story"))
        assert event_sp(lv, 1) > best
    story = next(cid for cid, con in CONTRACTS.items() if con.get("story"))
    assert job_sp(c, story, 1, None) > max(job_sp(c, cid, 1, None) for cid, con in CONTRACTS.items()
                                           if not con.get("story") and con["min_level"] <= 3)


def test_merc_contracts_say_when_space_is_dangerous():
    from cogs.menu import _station_groups
    from game.data import STATIONS
    c = pilot(level=10)
    low = next(sid for sid, st in STATIONS.items() if "merc" in st.get("services", [])
               and 0 < SYSTEMS_SEC(st["system"]) < 0.5)
    dock_at(c, low)
    label = next(b.item.label for b in _station_groups(c, STATIONS[low], STATIONS[low]["services"], False)["missions"]
                 if getattr(b.item, "label", "").startswith("Merc"))
    assert "LV 2" in label and "×2 pay" in label


def SYSTEMS_SEC(sid):
    from game.data import SYSTEMS
    return SYSTEMS[sid].get("sec", 1.0)


def test_training_simulator_pays_slowly_up_to_a_daily_cap():
    from game import simulator as SIM
    c = pilot(level=10, ship=True)
    dock_at(c, "teshra_customs")
    day0 = 1_700_000_000 - 1_700_000_000 % 86400 + 3600  # 01:00 UTC
    sp, lp = c.sp, c.ap
    ok, _ = SIM.start(c, "sp", day0)
    assert ok and not SIM.start(c, "lp", day0)[0]  # one pod at a time
    assert not U.undock(c)[0] and U.busy_reason(c)  # strapped in: no undocking, no fights
    assert SIM.pending(c, day0 + 3600) == SIM.RATE
    ok, msg = SIM.stop(c, day0 + 2 * 3600)
    assert ok and c.sp == sp + 2 * SIM.RATE and not U.busy_reason(c)
    SIM.start(c, "lp", day0 + 2 * 3600)
    SIM.stop(c, day0 + 20 * 3600)  # left running for ages the same day: only the rest of today's cap
    assert c.ap == lp + SIM.DAILY_CAP - 2 * SIM.RATE and SIM.left_today(c, day0 + 22 * 3600) == 0
    assert not SIM.start(c, "sp", day0 + 22 * 3600)[0]  # capped until midnight UTC
    assert SIM.start(c, "sp", day0 + 24 * 3600)[0]  # a new day


def test_menu_groups_are_tidy():
    """Each group stays short, nothing is listed twice in a group, and the boards live where they belong."""
    import cogs.menu as M
    c = pilot(10, ship=True)
    dock_at(c, "port_calder")
    st = U.station(c)
    groups = M._station_groups(c, st, set(st["services"]), True)
    ids = {k: [getattr(b, "item", b).custom_id for b in v] for k, v in groups.items()}
    for k, v in ids.items():
        assert len(v) <= 12 and len(v) == len(set(v)), k
    assert "neb:crew" in ids["pilot"] and "neb:grid" in ids["pilot"] and len(ids["pilot"]) <= 6
    assert "neb:ship_board" in ids["ships"] and "neb:prof" in ids["industry"]
    assert "neb:statguide" in ids["help"] and "neb:shipguide" in ids["help"]


def test_license_dropdown_reaches_every_branch():
    """More than 25 nodes to unlock: the list still shows hulls from every branch, and a branch shows all of it."""
    from cogs.station import pick_nodes, ship_board_screen
    from game.professions import SHIP_TREE, ship_available
    c = pilot(30, ship=True)
    for n in list(SHIP_TREE.nodes):
        if SHIP_TREE.nodes[n]["region"] in ("modules", "rigs", "piloting") and len(c.ship_nodes) < 60:
            c.ship_nodes.append(n)
    c.ship_nodes.append("lic_halberd")
    avail = ship_available(c)
    assert len(avail) > 25
    shown = pick_nodes(avail, SHIP_TREE, None)
    assert len(shown) <= 25 and "lic_rampart" in shown
    assert {SHIP_TREE.nodes[n]["region"] for n in shown} == {SHIP_TREE.nodes[n]["region"] for n in avail}
    concord = pick_nodes(avail, SHIP_TREE, "concord")
    assert concord and all(SHIP_TREE.nodes[n]["region"] == "concord" for n in concord)
    screen = ship_board_screen(c, region="concord", full=True)
    assert any(getattr(i, "custom_id", "") == "neb:sel:ship_region" for i in screen["view"].children)
    assert SHIP_TREE.cost("lic_rampart") == 4000 and SHIP_TREE.cost("lic_aegis_throne") == 16000


def test_low_sec_offices_post_levels_4_to_9_and_7_plus_fly_in_null_sec():
    from game import security as SEC
    board = SEC.offers("vashti_port", NOW)
    for m in board:
        band = U.sec_band(SYSTEMS[m["system"]])
        assert band == ("null" if m["level"] >= SEC.DEEP_LEVEL else "low"), m
        assert SEC.fight_level(m) >= SEC.ENEMY_LEVEL[m["level"]]
    pay = {m["level"]: m["credits"] for m in board}
    assert pay[9] > pay[7] > pay[6] > pay[4]


def test_blueprints_have_no_location_and_fees_drop_with_standing():
    from game.data import STATIONS
    c = pilot(10, ship=True, gold=100_000)
    dock_at(c, "halcyon_bastion")
    U.grant_blueprint(c, ("bp_fuel_blocks", "bpc", 3), shout=False)
    b = c.bps[-1]
    assert b["at"] is None
    st = STATIONS["halcyon_bastion"]
    owner = st["owner"]
    base = U.job_fee(c, 1000, st)
    c.standing[owner] = 6.0
    assert U.job_fee(c, 1000, st) <= base * 0.75  # 5% off per standing point
    c.standing[owner] = 50.0
    assert U.job_fee(c, 1000, st) >= 400  # capped (50% + small extras)
    # usable at another station, and not lost with the ship
    other = next(s for s, v in STATIONS.items() if s != "halcyon_bastion" and "industry" in v.get("services", [])
                 and not v.get("player"))
    dock_at(c, other)
    assert b in U.bps_here(c)


def test_ship_crew_slots_stacking_and_lost_ships():
    from game import crew as CR
    c = pilot(10, ship=True, gold=10 ** 6)
    ship = U.active_ship(c)
    assert CR.slots(ship) == 1  # a frigate-size ship: one berth
    assert CR.recruit_crew(c, "gunner")[0]
    g = CR.ship_crew(c)[0]
    assert g["ship"] == ship["cid"] and CR.perk(c, "weapon_dmg") == CR.ROLES["gunner"][2]["weapon_dmg"]
    CR.recruit_crew(c, "gunner")
    g2 = CR.ship_crew(c)[1]
    assert g2["ship"] is None  # no free slot: ashore
    assert not CR.assign(c, g2["id"], c.active_ship)[0]
    CR.data(c)["xp"] = 10 ** 6
    for _ in range(4):
        assert CR.train(c, g["id"])[0]
    assert g["rank"] == 5 and abs(CR.perk(c, "weapon_dmg") - 0.02 * 5) < 1e-9
    titan = U.new_ship("aegis_throne")
    c.ships.append(titan)
    assert CR.slots(titan) == 10
    assert CR.assign(c, g["id"], len(c.ships) - 1)[0] and CR.assign(c, g2["id"], len(c.ships) - 1)[0]
    assert CR.perk(c, "weapon_dmg") == 0  # crew help only aboard the ship you fly
    bonus = CR.crew_bonus(c, titan)["weapon_dmg"]
    assert abs(bonus - 0.02 * (5 * CR.STACK[0] + 1 * CR.STACK[1])) < 1e-9  # the 2nd gunner stacks at 60%
    c.ships.pop()  # the titan is destroyed: its crew walk off the escape pods
    CR.tidy(c)
    assert {m["ship"] for m in CR.ship_crew(c)} == {None} and len(CR.ship_crew(c)) == 2


def test_a_survivor_in_the_last_room_can_still_be_helped():
    import cogs.expeditions as CE
    from game import expeditions as X
    now = time.time()
    site = next(d for d in X.derelicts(now) if not d.get("station"))
    c = pilot(30, ship=True)
    in_space(c, site["system"])
    sd = next(x for x in X.sites_here(c, now) if x.get("derelict", {}).get("id") == site["id"])
    c.site = sd["id"]
    assert X.start(c, sd, now)[0]
    e = X.run(c)
    e["room"] = e["rooms"] - 1
    for d in e["doors"]:
        d["event"] = "survivor"
    X.choose(c, 0, random.Random(1))
    assert e["over"] == "cleared" and e["survivor"]
    labels = [getattr(getattr(i, "item", i), "label", "") for i in CE.exp_screen(c)["view"].children]
    assert "Help them" in labels and "Get out now" in labels
    assert X.survivor(c, "help", random.Random(1))[0] and e["rescued"]
    labels = [getattr(getattr(i, "item", i), "label", "") for i in CE.exp_screen(c)["view"].children]
    assert labels == ["Head out"]
    assert X.leave(c, random.Random(1))[0] and not X.run(c) and U.busy_reason(c) is None


def test_you_cannot_jump_away_on_foot_and_a_stranded_run_ends(tmp_path):
    """Player report: stuck "on foot in Dead Battleship" after jumping systems mid-derelict; every warp refused."""
    from cogs.station import load
    from game import expeditions as X
    now = time.time()
    site = next(d for d in X.derelicts(now) if not d.get("station"))
    c = pilot(30, ship=True)
    in_space(c, site["system"])
    sd = next(x for x in X.sites_here(c, now) if x.get("derelict", {}).get("id") == site["id"])
    c.site = sd["id"]
    assert X.start(c, sd, now)[0]
    c.site = "gate:" + next(iter(U.system(c)["gates"]))
    ok, msg = U.jump_gate(c, now, random.Random(1))
    assert not ok and "on foot" in msg
    X.run(c)["cr"] = 500
    saved = dict(X.run(c))
    c.location = next(iter(U.system(c)["gates"]))  # how the old bug left them: in another system, still "inside"
    c.site = None

    class Bot:
        db = Database(str(tmp_path / "s.db"))
    Bot.db.save(c)
    gold = c.gold
    c2, note = load(Bot, c.user_id)
    assert not X.run(c2) and "over" in note and c2.gold == gold + 500
    target = next(x for x in U.sites(c2, now))
    assert U.warp(c2, target["id"], now)[0]
    # the report's second case: back in the derelict's own system, at a gate rather than at the wreck
    in_space(c2, site["system"])
    c2.flags["exp"] = dict(saved, room=0)
    c2.site = sd["id"]
    Bot.db.save(c2)
    assert X.run(load(Bot, c2.user_id)[0])  # still at the wreck: nothing ends
    c2.site = "gate:" + next(iter(U.system(c2)["gates"]))
    Bot.db.save(c2)
    c3, note = load(Bot, c2.user_id)
    assert not X.run(c3) and "over" in note


def test_space_screen_draws_while_you_are_inside_a_derelict(tmp_path):
    """Player report: stuck inside a derelict, and the main menu wouldn't open (it crashed whenever you were on
    foot at a derelict, so there was no way back in)."""
    import cogs.menu as M
    from game import expeditions as X

    class Bot:
        db = Database(str(tmp_path / "x.db"))

    class User:
        id, guild = 1, None

    import time
    now = time.time()  # the menu works out what's here from the real clock
    site = next(d for d in X.derelicts(now) if not d.get("station"))
    c = pilot(level=20, ship=True)
    in_space(c, site["system"])
    sd = next(x for x in X.sites_here(c, now) if x.get("derelict", {}).get("id") == site["id"])
    c.site = sd["id"]
    assert X.start(c, sd, now)[0]
    Bot.db.save(c)
    screen = M.hub_screen(Bot(), User())
    labels = [getattr(getattr(i, "item", i), "label", "") for i in screen["view"].children]
    assert "Back inside" in labels, labels


def test_a_fight_caught_on_the_website_waits_in_discord(tmp_path):
    """Jumped by pirates while flying from the website: Discord's menu shows the fight first, and moving is blocked."""
    import cogs.menu as M

    class Bot:
        db = Database(str(tmp_path / "a.db"))

        def get_cog(self, name):
            return None

    class User:
        id, guild = 1, None

    c = pilot(level=20, ship=True)
    in_space(c, "teshra")
    c.ambush = U.ambush_site(c, "camp")
    assert "Play" in U.hold_ambush(c) and not c.ambush
    Bot.db.save(c)
    screen = M.hub_screen(Bot(), User())
    labels = [getattr(getattr(i, "item", i), "label", "") for i in screen["view"].children]
    assert "Fight them" in labels, labels
    import time
    ok, msg = U.warp(c, f"gate:{SYSTEMS['teshra']['gates'][0]}", time.time())
    assert not ok and "tackled" in msg
    c.location = "aurel"  # moved since (cloned, towed): they've lost you
    assert U.pinned(c) is None and "ambush" not in c.flags


def test_fly_to_a_station_jumps_warps_and_docks():
    """🛰️ Pick a station as the destination: through the gates, warp to it and dock, as one trip."""
    c = pilot(level=10, ship=True)
    dock_at(c, "halcyon_bastion")
    far = next(s for s in STATIONS.values() if not s.get("pos_id") and len(U.route(c.location, s["system"]) or []) == 2)
    ok, msg = U.fly_to_station(c, far["id"], time.time())
    assert ok and far["name"] in msg
    t = c.transit
    assert t["station"] == far["id"] and len(t["legs"]) == len(t["path"]) + 1
    assert U.transit_tick(c, t["legs"][-2] + 0.1) is None and c.location == far["system"] and not c.docked
    text = U.transit_tick(c, time.time() + 9999)
    assert c.docked == far["id"] and "Docked" in text and not c.transit
    # in the same system: undock, warp and dock
    near = next(s for s in STATIONS.values() if s["system"] == c.location and s["id"] != c.docked)
    assert U.fly_to_station(c, near["id"], time.time())[0] and c.transit["dock"]
    U.transit_tick(c, time.time() + 999)
    assert c.docked == near["id"]
    assert U.fly_to_station(c, near["id"], time.time())[0] is False  # already there
    assert U.fly_to_station(c, "nowhere", time.time())[0] is False
