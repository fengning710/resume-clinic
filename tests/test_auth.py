"""T2 认证测试：注册 / 登录 / JWT / 校验规则 / 种子账号。"""


def test_register_and_login_flow(client):
    r = client.post("/api/auth/register", json={"username": "alice", "password": "secret1"})
    assert r.status_code == 200
    token = r.json()["token"]
    assert r.json()["username"] == "alice"

    # 用 token 访问 /me
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["username"] == "alice"

    # 登录换新 token
    r2 = client.post("/api/auth/login", json={"username": "alice", "password": "secret1"})
    assert r2.status_code == 200
    assert r2.json()["token"]


def test_register_duplicate_username(client):
    client.post("/api/auth/register", json={"username": "bob", "password": "secret1"})
    r = client.post("/api/auth/register", json={"username": "bob", "password": "other22"})
    assert r.status_code == 409


def test_register_validation(client):
    assert client.post("/api/auth/register", json={"username": "ab", "password": "secret1"}).status_code == 400
    assert client.post("/api/auth/register", json={"username": "bad name", "password": "secret1"}).status_code == 400
    assert client.post("/api/auth/register", json={"username": "carol", "password": "123"}).status_code == 400


def test_login_wrong_password(client):
    client.post("/api/auth/register", json={"username": "dave", "password": "secret1"})
    r = client.post("/api/auth/login", json={"username": "dave", "password": "wrong!!"})
    assert r.status_code == 401
    # 用户不存在也返回同样的 401（不泄露存在性）
    r2 = client.post("/api/auth/login", json={"username": "ghost", "password": "whatever"})
    assert r2.status_code == 401


def test_me_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer bogus.token"}).status_code == 401


def test_seed_demo_account(client):
    r = client.post("/api/auth/login", json={"username": "demo", "password": "demo123"})
    assert r.status_code == 200
    assert r.json()["username"] == "demo"
