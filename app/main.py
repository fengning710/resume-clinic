"""FastAPI 入口：静态托管 + /health。业务路由随 T2 起逐个接入。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import STATIC_DIR
from app.db import check_db, init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="resume-clinic", lifespan=lifespan)


@app.get("/health")
def health():
    db_status = check_db()
    status = "ok" if db_status == "ok" else "degraded"
    return {"status": status, "db": db_status}


@app.get("/")
def index():
    return RedirectResponse(url="/static/index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
