"""注册 / 登录 / 当前用户接口。"""
import re

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.auth import create_token, get_current_user, hash_password, verify_password
from app.db import get_connection

router = APIRouter(prefix="/api/auth", tags=["auth"])

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")


class AuthRequest(BaseModel):
    username: str
    password: str


def _validate(username: str, password: str) -> None:
    if not USERNAME_RE.fullmatch(username):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "用户名须为 3–20 位字母、数字或下划线",
        )
    if len(password) < 6:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "密码长度至少 6 位")


@router.post("/register")
def register(body: AuthRequest):
    username = body.username.strip()
    _validate(username, body.password)
    conn = get_connection()
    try:
        exists = conn.execute(
            "SELECT id FROM users WHERE username = ?", (username,)
        ).fetchone()
        if exists:
            raise HTTPException(status.HTTP_409_CONFLICT, "用户名已被占用")
        cur = conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (username, hash_password(body.password)),
        )
        conn.commit()
        user_id = cur.lastrowid
    finally:
        conn.close()
    return {"token": create_token(user_id, username), "username": username}


@router.post("/login")
def login(body: AuthRequest):
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?",
            (body.username.strip(),),
        ).fetchone()
    finally:
        conn.close()
    if row is None or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "用户名或密码错误")
    return {"token": create_token(row["id"], row["username"]), "username": row["username"]}


@router.get("/me")
def me(user=Depends(get_current_user)):
    return {"id": user["id"], "username": user["username"]}
