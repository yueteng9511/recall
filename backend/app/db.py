from collections.abc import Iterator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


_engine = None
_SessionLocal: sessionmaker | None = None


def _set_pragmas(dbapi_conn, _record):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA busy_timeout=5000")
    cur.close()


def configure(database_url: str | None = None):
    """(Re)create the engine. Tests call this with a temp database."""
    global _engine, _SessionLocal
    if database_url is None:
        path = get_settings().database_path
        path.parent.mkdir(parents=True, exist_ok=True)
        database_url = f"sqlite:///{path}"
    _engine = create_engine(database_url, connect_args={"check_same_thread": False})
    event.listen(_engine, "connect", _set_pragmas)
    _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def engine():
    if _engine is None:
        configure()
    return _engine


def SessionLocal() -> Session:
    if _SessionLocal is None:
        configure()
    return _SessionLocal()


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


FTS_SQL = [
    # External-content FTS5 index over chunks; trigram tokenizer works for Chinese text.
    """CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
        text, content='chunks', content_rowid='id', tokenize='trigram')""",
    """CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
        INSERT INTO chunks_fts(rowid, text) VALUES (new.id, new.text); END""",
    """CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
        INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES('delete', old.id, old.text); END""",
    """CREATE TRIGGER IF NOT EXISTS chunks_au AFTER UPDATE ON chunks BEGIN
        INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES('delete', old.id, old.text);
        INSERT INTO chunks_fts(rowid, text) VALUES (new.id, new.text); END""",
    # A question is "wrong" when its most recent attempt scored below 1.
    """CREATE VIEW IF NOT EXISTS wrong_questions AS
        SELECT a.question_id, a.id AS attempt_id, a.score, a.user_answer, a.created_at
        FROM attempts a
        WHERE a.id = (SELECT a2.id FROM attempts a2 WHERE a2.question_id = a.question_id
                      ORDER BY a2.created_at DESC, a2.id DESC LIMIT 1)
          AND a.score < 1""",
]


def init_db():
    from . import models  # noqa: F401  (register tables)

    eng = engine()
    Base.metadata.create_all(eng)
    with eng.begin() as conn:
        for stmt in FTS_SQL:
            conn.execute(text(stmt))
        # A background job that was cut off by a restart can never finish.
        conn.execute(text(
            "UPDATE materials SET status='failed', error_message='分析中斷（伺服器重新啟動），請重新分析' "
            "WHERE status='processing'"))
