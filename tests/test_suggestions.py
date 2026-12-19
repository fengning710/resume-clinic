"""T5 建议采纳/放弃测试：状态流转、校验、数据隔离。"""
import pytest

RESUME_TEXT = (
    "Worked on the campus library management system for two years. "
    "Designed the database schema and implemented the search API. "
    "Improved query performance by 40 percent through caching and indexing. "
    "Led a team of three students and delivered the project on time."
)


@pytest.fixture()
def suggestion_id(client):
    """注册 alice，mock LLM 生成含 2 条建议的诊断，返回 (headers, suggestion_id)。"""

    def _make():
        r = client.post("/api/auth/register", json={"username": "alice", "password": "secret1"})
        h = {"Authorization": f"Bearer {r.json()['token']}"}
        rid = client.post("/api/resumes", json={"title": "简历", "text": RESUME_TEXT}, headers=h).json()["id"]

        from app.ai import Diagnosis, Dimension, Issue, RewriteItem

        diag = Diagnosis(
            overall=70,
            dimensions=[Dimension(name="量化程度", score=5, comment="少")],
            issues=[Issue(excerpt="负责项目", problem="笼统", advice="写细节")],
            rewrites=[
                RewriteItem(original="负责项目", rewritten="主导XX系统上线"),
                RewriteItem(original="参与开发", rewritten="开发搜索接口，QPS +300%"),
            ],
        )
        monkey_target = "app.routers.analyses.diagnose_llm"
        # pytest fixture 里不能用 monkeypatch 参数？可以：这里改用手动打补丁并复原
        import app.routers.analyses as mod

        original = mod.diagnose_llm
        mod.diagnose_llm = lambda text: diag
        try:
            aid = client.post(f"/api/resumes/{rid}/analyze", headers=h).json()["analysis_id"]
        finally:
            mod.diagnose_llm = original
        sid = client.get(f"/api/analyses/{aid}", headers=h).json()["suggestions"][0]["id"]
        return h, sid

    return _make


def test_adopt_and_reject(client, suggestion_id):
    h, sid = suggestion_id()
    r = client.patch(f"/api/suggestions/{sid}", json={"status": "adopted"}, headers=h)
    assert r.status_code == 200
    assert r.json()["status"] == "adopted"
    # 可以改主意，再次流转
    r2 = client.patch(f"/api/suggestions/{sid}", json={"status": "rejected"}, headers=h)
    assert r2.json()["status"] == "rejected"


def test_invalid_status(client, suggestion_id):
    h, sid = suggestion_id()
    r = client.patch(f"/api/suggestions/{sid}", json={"status": "maybe"}, headers=h)
    assert r.status_code == 400


def test_suggestion_isolation(client, suggestion_id):
    """B 不能改 A 的建议状态（404）。"""
    h, sid = suggestion_id()
    r2 = client.post("/api/auth/register", json={"username": "bob", "password": "secret1"})
    h2 = {"Authorization": f"Bearer {r2.json()['token']}"}
    assert client.patch(f"/api/suggestions/{sid}", json={"status": "adopted"}, headers=h2).status_code == 404


def test_suggestion_requires_login(client, suggestion_id):
    _, sid = suggestion_id()
    assert client.patch(f"/api/suggestions/{sid}", json={"status": "adopted"}).status_code == 401
