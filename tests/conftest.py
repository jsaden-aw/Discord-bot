import os

os.environ.setdefault("NEB_STRICT_IDS", "1")  # a button id Discord can't route back fails the tests

import pytest


@pytest.fixture(autouse=True)
def _no_roaming_incursion(request, monkeypatch):
    """A Xeno incursion roams to a new system each real day and shuts its stations. Keep it out of every test (so
    none fails just on the days it lands on the test's station), except tests marked @pytest.mark.incursion."""
    if request.node.get_closest_marker("incursion") is None:
        from game import incursion as INC
        monkeypatch.setattr(INC, "holding", lambda *a, **k: None)
    yield


def pytest_configure(config):
    config.addinivalue_line("markers", "incursion: let the daily Xeno incursion hold systems in this test")


@pytest.fixture(autouse=True)
def _fresh_shared_mission_pool():
    """Level 1 security missions are shared world state: start every test with an empty pool."""
    from game import beacon as BC, colony as COL, incursion as INC, party as PARTY, security as SEC
    SEC.DB, SEC._POOL = None, None
    PARTY.DB = None
    PARTY.reset()
    INC.reset()
    BC.reset()
    COL.reset()
    yield
    SEC.DB, SEC._POOL = None, None
    PARTY.DB = None
    PARTY.reset()
