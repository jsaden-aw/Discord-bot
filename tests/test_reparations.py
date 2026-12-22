"""🛃 Docking fees at hostile stations and 🏛️ reparations."""
from game import universe as U
from game.data import STATIONS
from test_universe import pilot


def _outside(c, st):
    c.docked = None
    c.location = STATIONS[st]["system"]
    c.site = f"station:{st}"


def test_banned_pilot_is_told_the_fee_and_can_pay_to_dock():
    c = pilot(15, ship=True, gold=100_000)
    c.standing["concord"] = -6.0
    _outside(c, "halcyon_bastion")
    ok, msg = U.dock(c)
    assert not ok and "60,000 Cr" in msg and "reparations" in msg
    assert U.dock_fee(c) == 60_000
    ok, msg = U.dock(c, pay=True)
    assert ok and c.docked == "halcyon_bastion" and c.gold == 40_000


def test_fee_needs_the_money_and_friendly_stations_are_free():
    c = pilot(15, ship=True, gold=1_000)
    c.standing["concord"] = -5.5
    _outside(c, "halcyon_bastion")
    assert not U.dock(c, pay=True)[0] and c.gold == 1_000
    c.standing["concord"] = -1.0
    assert U.dock_fee(c) == 0 and U.dock(c)[0] and c.gold == 1_000


def test_reparations_only_at_that_factions_stations_and_stop_at_neutral():
    c = pilot(15, ship=True, gold=1_000_000)
    c.standing["concord"] = -2.3
    c.standing["compact"] = -1.0
    c.docked = "halcyon_bastion"
    assert U.reparation_offer(c) == ("concord", 2.3)
    ok, _ = U.reparations(c, 0.5)
    assert ok and U.standing(c, "concord") == -1.8 and c.gold == 1_000_000 - 25_000
    assert U.standing(c, "compact") == -1.0  # nobody else's standing moves
    ok, _ = U.reparations(c, 5)  # asking for more than you owe only pays up to neutral
    assert ok and U.standing(c, "concord") == 0.0 and c.gold == 1_000_000 - 25_000 - 90_000
    assert not U.reparations(c, 0.1)[0]  # nothing left to mend here
    c.docked = "port_calder"  # an independent station
    assert U.reparation_offer(c) is None


def test_reparations_screen_draws():
    import cogs.menu as M

    class Bot:
        class db:
            influence = staticmethod(lambda sid: {})
    c = pilot(15, ship=True, gold=1_000_000)
    c.standing["concord"] = -3.0
    c.docked = "halcyon_bastion"
    s = M.standings_screen(Bot, c)
    assert "Reparations" in s["embed"].description
