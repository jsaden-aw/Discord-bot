"""🚚 Freight contracts."""
from game import freight as F
from game import universe as U
from game.data import STATIONS
from test_universe import NOW, dock_at, pilot


def _board(st="port_calder"):
    return F.offers(st, NOW)


def test_every_market_posts_a_board_with_all_sizes_and_the_same_for_everyone():
    for st, info in STATIONS.items():
        b = F.offers(st, NOW)
        if "market" not in info["services"]:
            assert not b
            continue
        assert {j["size"] for j in b} == set(F.SIZES), st
        assert b == F.offers(st, NOW + 60)  # same board until it refreshes
        for j in b:
            lo, hi = F.SIZES[j["size"]][2:4]
            assert lo <= j["vol"] <= hi and 1 <= j["jumps"] <= F.MAX_JUMPS and j["to"] != st
            assert j["collateral"] > j["pay"] > 0


def test_bigger_loads_and_riskier_routes_pay_more():
    sizes = {s: [] for s in F.SIZES}
    for st in STATIONS:
        for j in F.offers(st, NOW):
            sizes[j["size"]].append(j["pay"] / j["jumps"] / j["danger"])
    avg = {s: sum(v) / len(v) for s, v in sizes.items()}
    assert avg["parcel"] < avg["load"] < avg["bulk"] < avg["heavy"]


def test_take_fly_and_deliver_pays_and_refunds_collateral():
    c = pilot(15, ship=True, gold=500_000)
    dock_at(c, "port_calder")
    job = min(_board(), key=lambda j: j["vol"])
    ok, msg = F.accept(c, job["id"], NOW)
    assert ok, msg
    assert c.cargo[F.ITEM] == job["vol"] and c.gold == 500_000 - job["collateral"]
    assert not F.accept(c, job["id"], NOW)[0]  # once each
    assert not F.settle(c, NOW + 60)  # not there yet
    dock_at(c, job["to"])
    notes = F.settle(c, NOW + 3600)
    assert notes and not F.active(c) and c.gold == 500_000 + job["pay"] and not c.cargo.get(F.ITEM)


def test_late_or_dropped_freight_keeps_the_collateral():
    c = pilot(15, ship=True, gold=500_000)
    dock_at(c, "port_calder")
    job = min(_board(), key=lambda j: j["vol"])
    assert F.accept(c, job["id"], NOW)[0]
    assert F.expire(c, NOW + F.DEADLINE_HOURS * 3600 + 1)
    assert not F.active(c) and c.gold == 500_000 - job["collateral"] and not c.cargo.get(F.ITEM)
    d = pilot(15, ship=True, gold=500_000)
    dock_at(d, "port_calder")
    assert F.accept(d, job["id"], NOW)[0] and F.abandon(d, job["id"])[0]
    assert d.gold == 500_000 - job["collateral"] and not d.cargo.get(F.ITEM)


def test_needs_hold_space_collateral_and_a_free_slot():
    c = pilot(15, ship=True, gold=10)
    dock_at(c, "port_calder")
    small = min(_board(), key=lambda j: j["vol"])
    heavy = max(_board(), key=lambda j: j["vol"])
    assert not F.accept(c, small["id"], NOW)[0]  # no collateral money
    c.gold = 10_000_000
    assert not F.accept(c, heavy["id"], NOW)[0]  # a starter hold can't take heavy freight
    c.flags["freight"] = [dict(small, id=f"x{i}", expires=NOW + 9e9) for i in range(F.MAX_ACTIVE)]
    assert "at once" in F.accept(c, small["id"], NOW)[1]


def test_freight_cannot_be_sold_or_listed():
    from game import exchange as X, market as M
    assert not M.traded(F.ITEM)
    c = pilot(15, ship=True, gold=0)
    dock_at(c, "port_calder")
    c.cargo[F.ITEM] = 100
    assert all(F.ITEM not in code for _, code, _ in X.listable(c))
