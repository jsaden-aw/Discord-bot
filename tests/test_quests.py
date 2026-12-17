"""📖 Story arcs: the data is sound, and an arc can be played from start to finish."""
import time

from game import quests as Q
from game import universe as U
from test_universe import dock_at, in_space, pilot


def test_quest_data_is_sound():
    assert Q.ARCS and Q.problems() == []
    assert "wren" in Q.ARCS


def test_wren_arc_plays_through():
    c = pilot(level=12, ship=True)
    assert Q.locked_reason(c, "wren") is None  # pilot() has the Rustwing: Juno's Last Run is done
    c.flags.pop("rustwing")
    assert "Juno" in Q.locked_reason(c, "wren") and not Q.start(c, "wren")[0]
    c.flags["rustwing"] = True
    dock_at(c, "halcyon_bastion")
    assert not Q.start(c, "wren")[0] and "wren" not in Q.offered_here(c)  # not at WREN's hangar
    dock_at(c, "port_calder")
    assert "wren" in Q.offered_here(c)
    ok, _ = Q.start(c, "wren")
    assert ok and Q.active(c) == ["wren"] and not Q.start(c, "wren")[0]
    sp, cr, ships = c.sp, c.gold, len(c.ships)
    now = time.time()
    for i, st in enumerate(Q.ARCS["wren"]["steps"]):
        g = st["goal"]
        assert Q.state(c, "wren")["step"] == i
        if g["type"] in ("dock", "have"):
            dock_at(c, g["station"])
            if g["type"] == "have":
                assert not Q.turn_in(c, "wren")[0]  # nothing to hand in yet
                c.cargo[g["item"]] = g["qty"] + 1
        elif g["type"] == "visit":
            in_space(c, g["system"])
        if g["type"] == "fight_ship":
            in_space(c, g["system"])
            site = next(s for s in U.sites(c, now) if s.get("quest") == "wren")
            assert site["kind"] == "combat" and site["level"] >= g["level"]
            assert not Q.turn_in(c, "wren")[0]  # fights are won, not turned in
            assert "✅" in Q.fight_won(c, site) and not Q.fight_won(c, site)  # only once
        elif g["type"] == "fight_foot":
            in_space(c, "teshra")
            assert not Q.foot_site(c, "wren")[0]  # not docked where it happens
            dock_at(c, g["station"])
            site, _ = Q.foot_site(c, "wren")
            assert site["foot"] and site["enemies"] == g["enemies"]
            assert "✅" in Q.fight_won(c, site)
        else:
            ok, msg = Q.turn_in(c, "wren")
            assert ok, (i, msg)
            if g["type"] == "have":
                assert c.cargo[g["item"]] == 1
    assert Q.done(c, "wren") and not Q.active(c)
    r = Q.ARCS["wren"]["reward"]
    assert c.sp > sp + r["sp"] and c.gold > cr + r["cr"] and len(c.ships) == ships + 1
    assert r["title"] in c.flags["titles"]


def test_practice_goals_count_work_done_after_the_step_starts(tmp_path):
    from game.professions import practice
    c = pilot(level=5, ship=True)
    Q.ARCS["_t"] = {"id": "_t", "name": "T", "emoji": "", "group": "profession", "unlock": {},
                    "steps": [{"title": "Mine", "text": "", "goal": {"type": "practice", "prof": "mining", "amount": 3},
                               "reward": {"pp": 100}}] * 10, "reward": {"pp": 1000}}
    try:
        practice(c, "mining", 5)  # before the quest: doesn't count
        Q.start(c, "_t")
        assert not Q.progress(c, "_t")[0] and not Q.turn_in(c, "_t")[0]
        practice(c, "mining", 3)
        pp = c.pp
        assert Q.turn_in(c, "_t")[0] and c.pp == pp + 100
        assert not Q.progress(c, "_t")[0]  # the next step starts counting from now
    finally:
        del Q.ARCS["_t"]


def test_quest_screens_render():
    import discord  # noqa: F401  (the cogs need it)
    from cogs import quests as QC
    c = pilot(level=12, ship=True)
    QC.journal_screen(c)
    QC.arc_screen(c, "wren")
    dock_at(c, "port_calder")
    Q.start(c, "wren")
    for i in range(len(Q.ARCS["wren"]["steps"])):
        Q.state(c, "wren")["step"] = i
        Q._begin_step(c, "wren")
        assert QC.arc_screen(c, "wren")["embed"].description
    for a in Q.ARCS:
        assert QC.arc_screen(c, a)["view"]


def test_quest_bosses_come_alone_so_bigger_parties_do_better():
    import random
    from game.combat import boss_group
    one = boss_group("reaver_bs", ["reaver_cruiser", "reaver_logi"], [16] * 3, random.Random(1), 16, 1.0, escort_from=99)
    assert len(one) == 1  # no escort for a quest boss, even for a trio
    assert len(boss_group("reaver_bs", ["reaver_cruiser"], [16] * 3, random.Random(1), 16)) == 2  # events keep theirs
    c = pilot(level=12, ship=True)
    for a, arc in Q.ARCS.items():
        for i, st in enumerate(arc["steps"]):
            if st["goal"].get("boss"):
                Q.book(c)[a] = {"step": i}
                assert Q._site(c, a, st)["escort_from"] == 99


def test_story_ships_are_unique_and_can_be_bought_again_once_the_arc_is_done():
    from game.data import HULLS
    h = HULLS["q_covenant"]
    assert h["base"] == "penitent" and h["name"] == "Ashen Inquisitor"
    assert h["license"] == "hull_cinder"  # a flagship needs only its faction's frigate license
    assert HULLS["q_xeno"]["license"] == "hull_gadfly"  # relic ships too: their base faction's frigate license
    assert HULLS["q_wren"]["license"] is None  # cheap ones need no license
    assert h["price"] > HULLS["penitent"]["price"]
    c = pilot(level=20, ship=True)
    c.gold = 10_000_000
    c.standing["covenant"] = 5
    dock_at(c, "ashen_cathedral")
    ok, why = U.buy_hull(c, "q_covenant")
    assert not ok and "Purge the Heretics" in why and not U.sold_here(c, "q_covenant")
    Q.book(c)["covenant"] = {"step": len(Q.ARCS["covenant"]["steps"]) - 1}
    Q._begin_step(c, "covenant")
    Q.advance(c, "covenant")  # the last step: the arc is done and pays its reward
    assert Q.done(c, "covenant") and any(s["hull"] == "q_covenant" for s in c.ships)
    from game.professions import SHIP_TREE, grant_ship_node
    grant_ship_node(c, next(k for k, n in SHIP_TREE.nodes.items() if n.get("passive", {}).get("hull_cinder")))
    assert U.sold_here(c, "q_covenant") and U.can_fly(c, "q_covenant")[0]
    n = len(c.ships)
    ok, why = U.buy_hull(c, "q_covenant")
    assert ok, why
    assert len(c.ships) == n + 1


def test_reaching_a_story_place_moves_the_story_on_by_itself():
    """WREN step 6 is "fly to Kessra": arriving is enough, no button to find, and the next goal says where to go."""
    c = pilot(level=12, ship=True)
    dock_at(c, "port_calder")
    Q.start(c, "wren")
    i = next(i for i, st in enumerate(Q.ARCS["wren"]["steps"]) if st["goal"]["type"] == "visit")
    Q.book(c)["wren"]["step"] = i
    Q._begin_step(c, "wren")
    target = Q.ARCS["wren"]["steps"][i]["goal"]["system"]
    in_space(c, "teshra")
    assert Q.auto(c) is None  # not there yet
    d = Q.directions(c, "wren")
    assert "jump" in d and "gate" in d and Q.destination(c, "wren") == target
    assert any(c_ for c_ in Q.gates_toward(c))
    in_space(c, target)
    msg = Q.auto(c)
    assert msg and Q.state(c, "wren")["step"] > i and "Next" in msg and "🎯" in msg
    assert Q.banner(c)


def test_a_won_story_fight_says_where_to_go_next():
    c = pilot(level=12, ship=True)
    dock_at(c, "port_calder")
    Q.start(c, "wren")
    i = next(i for i, st in enumerate(Q.ARCS["wren"]["steps"]) if st["goal"]["type"] == "fight_ship")
    Q.book(c)["wren"]["step"] = i
    Q._begin_step(c, "wren")
    st = Q.ARCS["wren"]["steps"][i]
    in_space(c, st["goal"]["system"])
    site = next(x for x in Q.sites_here(c))
    msg = Q.fight_won(c, site)
    assert "Next" in msg and "🎯" in msg


def test_story_banner_fits_on_the_station_and_space_screens(tmp_path):
    import discord
    import cogs.menu as M
    from game.db import Database

    class Bot:
        db = Database(str(tmp_path / "t.db"))

    class User:
        id, guild = 1, None

    bot = Bot()
    c = pilot(level=12, ship=True)
    dock_at(c, "port_calder")
    Q.start(c, "wren")
    Q.book(c)["wren"]["step"] = 2  # a ship fight in another system
    Q._begin_step(c, "wren")
    bot.db.save(c)
    screen = M.hub_screen(bot, User())
    assert "📖 **WREN's Memory**" in screen["content"]
    def buttons(sc):
        return [getattr(b, "item", b) for b in sc["view"].children]
    story = [b for b in buttons(screen) if (getattr(b, "label", "") or "").startswith("Story: WREN")]
    assert story and story[0].style == discord.ButtonStyle.success  # one green press to your current story
    U.undock(c)
    for site in U.sites(c, time.time()):
        c.site = site["id"]
        bot.db.save(c)
        screen = M.hub_screen(bot, User())
        assert "📖 **WREN's Memory**" in screen["content"] and len(screen["content"]) <= 2000
        assert any(getattr(b, "label", "") == "Story: WREN's Memory (3/14)" for b in buttons(screen))
        rows = {}
        for it in screen["view"].children:
            rows[it.row] = rows.get(it.row, 0) + (5 if hasattr(it, "options") else 1)
        assert all(n <= 5 for n in rows.values()), rows


def test_faction_flagships_are_built_to_the_same_rules():
    """⭐ Each faction arc ends with a flagship: same size, slots, growth and price for every faction, with its own
    signature ability (used in fights) and passive."""
    from game.data import HULLS
    from game.combat import Fighter, run_battle
    from game.professions import grant_ship_node
    ships = {f: HULLS[f"q_{f}"] for f in ("concord", "covenant", "compact")}
    assert all(h.get("flagship") for h in ships.values())
    same = {(h["size"], h["slots"]["rig"], h["slots"]["high"] + h["slots"]["mid"] + h["slots"]["low"], h["price"])
            for h in ships.values()}
    assert len(same) == 1
    assert len({h["signature"] for h in ships.values()}) == 3
    c = pilot(level=20, ship=True)
    hull = "q_compact"
    s = U.new_ship(hull)
    s["upgrades"] = ["missile_launcher"] * 3
    c.ships, c.active_ship = [s], 0
    start = U.flagship_level(c, hull)
    for _ in range(5):
        grant_ship_node(c, "hs_compact_1")
        grant_ship_node(c, "hs_compact_2")
    assert U.FLAGSHIP_LEVEL[0] == start < U.flagship_level(c, hull) <= U.FLAGSHIP_LEVEL[1]
    stats, abilities, passives = U.ship_fight(c)
    assert "fl_compact" in abilities and passives.get("aura_guard")
    foe = Fighter.from_enemy(next(e for e in __import__("game.data", fromlist=["ENEMIES"]).ENEMIES
                                  if e["id"] == "reaver_cruiser"))
    log = run_battle([Fighter.from_ship(c)], [foe], seed=1).log
    assert any("Thornstorm" in line for line in log)


def test_relic_and_profession_ships_have_something_of_their_own():
    """🛸 The alien arcs' ships follow the flagship rules but grow with your best faction's hull skills; WREN's frigate
    too, from a lower start. 🛠️ Profession ships carry a bonus that grows with your rank in that profession."""
    from game.data import HULLS
    from game.professions import perk, prof
    relics = {a: HULLS[f"q_{a}"] for a in ("xeno", "sleepers", "spores")}
    assert all(h.get("flagship") and not h.get("grow_from") for h in relics.values())
    assert len({(h["size"], h["slots"]["rig"], h["grow"], h["price"]) for h in relics.values()}) == 1
    assert len({h["signature"] for h in relics.values()} | {HULLS["q_wren"]["signature"]}) == 4
    c = pilot(level=20, ship=True)
    s = U.new_ship("q_sleepers")
    s["upgrades"] = ["pulse_laser"] * 3
    c.ships, c.active_ship = [s], 0
    start = U.flagship_level(c, "q_sleepers")
    c.ship_nodes += ["hs_covenant_1"] * 5 + ["hs_covenant_2"] * 5  # any faction's hull skills count
    assert start == HULLS["q_sleepers"]["grow"][0] < U.flagship_level(c, "q_sleepers")
    assert "rl_sleepers" in U.ship_fight(c)[1]
    assert U.hull_level("q_wren") > U.hull_level("halberd")
    for a in ("mining", "industry", "trade", "salvaging", "exploration", "hacking", "navigation", "research",
              "diplomacy"):
        assert HULLS[f"q_prof_{a}"]["prof"] == a and HULLS[f"q_prof_{a}"]["prof_perks"]
    c.ships.append(U.new_ship("q_prof_salvaging"))
    before = perk(c, "salvage_yield")
    c.active_ship = len(c.ships) - 1
    low = perk(c, "salvage_yield")
    prof(c, "salvaging")["level"] = 10
    assert before < low < perk(c, "salvage_yield")


def test_fly_there_button_reaches_its_handler():
    """A story's 🚀 Fly there button carries a station id ("st:…"): Discord must route the click back to the travel
    action, or the player only sees "That button has expired"."""
    from cogs import quests as QC, station  # noqa: F401 - registers the travel action
    from cogs.common import ACTIONS, BUTTON_ID
    c = pilot(14, ship=True, gold=900_000)
    dock_at(c, "port_calder")
    checked = 0
    for arc in Q.ARCS:
        fly = Q.fly_target(c, arc)
        if not fly or Q.locked_reason(c, arc):
            continue
        view = QC.arc_screen(c, arc)["view"]
        ids = [i.item.custom_id for i in view.children if hasattr(i, "item")] + \
              [i.custom_id for i in view.children if hasattr(i, "custom_id") and not hasattr(i, "item")]
        fly_ids = [x for x in ids if x and x.startswith("neb:travel:")]
        assert fly_ids, arc
        for cid in fly_ids:
            m = BUTTON_ID.fullmatch(cid)
            assert m and m["action"] in ACTIONS and m["arg"] == fly[0], cid
            checked += 1
    assert checked
