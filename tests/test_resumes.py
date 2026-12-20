"""T3 简历管理测试：创建 / 上传 PDF / 列表 / 详情 / 删除 / 数据隔离。"""
import pytest
from fpdf import FPDF

LONG_TEXT = (
    "Worked on the campus library management system for two years. "
    "Designed the database schema and implemented the search API. "
    "Improved query performance by 40 percent through caching and indexing. "
    "Led a team of three students and delivered the project on time."
)


@pytest.fixture()
def auth(client):
    def make(username="user1"):
        r = client.post("/api/auth/register", json={"username": username, "password": "secret1"})
        return {"Authorization": f"Bearer {r.json()['token']}"}

    return make


def _make_pdf(text: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=12)
    pdf.multi_cell(0, 8, text)
    return bytes(pdf.output())


def test_create_and_detail(client, auth):
    h = auth()
    r = client.post("/api/resumes", json={"title": "我的简历", "text": LONG_TEXT}, headers=h)
    assert r.status_code == 200
    rid = r.json()["id"]

    detail = client.get(f"/api/resumes/{rid}", headers=h)
    assert detail.status_code == 200
    assert detail.json()["title"] == "我的简历"
    assert detail.json()["source"] == "text"
    assert "40 percent" in detail.json()["raw_text"]


def test_list_only_mine(client, auth):
    h1 = auth("alice")
    h2 = auth("bob")
    client.post("/api/resumes", json={"title": "A 的简历", "text": LONG_TEXT}, headers=h1)
    client.post("/api/resumes", json={"title": "B 的简历", "text": LONG_TEXT}, headers=h2)

    items = client.get("/api/resumes", headers=h1).json()["items"]
    assert len(items) == 1
    assert items[0]["title"] == "A 的简历"


def test_create_validation(client, auth):
    h = auth()
    assert client.post("/api/resumes", json={"title": "", "text": LONG_TEXT}, headers=h).status_code == 400
    assert client.post("/api/resumes", json={"title": "短文", "text": "太短了"}, headers=h).status_code == 400


def test_pdf_upload_and_extract(client, auth):
    h = auth()
    pdf_bytes = _make_pdf(LONG_TEXT)
    r = client.post(
        "/api/resumes/upload",
        files={"file": ("resume.pdf", pdf_bytes, "application/pdf")},
        data={"title": "PDF 简历"},
        headers=h,
    )
    assert r.status_code == 200
    detail = client.get(f"/api/resumes/{r.json()['id']}", headers=h)
    assert detail.json()["source"] == "pdf"
    assert "40 percent" in detail.json()["raw_text"]


def test_pdf_upload_rejects_non_pdf(client, auth):
    h = auth()
    r = client.post(
        "/api/resumes/upload",
        files={"file": ("note.txt", b"hello", "text/plain")},
        data={"title": "不是 PDF"},
        headers=h,
    )
    assert r.status_code == 400


def test_pdf_oversize_rejected(client, auth, monkeypatch):
    from app import parsing

    monkeypatch.setattr(parsing, "MAX_PDF_BYTES", 100)
    h = auth()
    r = client.post(
        "/api/resumes/upload",
        files={"file": ("resume.pdf", _make_pdf(LONG_TEXT), "application/pdf")},
        data={"title": "超大 PDF"},
        headers=h,
    )
    assert r.status_code == 400


def test_data_isolation(client, auth):
    """跨用户访问一律 404：A 的简历 B 看不到也删不掉。"""
    h1 = auth("alice")
    h2 = auth("bob")
    rid = client.post("/api/resumes", json={"title": "A 的简历", "text": LONG_TEXT}, headers=h1).json()["id"]

    assert client.get(f"/api/resumes/{rid}", headers=h2).status_code == 404
    assert client.delete(f"/api/resumes/{rid}", headers=h2).status_code == 404
    # A 仍然能访问
    assert client.get(f"/api/resumes/{rid}", headers=h1).status_code == 200


def test_delete_then_404(client, auth):
    h = auth()
    rid = client.post("/api/resumes", json={"title": "待删", "text": LONG_TEXT}, headers=h).json()["id"]
    assert client.delete(f"/api/resumes/{rid}", headers=h).json()["ok"] is True
    assert client.get(f"/api/resumes/{rid}", headers=h).status_code == 404


def test_requires_login(client):
    assert client.get("/api/resumes").status_code == 401
    assert client.post("/api/resumes", json={"title": "x", "text": LONG_TEXT}).status_code == 401


def test_delete_resume_with_analyses(client):
    """复现线上 bug：简历一旦做过 AI 诊断，删除接口就 500（外键约束）。"""
    r = client.post("/api/auth/register", json={"username": "frank", "password": "secret1"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    rid = client.post("/api/resumes", json={"title": "有诊断的简历", "text": LONG_TEXT}, headers=h).json()["id"]

    from app.ai import Diagnosis, Dimension, Issue

    diag = Diagnosis(
        overall=60,
        dimensions=[Dimension(name="量化程度", score=5, comment="少")],
        issues=[Issue(excerpt="x", problem="y", advice="z")],
        rewrites=[],
    )
    import app.routers.analyses as mod
    original = mod.diagnose_llm
    mod.diagnose_llm = lambda text: diag
    try:
        aid = client.post(f"/api/resumes/{rid}/analyze", headers=h).json()["analysis_id"]
    finally:
        mod.diagnose_llm = original

    resp = client.delete(f"/api/resumes/{rid}", headers=h)
    assert resp.status_code == 200, f"删除失败: {resp.status_code} {resp.text}"
    assert client.get(f"/api/resumes/{rid}", headers=h).status_code == 404
    assert client.get(f"/api/analyses/{aid}", headers=h).status_code == 404


def test_docx_upload_and_extract(client):
    """Word 文档（docx）上传：python-docx 现场生成 → 提取正文。"""
    import io as _io

    from docx import Document as _Doc

    r = client.post("/api/auth/register", json={"username": "wordy", "password": "secret1"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}

    d = _Doc()
    d.add_paragraph(LONG_TEXT)
    buf = _io.BytesIO()
    d.save(buf)

    resp = client.post(
        "/api/resumes/upload",
        files={"file": ("resume.docx", buf.getvalue(),
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"title": "Word 简历"},
        headers=h,
    )
    assert resp.status_code == 200, resp.text
    detail = client.get(f"/api/resumes/{resp.json()['id']}", headers=h)
    assert detail.json()["source"] == "docx"
    assert "40 percent" in detail.json()["raw_text"]


def test_doc_legacy_rejected_with_hint(client):
    """老格式 .doc 明确拒绝并引导另存为。"""
    r = client.post("/api/auth/register", json={"username": "oldschool", "password": "secret1"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    resp = client.post(
        "/api/resumes/upload",
        files={"file": ("old.doc", b"fake-binary-doc", "application/msword")},
        data={"title": "老格式"},
        headers=h,
    )
    assert resp.status_code == 400
    assert "另存为" in resp.json()["detail"]


def test_list_includes_analysis_stats(client, monkeypatch):
    """列表接口带出最近诊断分数与已采纳数（前端统计卡数据源）。"""
    r = client.post("/api/auth/register", json={"username": "statty", "password": "secret1"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    rid = client.post("/api/resumes", json={"title": "统计简历", "text": LONG_TEXT}, headers=h).json()["id"]

    from app.ai import Diagnosis, Dimension, Issue, RewriteItem

    diag = Diagnosis(
        overall=66,
        dimensions=[Dimension(name="量化程度", score=5, comment="少")],
        issues=[Issue(excerpt="x", problem="y", advice="z")],
        rewrites=[RewriteItem(original="a", rewritten="b")],
    )
    import app.routers.analyses as mod
    original = mod.diagnose_llm
    mod.diagnose_llm = lambda text: diag
    try:
        client.post(f"/api/resumes/{rid}/analyze", headers=h)
    finally:
        mod.diagnose_llm = original

    items = client.get("/api/resumes", headers=h).json()["items"]
    assert items[0]["score"] == 66
    assert items[0]["analyzed_at"]
