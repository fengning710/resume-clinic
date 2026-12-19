"""FastAPI 入口：静态托管 + /health。业务路由随 T2 起逐个接入。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import LLM_API_KEY, LLM_MODEL, STATIC_DIR
from app.db import check_db, init_db
from app.routers import ai as ai_router
from app.routers import analyses as analyses_router
from app.routers import auth as auth_router
from app.routers import resumes as resumes_router
from app.routers import suggestions as suggestions_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="resume-clinic", lifespan=lifespan)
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
