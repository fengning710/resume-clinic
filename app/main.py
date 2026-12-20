"""FastAPI 入口：静态托管 + /health + 统一错误页 + 访问日志。"""
import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import LLM_API_KEY, LLM_MODEL, LOG_DIR, STATIC_DIR
from app.db import check_db, init_db
from app.routers import ai as ai_router
from app.routers import analyses as analyses_router
from app.routers import auth as auth_router
from app.routers import resumes as resumes_router
from app.routers import suggestions as suggestions_router


def _setup_logging():
    """应用日志落盘 logs/app.log（追加模式，多 worker 各自追加）。"""
    os.makedirs(LOG_DIR, exist_ok=True)
    logger = logging.getLogger("app")
    if not logger.handlers:
        handler = logging.FileHandler(os.path.join(LOG_DIR, "app.log"), encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    _setup_logging()
    init_db()
    yield


app = FastAPI(title="resume-clinic", lifespan=lifespan)


@app.middleware("http")
async def access_log(request: Request, call_next):
    start = time.monotonic()
    try:
        response = await call_next(request)
    except Exception:
        logging.getLogger("app").exception("500 %s %s", request.method, request.url.path)
        raise
    logging.getLogger("app").info(
        "%s %s -> %s (%.0fms)",
        request.method, request.url.path, response.status_code,
        (time.monotonic() - start) * 1000,
    )
    return response


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    """API 返回 JSON；页面请求返回 404 / 500 错误页。"""
    is_api = request.url.path.startswith("/api")
    if is_api or not (404 <= exc.status_code):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    page = "404.html" if exc.status_code == 404 else "500.html"
    return FileResponse(os.path.join(STATIC_DIR, page), status_code=exc.status_code)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    if request.url.path.startswith("/api"):
        return JSONResponse({"detail": "服务器内部错误"}, status_code=500)
    return FileResponse(os.path.join(STATIC_DIR, "500.html"), status_code=500)
app.include_router(auth_router.router)
app.include_router(resumes_router.router)
app.include_router(analyses_router.router)
app.include_router(ai_router.router)
app.include_router(suggestions_router.router)


@app.get("/health")
def health():
    db_status = check_db()
    status_ = "ok" if db_status == "ok" else "degraded"
    return {"status": status_, "db": db_status}


@app.get("/health/ai")
def health_ai():
    """AI 服务健康检查（公开，无需登录）：仅检查配置，不打真实 LLM 请求。"""
    configured = bool(LLM_API_KEY)
    return {
        "status": "ok" if configured else "degraded",
        "llm_configured": configured,
        "model": LLM_MODEL if configured else None,
    }


@app.get("/")
def index():
    return RedirectResponse(url="/static/index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
