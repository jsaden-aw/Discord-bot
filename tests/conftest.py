import os

os.environ.setdefault("NEB_STRICT_IDS", "1")  # a button id Discord can't route back fails the tests

import pytest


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
