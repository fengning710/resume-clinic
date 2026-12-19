"""T1 骨架冒烟测试：/health 与静态首页可访问。"""
from fastapi.testclient import TestClient

from app.main import app

# 用上下文管理器触发 lifespan（init_db 建表），与真实 uvicorn 行为一致
client = TestClient(app)


def test_health_ok():
    with TestClient(app) as c:
        resp = c.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"


def test_static_index_accessible():
    resp = client.get("/static/index.html")
    assert resp.status_code == 200
    assert "AI 简历门诊" in resp.text


def test_root_redirects_to_index():
    resp = client.get("/", follow_redirects=False)
    assert resp.status_code in (301, 302, 307)
    assert resp.headers["location"] == "/static/index.html"
