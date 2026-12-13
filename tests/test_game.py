import random

from game import combat
from game.character import Character
from game.combat import Fighter, add_status, pick_enemies, rewards_for, run_battle
from game.data import ABILITIES, CLASSES, ENEMIES, STARTER_CLASSES, STATUSES
from game.db import Database
from game.skilltree import TREE


def enemy(eid: str) -> Fighter:
    return Fighter.from_enemy(next(e for e in ENEMIES if e["id"] == eid))


def test_board_is_fully_connected():
    """Every node can be reached from every class license."""
    for info in CLASSES.values():
        seen, todo = {info["keystone"]}, [info["keystone"]]
        while todo:
            for n in TREE.links[todo.pop()]:
                if n not in seen:
                    seen.add(n)
                    todo.append(n)
        assert seen == set(TREE.nodes), f"{info['name']} can't reach {set(TREE.nodes) - seen}"


def test_board_is_big_with_8_licenses():
    assert len(TREE.nodes) >= 150 and len(TREE.keystones) == 8 and len(STARTER_CLASSES) == 4
    for cid, info in CLASSES.items():
        ks = TREE.nodes[info["keystone"]]
        assert ks["kind"] == "keystone" and ks["passive"] and len(ks["abilities"]) == 2, cid


def test_every_class_starts_with_its_license_abilities():
    expected = {"vanguard": ["provoke", "shield_bash"], "medic": ["combat_stims", "nano_patch"],
                "hacker": ["corrode", "static_field"], "gunner": ["paint_target", "precision_shot"]}
    for cid, abilities in expected.items():
        assert Character.new(1, "T", cid).abilities() == abilities


def test_unlock_rules():
    c = Character.new(1, "Test", "vanguard")
    assert c.unlocked == {"ks_vanguard"}
    ok, msg = c.unlock("ks_hacker")
    assert not ok and "connected" in msg
    stat = next(n for n in TREE.available(c.unlocked) if TREE.nodes[n]["kind"] == "stat")
    assert not c.unlock(stat)[0]  # board nodes cost SP, and a new pilot has none
    c.sp = 500
    ok, _ = c.unlock(stat)
    assert ok and c.sp == 500 - c.board_paid() and c.ap == 300 and c.level == 2  # LP is for ship licenses; SP spent levels you
    c.sp = 0
    ok, msg = c.unlock(TREE.available(c.unlocked)[0])
    assert not ok and "SP" in msg


def test_only_three_class_licenses_but_everything_else_is_open():
    c = Character.new(1, "Collector", "gunner")
    c.sp = 1_000_000
    while True:
        options = TREE.available(c.unlocked)
        if not options:
            break
        assert c.unlock(options[-1])[0]  # most expensive first, so licenses get bought as soon as possible
    assert TREE.keystone_count(c.unlocked) == TREE.max_keystones == 3
    missing = TREE.keystones - c.unlocked
    wings = {f"{TREE.nodes[k]['cls']}_{w}" for k in missing for w in ("w1", "w2", "mastery")}
    assert c.unlocked | missing | wings == set(TREE.nodes)  # everything but other classes' licenses and wings
    other = next(iter(missing))
    ok, msg = c.unlock(other)
    assert not ok and "class licenses" in msg


def test_class_licenses_are_far_apart_on_the_rim():
    from collections import deque
    for k in TREE.keystones:
        x, y = TREE.nodes[k]["pos"]
        assert ((x - 50) ** 2 + (y - 50) ** 2) ** 0.5 > 25  # out on the edge
        seen, q = {k: 0}, deque([k])
        while q:
            a = q.popleft()
            for b in TREE.links[a]:
                if b not in seen:
                    seen[b] = seen[a] + 1
                    q.append(b)
        assert min(seen[o] for o in TREE.keystones - {k}) >= 8


def test_wing_only_opens_through_its_license():
    c = Character.new(1, "W", "gunner")
    assert "gunner_w1" in TREE.available(c.unlocked)
    for cls in ("vanguard", "shade"):
        wing = {f"{cls}_w1", f"{cls}_w2"}
        assert all(TREE.links[w] & TREE.keystones == {f"ks_{cls}"} for w in wing)
        assert TREE.links[f"{cls}_w1"] - {f"ks_{cls}", f"{cls}_mastery"} == set()


def test_respec_refunds_everything_and_changes_class():
    c = Character.new(1, "R", "gunner")
    c.sp, c.gold = 6000, 5000
    spent = 0
    for _ in range(6):
        n = TREE.available(c.unlocked)[0]
        spent += c.node_price(n)  # what you actually paid comes back
        c.unlock(n)
    sp, level = c.sp, c.level
    assert not c.respec("psion")[0]  # advanced classes can't be a starting class
    ok, msg = c.respec("medic")
    assert ok and c.cls == "medic" and c.unlocked == {"ks_medic"} and c.sp == sp + spent
    assert c.gold == 5000 - (250 + 50 * level) and c.level == 1
    c.gold = 0
    assert not c.respec("gunner")[0]


def test_squads_are_paid_more_per_player():
    from game.combat import guild_sp, merc_lp, squad_rewards, squad_share
    assert [squad_share(n) for n in (1, 2, 3, 4)] == [1, 1.25, 1.5, 1.75]
    assert [merc_lp(n) for n in (1, 2, 3, 4)] == [25, 31, 38, 44]
    assert merc_lp(1, 1.6) == 40  # anomalies pay more
    assert abs(guild_sp("sewer_sweep", 4, 5) - 1.75 * guild_sp("sewer_sweep", 1, 5)) <= 4
    assert guild_sp("sewer_sweep", 1, 10) > guild_sp("sewer_sweep", 1, 2)  # scales with your level
    assert guild_sp("ember_crusade", 1, 10) > guild_sp("sewer_sweep", 1, 10)  # harder jobs pay more
    solo = sum(squad_rewards(pick_enemies(5, 1, random.Random(i + 500)), 1, 5)[0] for i in range(100))
    four = sum(squad_rewards(pick_enemies(5, 4, random.Random(i + 500)), 4, 5)[0] for i in range(100))
    assert 1.5 < four / solo < 2.0  # about 1.75x each


def test_stats_include_nodes_and_levels():
    c = Character.new(1, "Test", "hacker")
    info = CLASSES["hacker"]
    assert c.stats()["mag"] == info["base"]["mag"] + 10  # the Exploit license gives +10 TECH
    assert c.stats()["crit"] == 5 and c.stats()["critdmg"] == 150
    c.level = 2
    assert c.ap == 300  # levels give stats, not LP
    assert c.stats()["hp"] == info["base"]["hp"] + info["growth"]["hp"]


def test_battle_finishes_and_has_a_log():
    players = [Fighter.from_character(Character.new(i, f"P{i}", cls)) for i, cls in enumerate(STARTER_CLASSES)]
    enemies = pick_enemies(1, len(players), random.Random(1))
    result = run_battle(players, enemies, seed=42)
    assert result.winner in ("players", "enemies", None)
    assert result.log and len(result.hp_after_round) == result.rounds == len(result.effects_after_round)


def test_strong_party_beats_drones():
    hero = Character.new(1, "Hero", "gunner")
    hero.level = 10
    result = run_battle([Fighter.from_character(hero)], [enemy("scrap_drone")], seed=1)
    assert result.winner == "players"


def test_medic_heals_and_buffs():
    f = Fighter.from_character(Character.new(1, "Doc", "medic"))
    f.hp = f.max_hp // 3  # hurt enough to heal, healthy enough to also buff
    result = run_battle([f], [enemy("war_mech")], seed=3)
    assert any("uses Nano-Patch" in line for line in result.log)
    assert any("Stimmed" in line for line in result.log)


def test_vanguard_taunt_draws_attacks():
    tank = Fighter.from_character(Character.new(1, "Tank", "vanguard"))
    gunner = Fighter.from_character(Character.new(2, "Gun", "gunner"))
    gunner.stats["spd"] = 0  # tank acts first and provokes
    mite = enemy("void_mite")
    mite.stats["spd"] = 1
    result = run_battle([tank, gunner], [mite], seed=5)
    round1 = result.log[1:result.log.index("**— Round 2 —**")] if "**— Round 2 —**" in result.log else result.log
    assert any("Tank uses Provoke" in line for line in round1)
    mite_hits = [line for line in round1 if line.startswith(("⚔️ Void Mite", "💥 Void Mite"))]
    assert mite_hits and all("Tank" in line for line in mite_hits)


def test_hacker_debuffs_stack_up():
    hacker = Character.new(1, "Hax", "hacker")
    hacker.unlocked |= {"hacker_virus"}
    result = run_battle([Fighter.from_character(hacker)], [enemy("war_mech")], seed=2)
    assert any("Corroded x" in line for line in result.log)
    assert any("Static x" in line for line in result.log)
    assert any("Poison x" in line and "deals" in line for line in result.log)


def test_stacking_statuses_change_stats():
    f = enemy("space_pirate")
    before = f.stat("def")
    add_status(None, f, "corroded", 5)
    assert f.stat("def") == before * (1 - 0.2)
    add_status(None, f, "blind", 60)  # caps at 50 stacks
    assert f.stacks("blind") == 50 and f.stat("acc") == f.stats["acc"] - 50


def test_chill_freezes_and_frozen_skips_a_turn():
    f = enemy("space_pirate")
    add_status(None, f, "chill", 3)
    assert not f.has("frozen")
    add_status(None, f, "chill", 2)
    assert f.has("frozen") and not f.has("chill")
    flags = combat._start_turn(f, [f], [], random.Random(0))
    assert flags["skip"] and f.has("steady")  # once the freeze ends they're Steady for a bit
    gunner = Fighter.from_character(Character.new(1, "P", "gunner"))
    assert add_status(gunner, f, "stun").startswith("Steady")


def test_overload_detonates_static():
    hacker = Fighter.from_character(Character.new(1, "Hax", "hacker"))
    hacker.stats["acc"] = 100
    target, plain = enemy("space_pirate"), enemy("space_pirate")
    add_status(None, target, "static", 6)
    hit = combat._strike(hacker, target, "overload", random.Random(1), [target])
    combat._strike(hacker, plain, "overload", random.Random(1), [plain])
    assert not target.has("static") and "discharges" in hit[0]
    assert target.has("stun") and target.hp < plain.hp


def test_marked_target_takes_a_sure_crit():
    gun = Fighter.from_character(Character.new(1, "Gun", "gunner"))
    gun.stats["acc"] = 100
    gun.stats["crit"] = 0
    t = enemy("war_mech")
    add_status(None, t, "marked")
    line = combat._strike(gun, t, "attack", random.Random(3), [t])[0]
    assert "crit" in line and not t.has("marked")


def test_shade_license_starts_in_stealth():
    c = Character.new(1, "Sneak", "gunner")
    c.unlocked.add("ks_shade")
    result = run_battle([Fighter.from_character(c)], [enemy("scrap_drone")], seed=1)
    assert "slips into the shadows" in result.log[0]


def test_abilities_and_statuses_are_valid():
    for ab_id, ab in ABILITIES.items():
        assert ab["kind"] in ("damage", "heal", "buff", "debuff"), ab_id
        if ab["kind"] in ("buff", "debuff"):
            assert ab.get("apply") or ab.get("repair") in ("s", "a", "h") or ab.get("neut") or ab.get("nos"), ab_id
        for spec in ab.get("apply", []):
            assert spec["status"] in STATUSES, (ab_id, spec)
        for sid in ab.get("vs", {}):
            assert sid in STATUSES or sid == "debuffs", (ab_id, sid)
    for e in ENEMIES:
        assert all(a in ABILITIES for a in e["abilities"]), e["id"]


def test_rewards():
    enemies = pick_enemies(1, 2, random.Random(0))
    xp, gold = rewards_for(enemies)
    assert xp > 0 and gold > 0


def test_db_roundtrip(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    c = Character.new(7, "Saved", "gunner")
    c.unlock(TREE.available(c.unlocked)[0])
    db.save(c)
    loaded = db.get(7)
    assert loaded == c
    db.delete(7)
    assert db.get(7) is None


def test_old_grid_nodes_are_refunded(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    db.save(Character(9, "Vet", "vanguard", level=3, ap=1, unlocked={"bw_core", "bw_str1", "bw_bash"}))
    c = db.get(9)  # saved with node ids from the old 37-node grid
    assert c.unlocked == {"ks_vanguard"} and c.ap == 1 + 1 + 2  # bw_core was free; stat 1 + ability 2
    db.save(c)
    assert db.get(9).ap == 4  # only refunded once


def test_mission_alerts_are_per_server(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    db.set_alerts(1, 100, True)
    db.set_alerts(2, 100, True)
    db.set_alerts(1, 200, True)
    assert sorted(db.alert_users(100)) == [1, 2] and db.alert_users(200) == [1]
    db.set_alerts(1, 100, False)
    assert db.alert_users(100) == [2] and db.alerts_on(1, 200) and not db.alerts_on(1, 100)


def test_db_ignores_old_classes(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    db.save(Character(9, "Old", "warrior", unlocked={"might_core"}))
    assert db.get(9) is None


def test_encounters_scale_with_squad():
    from game.combat import threat_budget
    solo = pick_enemies(3, 1, random.Random(0), [3])
    squad = pick_enemies(3, 4, random.Random(0), [3, 3, 3, 3])
    assert threat_budget([3]) == 3 and threat_budget([3] * 4) == 12
    assert 1 <= len(solo) <= len(squad) <= 4
    assert max(f.scale for f in squad) > max(f.scale for f in solo)


def test_story_screens_render():
    from game.port_art import render_pilot, render_spaceport, render_story
    from game.story import INTRO, pilot_line
    c = Character.new(1, "Kai", "hacker")
    assert render_spaceport(c, 50).getbuffer().nbytes > 1000
    assert render_pilot(c).getbuffer().nbytes > 1000
    for i, (title, body) in enumerate(INTRO):
        assert body and render_story(title, i, len(INTRO)).getbuffer().nbytes > 1000
    assert pilot_line(1).startswith('"')


def test_board_and_card_render():
    from game.render import render_card, render_class_select, render_grid
    c = Character.new(1, "Kai", "hacker")
    assert render_grid(c.unlocked, "Kai").getbuffer().nbytes > 1000
    assert render_grid(c.unlocked, "Kai", full=True).getbuffer().nbytes > 1000
    assert render_card(c, 50).getbuffer().nbytes > 1000
    assert render_class_select("medic").getbuffer().nbytes > 1000


def test_shop_buy_equip_sell(tmp_path):
    c = Character.new(5, "Shopper", "gunner")
    base = c.stats()
    assert not c.buy("pulse_rifle")[0]  # no credits yet
    c.gold = 370  # 330: shops charge more than a crafted one is worth
    assert c.buy("pulse_rifle")[0] and c.gold == 40
    assert not c.buy("pulse_rifle")[0]  # already owned
    assert c.stats() == base  # owning isn't wearing
    assert c.equip("pulse_rifle")[0]
    assert c.stats()["str"] == base["str"] + 50 and c.stats()["acc"] == base["acc"] + 4
    db = Database(str(tmp_path / "shop.db"))
    db.save(c)
    loaded = db.get(5)
    assert loaded.gear == ["pulse_rifle"] and loaded.equipped == {"weapon": "pulse_rifle"}
    assert loaded.sell("pulse_rifle")[0]
    assert loaded.gold == 40 + 80 and not loaded.equipped  # sold back at half the old price and loaded.stats() == base


def test_old_database_gets_gear_columns(tmp_path):
    import sqlite3
    path = str(tmp_path / "old.db")
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE characters (user_id INTEGER PRIMARY KEY, name TEXT NOT NULL, cls TEXT NOT NULL, "
                "level INTEGER NOT NULL, xp INTEGER NOT NULL, ap INTEGER NOT NULL, gold INTEGER NOT NULL, "
                "unlocked TEXT NOT NULL)")
    con.execute("INSERT INTO characters VALUES (9, 'Old', 'medic', 2, 0, 3, 50, '[]')")
    con.commit()
    con.close()
    c = Database(path).get(9)
    assert c.name == "Old" and c.gear == [] and c.equipped == {} and c.unlocked == {"ks_medic"}


def test_supplies_stack_save_and_heal(tmp_path):
    from game.character import MAX_SUPPLY
    from game.combat import use_supply
    c = Character.new(3, "Medkit", "medic")
    c.gold = 1000
    for _ in range(MAX_SUPPLY):
        assert c.buy("med_gel")[0]
    assert not c.buy("med_gel")[0]  # bag full
    db = Database(str(tmp_path / "s.db"))
    db.save(c)
    c = db.get(3)
    assert c.supplies == {"med_gel": MAX_SUPPLY}
    f = Fighter.from_character(c)
    f.hp = 0  # downed
    assert c.take_supply("med_gel")
    line = use_supply(f, "med_gel")
    assert f.alive and "back on their feet" in line
    add_status(None, f, "poison", 3)
    use_supply(f, "purge_shot")
    assert not f.effects
    use_supply(f, "stim_pack")
    assert f.has("stimmed")


def test_contract_stages_end_with_an_elite():
    from game.combat import contract_enemies
    from game.data import CONTRACTS
    for cid, con in CONTRACTS.items():
        lv = con["min_level"]
        last = len(con["stages"]) - 1
        for st in range(last + 1):
            foes = contract_enemies(cid, st, [lv, lv], random.Random(st))
            assert 1 <= len(foes) <= 4
            elite = [f for f in foes if f.name.startswith("Elite")]
            assert bool(elite) == (st == last)


def test_contract_run_pays_ap_only_when_cleared(tmp_path):
    import asyncio
    import cogs.contracts as k

    db = Database(str(tmp_path / "c.db"))
    for uid in (1, 2):
        db.save(Character.new(uid, f"P{uid}", "vanguard"))

    class Bot:
        pass
    bot = Bot()
    bot.db = db

    class FakeBattle:
        logs = {}

        async def _frame(self, *a, **kw):
            pass
    bot.get_cog = lambda name: FakeBattle()

    class Msg:
        id = 1

    async def go(outcome):
        run = k.ContractRun(k.ContractsCog(bot), Msg(), "sewer_sweep", 1, [db.get(1), db.get(2)])
        return await run.finish(outcome, None, [[]], 3)

    before = db.get(1).ap
    asyncio.run(go("failed"))
    assert db.get(1).ap == before and db.get(1).sp == 0
    report = asyncio.run(go("cleared"))
    sp = db.get(1).sp
    assert sp > 0 and db.get(2).sp == sp and db.get(1).ap == before  # guild runs pay SP, not LP
    assert f"+{sp:,} SP" in report[1]


def test_every_ability_and_node_has_a_description():
    from game.data import ABILITIES
    from game.describe import ability_text, node_text
    for a in ABILITIES:
        text = ability_text(a)
        assert ("turn" in text or "No cooldown" in text) and len(text) < 1024  # fits one embed field
    for n in TREE.nodes:
        assert node_text(n, {"ks_vanguard"})


def test_juno_chapters_have_no_level_requirement():
    from cogs.contracts import blocked
    c = Character.new(1, "New", "hacker")
    assert blocked(c, "juno_1") is None


def test_up_to_three_characters_switch_without_losing_anything(tmp_path):
    db = Database(str(tmp_path / "slots.db"))
    a = Character.new(7, "Ash", "vanguard")
    a.gold = 1234
    db.save(a)
    assert db.character_count(7) == 1 and db.benched(7) == []
    assert db.bench(7) and db.get(7) is None  # making a second character benches the first
    db.save(Character.new(7, "Bree", "medic"))
    assert db.character_count(7) == 2
    [slot] = db.benched(7)
    assert slot["name"] == "Ash" and slot["cls"] == "vanguard"
    assert db.switch_to(7, slot["id"])
    back = db.get(7)
    assert back.name == "Ash" and back.gold == 1234 and back.cls == "vanguard"
    assert [o["name"] for o in db.benched(7)] == ["Bree"] and db.character_count(7) == 2
    assert not db.switch_to(8, db.benched(7)[0]["id"])  # someone else's slot


def test_duel_is_player_against_player_and_changes_nothing():
    a, b = Character.new(1, "Ash", "vanguard"), Character.new(2, "Bree", "gunner")
    before = (a.to_state(), b.to_state(), a.gold, b.gold)
    left, right = Fighter.from_character(a), Fighter.from_character(b)
    right.side = "enemies"
    result = run_battle([left], [right], seed=4)
    assert result.winner in ("players", "enemies", None)
    assert any(ln.startswith("📊 Ash") and "Bree" in ln for ln in result.log)  # duel status line names both
    assert (a.to_state(), b.to_state(), a.gold, b.gold) == before


def test_low_and_null_sec_fights_have_level_floors():
    from game import universe as U
    assert U.danger_floor({"sec": 1.0}) == 0 and U.danger_floor({"sec": 0.5}) == 0  # high-sec scales to you
    assert U.danger_floor({"sec": 0.4}) == 20 and U.danger_floor({"sec": 0.2}) == 22  # low-sec: 20+
    assert U.danger_floor({"sec": 0.0}) == 30  # null-sec: 30+
    assert U.danger_floor({"sec": -1, "wh_class": "1", "level": 40}) == 40  # wormholes: 40+
    assert U.danger_floor({"sec": -1, "wh_class": "6", "level": 55}) == 55
    assert [U.band_pay({"sec": x}) for x in (0.9, 0.3, 0.0)] == [1.0, 2.0, 3.0]


def test_players_focus_the_weakest_enemy():
    import random
    from game.combat import _focus
    me = Fighter.from_character(Character.new(1, "P", "gunner"))
    a, b, c = (enemy("scrap_drone") for _ in range(3))
    b.hp = 3
    assert all(_focus(me, [a, b, c], random.Random(s)) is b for s in range(20))


def test_shade_opening_stealth_doesnt_break_the_battle_replay():
    """The Shade keystone logs a line before round 1; the replay used to crash on it (fights wouldn't launch)."""
    from cogs.battle import split_rounds
    shade = Fighter.from_character(Character.new(1, "Shade", "gunner"))
    shade.passives["stealth_start"] = 1
    result = run_battle([shade], [enemy("scrap_drone")], seed=4)
    assert not result.log[0].startswith("**— Round")  # the stealth line comes first
    rounds = split_rounds(result.log)
    assert rounds[0][0].startswith("**— Round 1") and any("shadows" in ln for ln in rounds[0])
    assert sum(len(r) for r in rounds) == len(result.log)


def test_speed_earns_extra_turns():
    """SPD sets the order; being much faster than the other side also wins ⚡ extra turns at the end of a round."""
    from game.combat import Fighter, TEMPO_GRACE, TEMPO_PER_SPD, run_battle, tempo_gain

    def dummy(name, side, spd, hp=5000):
        return Fighter(name, side, {"hp": hp, "str": 10, "mag": 1, "def": 0, "spd": spd, "crit": 0, "critdmg": 150,
                                    "acc": 0, "eva": 0, "res": 0}, [])

    fast, slow = dummy("Fast", "players", 17), dummy("Slow", "enemies", 6)
    assert tempo_gain(fast, [slow]) == 1.0 and tempo_gain(slow, [fast]) == 0
    assert tempo_gain(dummy("Edge", "players", 7), [slow]) == 0  # a 1-SPD edge only wins the first move
    assert abs(tempo_gain(dummy("Half", "players", 12), [slow]) - (12 - 6 - TEMPO_GRACE) * TEMPO_PER_SPD) < 1e-9
    r = run_battle([fast], [slow], seed=1)
    extra = [ln for ln in r.log if "extra turn" in ln]
    assert extra and all("Fast" in ln for ln in extra)
    assert len(extra) >= r.rounds - 1  # one every round
