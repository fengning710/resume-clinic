"""测试公共夹具：每个测试用独立的临时 SQLite，避免污染开发库。"""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr("app.db.DB_PATH", str(tmp_path / "test.db"))
    from app.main import app

    # with 触发 lifespan：init_db 建表 + 种子账号，与真实 uvicorn 一致
    with TestClient(app) as c:
        yield c
