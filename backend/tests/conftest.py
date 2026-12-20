import os
import tempfile

# Keep the test run away from the real database (and its admin account): this must be
# set before any app module is imported.
_TEST_DB_DIR = tempfile.mkdtemp(prefix="vigil_gate_tests_")
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_TEST_DB_DIR, 'test.db')}"
os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-password")

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from app.database.connection import Base, get_db
from app.database.models import Vehicle, GateEvent
from app.core.security import require_user
from app.main import app

@pytest.fixture(scope="function")
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)

@pytest.fixture(scope="function")
def client(db_session):
    """Test client that is already logged in (auth dependency overridden)."""
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[require_user] = lambda: {"sub": "test-user", "role": "admin"}
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()

@pytest.fixture(scope="function")
def anon_client(db_session):
    """Test client with real authentication (not logged in)."""
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()

@pytest.fixture(autouse=True)
def _reset_rate_limits():
    """Rate limiters are module-level; reset them so tests don't depend on run order."""
    from app.routers.stream import _start_request_timestamps
    from app.core.security import login_throttle
    _start_request_timestamps.clear()
    login_throttle._failures.clear()
    yield
