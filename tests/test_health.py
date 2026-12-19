"""T1 骨架冒烟测试：/health 与静态首页可访问。"""
from fastapi.testclient import TestClient

from app.main import app


def test_health_ok(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"


def test_static_index_accessible():
    resp = TestClient(app).get("/static/index.html")
    assert resp.status_code == 200
    assert "AI 简历门诊" in resp.text


def test_root_redirects_to_index():
    resp = TestClient(app).get("/", follow_redirects=False)
    assert resp.status_code in (301, 302, 307)
    assert resp.headers["location"] == "/static/index.html"
