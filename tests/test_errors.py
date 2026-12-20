"""T8 错误页与日志测试：页面请求 404 出错误页，API 404 仍是 JSON。"""


def test_page_404_returns_error_page(client):
    resp = client.get("/nonexistent-page")
    assert resp.status_code == 404
    assert "404" in resp.text and "回到首页" in resp.text


def test_api_404_stays_json(client):
    r = client.post("/api/auth/register", json={"username": "grace", "password": "secret1"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    resp = client.get("/api/resumes/999999", headers=h)
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/json")


def test_api_error_shape_unchanged(client):
    """API 统一错误格式 {"detail": ...} 不被错误页逻辑破坏。"""
    resp = client.get("/api/auth/me")
    assert resp.status_code == 401
    assert "detail" in resp.json()
