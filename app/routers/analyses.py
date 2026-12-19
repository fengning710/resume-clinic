"""诊断接口：发起分析（LLM 优先，失败降级规则引擎）+ 报告查询。均按 user_id 隔离。"""
import json

from fastapi import APIRouter, Depends, HTTPException, status

from app.ai import AiError, diagnose_llm
from app.auth import get_current_user
from app.db import get_connection
from app.rules import rule_diagnose

router = APIRouter(prefix="/api", tags=["analyses"])


@router.post("/resumes/{resume_id}/analyze")
def analyze(resume_id: int, user=Depends(get_current_user)):
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT raw_text FROM resumes WHERE id = ? AND user_id = ?",
            (resume_id, user["id"]),
        ).fetchone()
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "简历不存在")
        text = row["raw_text"]

        source = "llm"
        try:
            diag = diagnose_llm(text)
        except AiError:
            # 兜底：LLM 超时 / 失败 / JSON 不合规 → 本地规则引擎，报告标记来源
            diag = rule_diagnose(text)
            source = "rule_engine"

        cur = conn.execute(
            """INSERT INTO analyses (resume_id, user_id, score, report_json, source, status)
               VALUES (?, ?, ?, ?, ?, 'done')""",
            (resume_id, user["id"], diag.overall, diag.model_dump_json(), source),
        )
        analysis_id = cur.lastrowid
        for item in diag.rewrites:
            conn.execute(
                "INSERT INTO suggestions (analysis_id, user_id, original, rewritten) VALUES (?, ?, ?, ?)",
                (analysis_id, user["id"], item.original, item.rewritten),
            )
        conn.commit()
    finally:
        conn.close()
    return {"analysis_id": analysis_id, "source": source}


@router.get("/analyses/{analysis_id}")
def get_analysis(analysis_id: int, user=Depends(get_current_user)):
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT id, resume_id, score, report_json, source, status, created_at
               FROM analyses WHERE id = ? AND user_id = ?""",
            (analysis_id, user["id"]),
        ).fetchone()
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "诊断报告不存在")
        suggestions = conn.execute(
            "SELECT id, original, rewritten, status FROM suggestions WHERE analysis_id = ? ORDER BY id",
            (analysis_id,),
        ).fetchall()
    finally:
        conn.close()
    return {
        "id": row["id"],
        "resume_id": row["resume_id"],
        "score": row["score"],
        "report": json.loads(row["report_json"]),
        "source": row["source"],
        "status": row["status"],
        "created_at": row["created_at"],
        "suggestions": [dict(s) for s in suggestions],
    }
