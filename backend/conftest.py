"""
conftest.py
Points every test at a temporary SQLite file instead of airix.db. This
runs at import time, before database.py or main.py are first imported by
any test module, and the file is deleted when the test session ends.
"""
import os
import tempfile

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["AIRIX_DB_URL"] = f"sqlite:///{_tmp_db.name}"


def pytest_sessionfinish(session, exitstatus):
    try:
        from database import engine
        engine.dispose()
    except ImportError:
        pass
    if os.path.exists(_tmp_db.name):
        os.remove(_tmp_db.name)
