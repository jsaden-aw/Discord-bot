import pytest


@pytest.fixture(autouse=True)
def _fresh_shared_mission_pool():
    """Level 1 security missions are shared world state: start every test with an empty pool."""
    from game import security as SEC
    SEC.DB, SEC._POOL = None, None
    yield
    SEC.DB, SEC._POOL = None, None
