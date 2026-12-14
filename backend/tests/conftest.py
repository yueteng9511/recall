import pytest
from fastapi.testclient import TestClient

from app import db as dbmod
from app.config import get_settings
from app.llm import LLMClient, set_llm
from app.llm.fake import FakeProvider


@pytest.fixture
def fake_llm():
    fake = FakeProvider()
    clock = {"t": 0.0}

    def sleep(seconds):  # simulated time: tests never really wait out rate limits
        clock["t"] += seconds
    set_llm(LLMClient([fake], sleep=sleep, clock=lambda: clock["t"]))
    yield fake
    set_llm(None)


@pytest.fixture
def client(tmp_path, monkeypatch, fake_llm):
    settings = get_settings()
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    dbmod.configure(f"sqlite:///{tmp_path / 'test.db'}")
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture
def db(client):
    s = dbmod.SessionLocal()
    yield s
    s.close()
