"""应用配置：从 .env 读取，全部有默认值保证本地开箱即用。"""
import os

from dotenv import load_dotenv

# 项目根目录（code/）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

load_dotenv(os.path.join(BASE_DIR, ".env"))

JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = int(os.getenv("JWT_EXPIRE_HOURS", "72"))

DB_PATH = os.path.join(BASE_DIR, os.getenv("DB_PATH", "data/resume_clinic.db"))

LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat")
LLM_TIMEOUT_SECONDS = int(os.getenv("LLM_TIMEOUT_SECONDS", "30"))

STATIC_DIR = os.path.join(BASE_DIR, "static")
LOG_DIR = os.path.join(BASE_DIR, os.getenv("LOG_DIR", "logs"))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")

MAX_PDF_BYTES = 5 * 1024 * 1024  # 5MB
