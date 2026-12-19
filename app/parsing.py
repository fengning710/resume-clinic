"""简历文本提取：PDF → 纯文本（pdfplumber），含大小与内容校验。"""
import io

import pdfplumber
from fastapi import HTTPException, status

from app.config import MAX_PDF_BYTES


def extract_pdf_text(data: bytes) -> str:
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "PDF 文件过大（最大 5MB）")
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    except Exception:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "PDF 解析失败，请确认文件未损坏")
    text = text.strip()
    if not text:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "PDF 中未提取到文本（可能是扫描图片版），请改用粘贴文本",
        )
    return text
