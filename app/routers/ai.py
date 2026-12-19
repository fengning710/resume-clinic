"""AI 联调接口：真实调用一次 LLM，验证密钥与网络连通性。

注意：这个接口会消耗真实 LLM 额度，所以要求登录后才能用，
不要设成公开接口（公开 = 任何人都能烧你的 DeepSeek 余额）。"""
import time

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.ai import AiError, chat_once
from app.auth import get_current_user
from app.config import LLM_MODEL

router = APIRouter(prefix="/api/ai", tags=["ai"])

DEFAULT_PING_PROMPT = "你好，请用不超过 20 个字回复确认你能正常工作。"


class AiTestRequest(BaseModel):
    prompt: str = DEFAULT_PING_PROMPT


@router.post("/test")
def ai_test(body: AiTestRequest, user=Depends(get_current_user)):
    start = time.monotonic()
    try:
        reply = chat_once(body.prompt)
        return {
            "ok": True,
            "reply": reply,
            "error": None,
            "model": LLM_MODEL,
            "latency_ms": int((time.monotonic() - start) * 1000),
        }
    except AiError as e:
        return {
            "ok": False,
            "reply": None,
            "error": str(e),
            "model": LLM_MODEL,
            "latency_ms": int((time.monotonic() - start) * 1000),
        }
