"""简历管理接口：全部按 user_id 隔离，越权一律 404（不泄露存在性）。"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel

from app.auth import get_current_user
from app.db import get_connection
from app.parsing import extract_docx_text, extract_pdf_text

router = APIRouter(prefix="/api/resumes", tags=["resumes"])

MIN_TEXT, MAX_TEXT = 50, 10000


class ResumeCreate(BaseModel):
    title: str
    text: str


def _validate(title: str, text: str) -> str:
    title = title.strip()
    text = text.strip()
    if not 1 <= len(title) <= 60:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "标题长度须为 1–60 字")
    if not MIN_TEXT <= len(text) <= MAX_TEXT:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"简历正文长度须为 {MIN_TEXT}–{MAX_TEXT} 字",
        )
    return text


@router.post("")
def create_resume(body: ResumeCreate, user=Depends(get_current_user)):
    text = _validate(body.title, body.text)
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO resumes (user_id, title, raw_text, source) VALUES (?, ?, ?, 'text')",
            (user["id"], body.title.strip(), text),
        )
        conn.commit()
        resume_id = cur.lastrowid
    finally:
        conn.close()
    return {"id": resume_id, "title": body.title.strip()}


@router.post("/upload")
async def upload_resume(
    file: UploadFile = File(...),
    title: str = Form(...),
    user=Depends(get_current_user),
):
    filename = (file.filename or "").lower()
    if filename.endswith(".pdf"):
        source = "pdf"
    elif filename.endswith(".docx"):
        source = "docx"
    else:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "仅支持 PDF 或 DOCX 文件（.doc 请先另存为 .docx / PDF）",
        )
    data = await file.read()
    if source == "pdf":
        text = _validate(title, extract_pdf_text(data))
    else:
        text = _validate(title, extract_docx_text(data))
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO resumes (user_id, title, raw_text, source) VALUES (?, ?, ?, ?)",
            (user["id"], title.strip(), text, source),
        )
        conn.commit()
        resume_id = cur.lastrowid
    finally:
        conn.close()
    return {"id": resume_id, "title": title.strip()}


@router.get("")
def list_resumes(user=Depends(get_current_user)):
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT r.id, r.title, r.source, LENGTH(r.raw_text) AS text_len, r.created_at,
                      (SELECT a.score FROM analyses a
                        WHERE a.resume_id = r.id AND a.user_id = r.user_id
                        ORDER BY a.id DESC LIMIT 1) AS score,
                      (SELECT a.created_at FROM analyses a
                        WHERE a.resume_id = r.id AND a.user_id = r.user_id
                        ORDER BY a.id DESC LIMIT 1) AS analyzed_at,
                      (SELECT COUNT(*) FROM suggestions s
                        JOIN analyses a2 ON s.analysis_id = a2.id
                        WHERE a2.resume_id = r.id AND a2.user_id = r.user_id
                          AND s.status = 'adopted') AS adopted
               FROM resumes r
               WHERE r.user_id = ?
               ORDER BY r.id DESC""",
            (user["id"],),
        ).fetchall()
    finally:
        conn.close()
    return {"items": [dict(r) for r in rows]}


def _get_owned(resume_id: int, user_id: int):
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, title FROM resumes WHERE id = ? AND user_id = ?",
            (resume_id, user_id),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "简历不存在")
    return row


@router.get("/{resume_id}")
def resume_detail(resume_id: int, user=Depends(get_current_user)):
    _get_owned(resume_id, user["id"])
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT id, title, raw_text, source, created_at
               FROM resumes WHERE id = ? AND user_id = ?""",
            (resume_id, user["id"]),
        ).fetchone()
    finally:
        conn.close()
    return dict(row)


@router.delete("/{resume_id}")
def delete_resume(resume_id: int, user=Depends(get_current_user)):
    _get_owned(resume_id, user["id"])
    conn = get_connection()
    try:
        # 级联清理：suggestions -> analyses -> resumes（foreign_keys=ON，顺序不能反）
        conn.execute(
            """DELETE FROM suggestions
               WHERE analysis_id IN (SELECT id FROM analyses WHERE resume_id = ? AND user_id = ?)""",
            (resume_id, user["id"]),
        )
        conn.execute(
            "DELETE FROM analyses WHERE resume_id = ? AND user_id = ?",
            (resume_id, user["id"]),
        )
        conn.execute(
            "DELETE FROM resumes WHERE id = ? AND user_id = ?",
            (resume_id, user["id"]),
        )
        conn.commit()
    finally:
        conn.close()
    return {"ok": True}
