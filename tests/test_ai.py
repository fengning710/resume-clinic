"""T4 AI 诊断测试：LLM 正常产出 / 翻车降级 / 报告查询 / 数据隔离 / 公开健康检查。"""
import pytest

from app.ai import AiError, Diagnosis, _extract_json

GOOD_JSON = """{
  "overall": 72,
  "dimensions": [
    {"name": "内容完整度", "score": 7, "comment": "结构完整"},
    {"name": "量化程度", "score": 8, "comment": "有百分比数据"},
    {"name": "关键词与技能", "score": 6, "comment": "动词偏少"},
    {"name": "语言表达", "score": 7, "comment": "表达清晰"}
  ],
  "issues": [
    {"excerpt": "负责项目", "problem": "太笼统", "advice": "写清项目背景与规模"},
    {"excerpt": "参与开发", "problem": "无量化", "advice": "补充数据"},
    {"excerpt": "学习能力强", "problem": "自评", "advice": "用事实代替"}
  ],
  "rewrites": [
    {"original": "负责项目", "rewritten": "主导XX系统（服务2000人），2个月内上线"},
    {"original": "参与开发", "rewritten": "开发搜索接口，QPS从100提升到400"}
  ]
}"""

RESUME_TEXT = (
    "Worked on the campus library management system for two years. "
    "Designed the database schema and implemented the search API. "
    "Improved query performance by 40 percent through caching and indexing. "
    "Led a team of three students and delivered the project on time."
)


@pytest.fixture()
def pair(client):
    """注册两个用户，返回 (alice_headers, bob_headers)，alice 有一份简历。"""

    def reg(name):
        r = client.post("/api/auth/register", json={"username": name, "password": "secret1"})
        return {"Authorization": f"Bearer {r.json()['token']}"}

    h1, h2 = reg("alice"), reg("bob")
    rid = client.post("/api/resumes", json={"title": "A 的简历", "text": RESUME_TEXT}, headers=h1).json()["id"]
    return h1, h2, rid


# ---------- 单元：JSON 提取（AI 翻车高发区） ----------

def test_extract_json_from_markdown_block():
    """翻车场景：LLM 无视指令把 JSON 包进 markdown 代码块。
    最初的 json.loads 直接解析会抛异常——本测试就是当年的「翻车证据」。"""
    wrapped = f"好的，以下是诊断结果：\n```json\n{GOOD_JSON}\n```\n希望对你有帮助！"
    assert Diagnosis.model_validate_json(_extract_json(wrapped)).overall == 72


def test_extract_json_with_surrounding_prose():
    noisy = f"分析如下：\n{GOOD_JSON}\n以上。"
    assert Diagnosis.model_validate_json(_extract_json(noisy)).overall == 72


def test_extract_json_raises_without_json():
    with pytest.raises(AiError):
        _extract_json("抱歉，我无法完成这个任务。")


# ---------- 接口：mock LLM ----------

def _mock_llm():
    def fake_llm(text):
        return Diagnosis.model_validate_json(GOOD_JSON)

    return fake_llm


def test_analyze_with_llm(client, pair, monkeypatch):
    h1, _, rid = pair
    monkeypatch.setattr("app.routers.analyses.diagnose_llm", _mock_llm())

    r = client.post(f"/api/resumes/{rid}/analyze", headers=h1)
    assert r.status_code == 200
    assert r.json()["source"] == "llm"

    detail = client.get(f"/api/analyses/{r.json()['analysis_id']}", headers=h1)
    assert detail.status_code == 200
    body = detail.json()
    assert body["score"] == 72
    assert body["status"] == "done"
    assert len(body["report"]["dimensions"]) == 4
    assert len(body["suggestions"]) == 2  # rewrites 已落 suggestions 表


def test_analyze_fallback_to_rule_engine(client, pair, monkeypatch):
    """LLM 超时 / 假 Key / JSON 不合规 → 降级规则引擎，报告仍可用（加分项兜底）。"""
    h1, _, rid = pair

    def broken_llm(text):
        raise AiError("LLM 调用超时")

    monkeypatch.setattr("app.routers.analyses.diagnose_llm", broken_llm)
    r = client.post(f"/api/resumes/{rid}/analyze", headers=h1)
    assert r.status_code == 200
    assert r.json()["source"] == "rule_engine"

    body = client.get(f"/api/analyses/{r.json()['analysis_id']}", headers=h1).json()
    assert body["status"] == "done"
    assert 0 <= body["score"] <= 100
    assert len(body["report"]["dimensions"]) == 4
    assert len(body["report"]["issues"]) >= 1


def test_analysis_isolation(client, pair):
    """A 的诊断报告 B 查不到（404）。"""
    h1, h2, rid = pair
    aid = client.post(f"/api/resumes/{rid}/analyze", headers=h1).json()["analysis_id"]
    assert client.get(f"/api/analyses/{aid}", headers=h2).status_code == 404


def test_analyze_requires_login_and_ownership(client, pair):
    h1, _, rid = pair
    assert client.post(f"/api/resumes/{rid}/analyze").status_code == 401
    h2 = client.post("/api/auth/register", json={"username": "carol", "password": "secret1"}).json()["token"]
    r = client.post(
        f"/api/resumes/{rid}/analyze",
        headers={"Authorization": f"Bearer {h2}"},
    )
    assert r.status_code == 404  # 不是自己的简历 → 404


def test_health_ai_public(client):
    r = client.get("/health/ai")
    assert r.status_code == 200  # 无需登录
    body = r.json()
    assert body["status"] in ("ok", "degraded")
    assert isinstance(body["llm_configured"], bool)


# ---------- /api/ai/test：真实 LLM 联调接口 ----------

def test_ai_test_requires_login(client):
    """真实调用会消耗 LLM 额度，必须登录；匿名访问直接 401。"""
    r = client.post("/api/ai/test", json={"prompt": "ping"})
    assert r.status_code == 401


def test_ai_test_mocked_success(client, monkeypatch):
    def fake_chat(prompt):
        assert "ping" in prompt
        return "pong"

    monkeypatch.setattr("app.routers.ai.chat_once", fake_chat)
    h = {"Authorization": "Bearer " + client.post(
        "/api/auth/register", json={"username": "dave", "password": "secret1"}
    ).json()["token"]}
    r = client.post("/api/ai/test", json={"prompt": "ping"}, headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["reply"] == "pong"
    assert body["error"] is None
    assert isinstance(body["latency_ms"], int)


def test_ai_test_mocked_failure(client, monkeypatch):
    def broken(prompt):
        raise AiError("LLM 调用失败: connect timeout")

    monkeypatch.setattr("app.routers.ai.chat_once", broken)
    h = {"Authorization": "Bearer " + client.post(
        "/api/auth/register", json={"username": "erin", "password": "secret1"}
    ).json()["token"]}
    r = client.post("/api/ai/test", json={"prompt": "ping"}, headers=h)
    body = r.json()
    assert body["ok"] is False
    assert "timeout" in body["error"]
