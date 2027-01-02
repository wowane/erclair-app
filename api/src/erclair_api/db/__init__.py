"""Database access: the engine and `session_scope`. Models in `models.py`, keyset paging in `pagination.py`."""

from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

_engine = None
_Session: sessionmaker | None = None


def init_engine(url: str) -> None:
    global _engine, _Session
    # A failed statement ends up in the logs: without its values (names, addresses, password hashes).
    _engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
    _Session = sessionmaker(_engine, expire_on_commit=False)


def engine():
    assert _engine is not None, "init_engine() not called"
    return _engine


def constraint_of(error: IntegrityError) -> str:
    """The constraint a write broke. Log this, never the error itself: Postgres quotes the values in it."""
    return getattr(getattr(error.orig, "diag", None), "constraint_name", None) or ""


@contextmanager
def session_scope():
    assert _Session is not None, "init_engine() not called"
    session: Session = _Session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
