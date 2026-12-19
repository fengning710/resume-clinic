"""改写建议状态：采纳 / 放弃。按 user_id 隔离，越权 404。"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.auth import get_current_user
from app.db import get_connection

router = APIRouter(prefix="/api/suggestions", tags=["suggestions"])

ALLOWED_STATUS = {"adopted", "rejected"}


class SuggestionUpdate(BaseModel):
    status: str


@router.patch("/{suggestion_id}")
def update_suggestion(suggestion_id: int, body: SuggestionUpdate, user=Depends(get_current_user)):
    if body.status not in ALLOWED_STATUS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "status 只能是 adopted 或 rejected")
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id FROM suggestions WHERE id = ? AND user_id = ?",
            (suggestion_id, user["id"]),
        ).fetchone()
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "建议不存在")
        conn.execute(
            "UPDATE suggestions SET status = ? WHERE id = ? AND user_id = ?",
            (body.status, suggestion_id, user["id"]),
        )
        conn.commit()
    finally:
        conn.close()
    return {"id": suggestion_id, "status": body.status}
