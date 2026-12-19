"""LLM 诊断：OpenAI 兼容接口 + JSON 提取 + pydantic 校验。失败统一抛 AiError。"""
import re

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, LLM_TIMEOUT_SECONDS


class AiError(Exception):
    """LLM 调用失败 / 超时 / 返回不合规。上层捕获后降级规则引擎。"""


class Dimension(BaseModel):
    name: str
    score: int = Field(ge=0, le=10)
    comment: str


class Issue(BaseModel):
    excerpt: str
    problem: str
    advice: str


class RewriteItem(BaseModel):
    original: str
    rewritten: str


class Diagnosis(BaseModel):
    overall: int = Field(ge=0, le=100)
    dimensions: list[Dimension]
    issues: list[Issue]
    rewrites: list[RewriteItem] = []


SYSTEM_PROMPT = """你是资深 HR 与简历教练。阅读用户简历，只输出严格 JSON（不要任何解释文字、不要 markdown 代码块包裹），结构如下：
{"overall": 0到100的总分,
 "dimensions": [{"name": "内容完整度", "score": 0到10, "comment": "简短点评"}, {"name": "量化程度", ...}, {"name": "关键词与技能", ...}, {"name": "语言表达", ...}],
 "issues": [{"excerpt": "简历原文片段", "problem": "存在什么问题", "advice": "怎么改"}]（至少 3 条）,
 "rewrites": [{"original": "简历原句", "rewritten": "按 STAR 法则改写后的句子"}]（至少 2 条，挑最值得改的句子）}"""


def _extract_json(text: str) -> str:
    """从 LLM 返回文本中提取 JSON：
    先尝试 markdown 代码块（```json ... ```，LLM 最常见的"不听话"行为），
    再退化为首尾大括号截取。"""
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise AiError("LLM 返回内容中未找到 JSON")
    return text[start : end + 1]


def chat_once(prompt: str) -> str:
    """真实调用 LLM 做一次简单对话（/api/ai/test 联调用），不走诊断 JSON 流程。"""
    if not LLM_API_KEY:
        raise AiError("未配置 LLM_API_KEY")
    payload = {
        "model": LLM_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
    }
    try:
        resp = httpx.post(
            f"{LLM_BASE_URL.rstrip('/')}/chat/completions",
            json=payload,
            headers={"Authorization": f"Bearer {LLM_API_KEY}"},
            timeout=httpx.Timeout(LLM_TIMEOUT_SECONDS),
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]
    except (httpx.HTTPError, KeyError, IndexError, TypeError) as e:
        raise AiError(f"LLM 调用失败: {e}") from e


def diagnose_llm(resume_text: str) -> Diagnosis:
    if not LLM_API_KEY:
        raise AiError("未配置 LLM_API_KEY")
    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": resume_text[:8000]},
        ],
        "temperature": 0.3,
        "response_format": {"type": "json_object"},
    }
    try:
        resp = httpx.post(
            f"{LLM_BASE_URL.rstrip('/')}/chat/completions",
            json=payload,
            headers={"Authorization": f"Bearer {LLM_API_KEY}"},
            timeout=httpx.Timeout(LLM_TIMEOUT_SECONDS),
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
    except (httpx.HTTPError, KeyError, IndexError, TypeError) as e:
        raise AiError(f"LLM 调用失败: {e}") from e
    try:
        return Diagnosis.model_validate_json(_extract_json(content))
    except ValidationError as e:
        raise AiError(f"LLM 返回 JSON 不合规: {e}") from e
