# spec.md — AI 简历门诊（resume-clinic）

> 综合实训：从开发到上线与 CI/CD 全流程交付
> 方向：内容创作与媒体（AI 文案 / 助手类）
> 一句话定位：为求职季的大学生提供 AI 简历诊断与改写建议的轻量 Web 应用。

## 1. 需求

### 1.1 目标用户与核心痛点

目标用户是求职季的大学生（应届生、实习生）。他们写简历时常见问题：

- 不知道 HR 看重什么，内容空泛、缺乏量化（"负责xx"而非"将xx提升了30%"）
- 没有反馈渠道，改了多版也不知道问题在哪
- 网上模板千篇一律， AI 工具零散、没有沉淀版本对比

现有做法（找学长看、自己对照模板改）反馈慢、不系统。本项目提供：上传简历 → AI 逐条诊断打分 → 给出可采纳的改写建议 → 版本留痕对比，一站式闭环。

### 1.2 功能清单

| 序号 | 功能 | 类型 | 说明 |
|---|---|---|---|
| F1 | 注册 / 登录 | 核心功能 | JWT 登录态；用户只能访问自己的数据（数据隔离） |
| F2 | 简历管理 | 核心功能 | 上传 / 粘贴简历（支持 PDF 文本提取与纯文本粘贴），列表、详情、删除 |
| F3 | AI 诊断报告 | 核心功能 | 按维度打分（内容完整度、量化程度、关键词、表达），逐条给出问题与建议；超时 / 失败自动降级为规则引擎检查 |
| F4 | AI 逐条改写 | 亮点功能 | 按 STAR 法则改写工作 / 项目经历，改前改后对比，建议可采纳 / 放弃 |
| F5 | 健康检查 | 运维 | `GET /health` 返回服务与数据库状态 |

### 1.3 非功能需求

- **安全**：密码 bcrypt 哈希存储；JWT 过期时间有限；密钥只存服务器 `.env`，提供 `.env.example`；所有业务接口按 user_id 隔离
- **输入校验**：注册用户名 / 密码规则、简历文本长度上限、PDF 类型与大小校验（≤ 5MB）
- **错误处理**：统一错误响应格式；404 / 500 页面
- **日志**：uvicorn 访问日志 + 应用日志落盘 `logs/`
- **AI 兜底**：LLM 调用超时（30s）或返回不合规 JSON 时，降级为本地规则引擎（量化词检测、长度检查、关键词密度），报告标记 `source: rule_engine`

## 2. 技术栈

| 层 | 选型 |
|---|---|
| 前端 | 原生 HTML / CSS / JS（由 FastAPI 静态托管，无构建步骤） |
| 后端 | Python 3 + FastAPI + uvicorn（多 worker） |
| 数据库 | SQLite（磁盘文件，WAL 模式 + busy_timeout） |
| AI | DeepSeek / 智谱 API（HTTP 调用，Key 在 .env） |
| 部署 | 自有轻量云服务器：python3 直接运行 + systemd 守护；已有 nginx 加一个 location 反代 127.0.0.1:8000 提供 HTTPS |
| CI/CD | GitHub Actions：push / PR 自动 lint（ruff）+ 测试（pytest）；main 分支通过后 SSH 自动部署，失败阻断 |
| AI 编程工具 | WorkBuddy（Vibe Coding），过程记录见 AI_LOG.md |

## 3. 数据模型（SQLite）

```sql
-- 用户
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 简历
CREATE TABLE IF NOT EXISTS resumes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id),
    title      TEXT NOT NULL,
    raw_text   TEXT NOT NULL,          -- 提取 / 粘贴出的纯文本
    source     TEXT NOT NULL DEFAULT 'text',  -- text | pdf
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 诊断报告
CREATE TABLE IF NOT EXISTS analyses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    resume_id   INTEGER NOT NULL REFERENCES resumes(id),
    user_id     INTEGER NOT NULL REFERENCES users(id),
    score       INTEGER,               -- 0-100
    report_json TEXT,                  -- 各维度得分 + 问题清单（LLM 或规则引擎产出）
    source      TEXT NOT NULL,         -- llm | rule_engine
    status      TEXT NOT NULL DEFAULT 'pending',  -- pending | done | failed
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 改写建议
CREATE TABLE IF NOT EXISTS suggestions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id INTEGER NOT NULL REFERENCES analyses(id),
    user_id     INTEGER NOT NULL REFERENCES users(id),
    original    TEXT NOT NULL,         -- 原句
    rewritten   TEXT NOT NULL,         -- STAR 法则改写后
    status      TEXT NOT NULL DEFAULT 'pending',  -- pending | adopted | rejected
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
```

初始化（建表 + 种子数据）幂等：`CREATE TABLE IF NOT EXISTS`，种子数据先查后插；连接统一执行 `PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000`。

种子数据：演示账号 `demo / demo123`（含 1 份示例简历），供教师验收。

## 4. 接口契约

统一前缀 `/api`，除 auth 外均需 `Authorization: Bearer <JWT>`。统一错误响应：`{"detail": "..."}`。

| 方法 | 路径 | 说明 | 请求 | 成功响应 |
|---|---|---|---|---|
| POST | /api/auth/register | 注册 | `{username, password}` | `{token, username}` |
| POST | /api/auth/login | 登录 | `{username, password}` | `{token, username}` |
| GET | /api/resumes | 我的简历列表 | — | `{items: [...]}` |
| POST | /api/resumes | 新建简历（粘贴文本） | JSON `{title, text}` | `{id, title}` |
| POST | /api/resumes/upload | 上传简历（PDF） | multipart `file` + `title` | `{id, title}` |
| GET | /api/resumes/{id} | 简历详情 | — | `{id, title, raw_text, ...}` |
| DELETE | /api/resumes/{id} | 删除简历 | — | `{ok: true}` |
| POST | /api/resumes/{id}/analyze | 发起 AI 诊断 | — | `{analysis_id}` |
| GET | /api/analyses/{id} | 诊断报告详情 | — | `{score, report, suggestions: [...], source, status}` |
| PATCH | /api/suggestions/{id} | 采纳 / 放弃建议 | `{status: "adopted" \| "rejected"}` | `{id, status}` |
| GET | /health | 健康检查 | — | `{status: "ok", db: "ok"}`（HTTP 200） |

权限规则：所有带 id 的接口校验资源归属，非本人返回 404（不泄露存在性）。

校验规则：
- 用户名 3–20 位字母数字下划线；密码 ≥ 6 位
- 简历文本 50–10000 字符；PDF ≤ 5MB 且后缀 / Content-Type 为 pdf

## 5. 页面结构（原生 HTML，静态托管）

| 页面 | 文件 | 说明 |
|---|---|---|
| 登录 / 注册 | /static/index.html | 未登录入口 |
| 简历列表 | /static/resumes.html | 我的简历 + 新建入口 |
| 简历详情 / 发起诊断 | /static/resume.html | 文本预览 + 诊断按钮 |
| 诊断报告 | /static/report.html | 得分雷达/条形、问题清单、改写建议采纳/放弃、改前改后对比 |
| 404 / 500 | /static/404.html / 500.html | 统一错误页 |

前端用 fetch 调 API，token 存 localStorage。

## 6. 验收标准

- 公网 HTTPS 可访问，`/health` 返回 ok；演示账号可登录，重启服务后数据仍在
- 未登录访问业务接口返回 401；用户 A 无法访问用户 B 的任何资源
- AI 诊断正常产出报告；手动制造超时 / 假 Key 时降级为规则引擎且报告标记来源
- ≥ 3 条自动化测试通过并接入 CI；CI 失败时部署被阻断
- 主分支合并后自动部署，最新代码在线上生效
- 密钥不出现在仓库、前端与日志中

## 7. 可验证小任务（实施顺序）

| # | 任务 | 验收标准 |
|---|---|---|
| T1 | 项目骨架 | FastAPI 启动，/static 首页可访问，/health 返回 ok，.env.example 与 .gitignore 就绪 |
| T2 | 数据库与用户体系 | SQLite 建表 + WAL 生效；注册 / 登录发 JWT；错误密码返回 401；种子账号存在 |
| T3 | 简历管理 | 粘贴文本与 PDF 上传均能建简历（PDF 文本提取正确）；列表 / 详情 / 删除可用；仅本人可见 |
| T4 | AI 诊断（含兜底） | 正常 LLM 产出带维度分数的报告并入库；超时 / JSON 不合规时降级规则引擎，source=rule_engine；AI 返回 markdown 包裹 JSON 的解析问题被测试捕获并修复（AI_LOG 记录） |
| T5 | 改写建议与报告页 | 报告页展示分数与建议；建议可采纳 / 放弃并持久化；改前改后并排对比 |
| T6 | 自动化测试 | ≥ 3 条测试（文本解析单测、注册→上传→诊断接口流（mock LLM）、跨用户权限隔离测试）本地通过并接入 CI |
| T7 | CI/CD 部署 | GitHub Actions：PR / push 自动 lint + 测试；main 通过后 SSH 部署到自有云并 systemctl 重启；故意提交失败改动验证阻断，再修复恢复（截图） |
| T8 | 运维收尾 | 404/500 页面、应用日志落盘、错误响应统一；回滚演练一次（git revert + 重部署）；README 写明线上地址、本地启动与部署步骤 |

## 8. 风险与预案

| 风险 | 预案 |
|---|---|
| LLM 返回格式不稳定 | 强制 JSON 模式提示词 + 提取代码块 + pydantic 校验；失败降级规则引擎 |
| SQLite 多 worker 写冲突 | WAL + busy_timeout=5000；单实例部署不复制 DB 文件 |
| PDF 解析失败（扫描件） | pdfplumber 提取为空时明确报错提示改用粘贴文本 |
| 服务器证书 / 端口问题 | 用已有 nginx 反代；部署前先本地 uvicorn 冒烟再切流量 |
