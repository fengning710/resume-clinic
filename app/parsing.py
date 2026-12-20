"""简历文本提取：PDF（pdfplumber）与 DOCX（python-docx）→ 纯文本，含校验。"""
import io

import pdfplumber
from docx import Document as DocxDocument
from fastapi import HTTPException, status

from app.config import MAX_PDF_BYTES


def _size_check(data: bytes) -> None:
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "文件过大（最大 5MB）")


def extract_pdf_text(data: bytes) -> str:
    _size_check(data)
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


def extract_docx_text(data: bytes) -> str:
    """DOCX：正文段落 + 表格单元格，按文档顺序拼成纯文本。"""
    _size_check(data)
    try:
        d = DocxDocument(io.BytesIO(data))
        parts = [p.text for p in d.paragraphs if p.text.strip()]
        for table in d.tables:
            for row in table.rows:
                for cell in row.cells:
                    t = cell.text.strip()
                    if t:
                        parts.append(t)
        text = "\n".join(parts).strip()
    except Exception:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "DOCX 解析失败，请确认文件未损坏")
    if not text:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "DOCX 中未提取到文本，请确认不是空文档，或改用粘贴文本",
        )
    return text
