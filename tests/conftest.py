import os
import sys
import tempfile

# Make the project importable and point the DB at a throwaway file BEFORE
# anything imports app (importing app runs init_db + seeds the mock dataset).
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database  # noqa: E402

database.DB_PATH = os.path.join(tempfile.mkdtemp(prefix="nba-test-"), "test_nba.db")

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def client():
    import app as app_module  # import here so DB_PATH patch above is in effect
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as c:
        yield c
