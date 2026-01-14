import os
import sys
import pytest

# ensure project root is on sys.path for imports
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import app, db as _db


@pytest.fixture
def client():
    # configure module-level app for testing
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    app.config['SECRET_KEY'] = 'test'
    with app.test_client() as client:
        with app.app_context():
            # ensure a clean database for each test
            try:
                _db.drop_all()
            except Exception:
                pass
            _db.create_all()
        yield client
