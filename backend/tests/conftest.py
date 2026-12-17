from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

_TEST_DIR = Path(tempfile.mkdtemp(prefix="harness_tests_"))
os.environ["HARNESS_APP_ENV"] = "test"
os.environ["HARNESS_DATABASE_URL"] = f"sqlite+pysqlite:///{(_TEST_DIR / 'test.db').as_posix()}"
os.environ["HARNESS_SECRET_KEY"] = "test-secret-key-for-unit-tests-only"
os.environ["HARNESS_LOG_LEVEL"] = "ERROR"
os.environ["HARNESS_LOGIN_RATE_LIMIT_PER_MINUTE"] = "1000"
os.environ["HARNESS_AUTO_SYNC_ENABLED"] = "false"
os.environ["HARNESS_AUTO_ANALYZE_NEW_MESSAGES"] = "false"


@pytest.fixture()
def app():
    from app.core.config import get_settings
    from app.db.session import get_engine, reset_engine
    from app.main import create_app
    from app.models import Base

    get_settings.cache_clear()
    reset_engine()
    Base.metadata.create_all(get_engine())
    application = create_app()
    yield application
    Base.metadata.drop_all(get_engine())
    reset_engine()


@pytest.fixture()
def client(app):
    from fastapi.testclient import TestClient

    from app.core.rate_limit import login_rate_limiter

    login_rate_limiter.reset()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db_session(app):
    from app.db.session import get_session_factory

    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()
