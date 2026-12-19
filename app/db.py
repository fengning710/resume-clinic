"""SQLite 连接与初始化：WAL + busy_timeout，建表与种子数据幂等。"""
import os
import sqlite3

from app.config import DB_PATH

# 多 worker 场景：所有连接统一开 WAL + busy_timeout，避免 database locked
PRAGMAS = (
    "PRAGMA journal_mode=WAL;",
    "PRAGMA busy_timeout=5000;",
    "PRAGMA foreign_keys=ON;",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS resumes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id),
    title      TEXT NOT NULL,
    raw_text   TEXT NOT NULL,
    source     TEXT NOT NULL DEFAULT 'text',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS analyses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    resume_id   INTEGER NOT NULL REFERENCES resumes(id),
    user_id     INTEGER NOT NULL REFERENCES users(id),
    score       INTEGER,
    report_json TEXT,
    source      TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending',
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS suggestions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id INTEGER NOT NULL REFERENCES analyses(id),
    user_id     INTEGER NOT NULL REFERENCES users(id),
    original    TEXT NOT NULL,
    rewritten   TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending',
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    for pragma in PRAGMAS:
        conn.execute(pragma)
    return conn


def init_db(db_path: str | None = None) -> None:
    """幂等建表 + 种子数据（先查后插），多 worker 并发启动安全。"""
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA)
        _seed_demo_user(conn)
        conn.commit()
    finally:
        conn.close()


def _seed_demo_user(conn: sqlite3.Connection) -> None:
    """演示账号 demo / demo123（懒创建，密码哈希在 auth 模块就绪后注入）。"""
    row = conn.execute("SELECT id FROM users WHERE username = 'demo'").fetchone()
    if row is not None:
        return
    try:
        from app.auth import hash_password

        conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            ("demo", hash_password("demo123")),
        )
    except ImportError:
        # T2 之前 auth 模块尚不存在，跳过种子账号（不阻塞骨架启动）
        pass


def check_db() -> str:
    """健康检查用：能连通并读到 users 表返回 ok，否则返回 error。"""
    try:
        conn = get_connection()
        try:
            conn.execute("SELECT 1 FROM users LIMIT 1").fetchone()
        finally:
            conn.close()
        return "ok"
    except Exception:
        return "error"
