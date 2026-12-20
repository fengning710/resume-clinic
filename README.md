# resume-clinic — AI 简历门诊

为求职季的大学生提供 AI 简历诊断与改写建议的轻量 Web 应用：
上传简历 → AI 逐条诊断打分 → STAR 法则改写 → 改前改后对比 → 采纳建议沉淀最佳版本。

> 项目详情见 [spec.md](./spec.md)；AI 协作过程见 [AI_LOG.md](./AI_LOG.md)。

## 在线访问

| 项目 | 地址 / 信息 |
|---|---|
| 系统线上地址 | **https://resume.glowfeng.cn** |
| 健康检查 | `GET /health`（服务+数据库）、`GET /health/ai`（LLM 配置状态），均无需登录 |
| 演示账号 | `demo` / `demo123` |
| Git 仓库 | https://github.com/fengning710/resume-clinic |

## 技术栈

- 前端：原生 HTML / CSS / JS（FastAPI 静态托管，无构建步骤）
- 后端：Python 3.10+ / FastAPI / uvicorn（多 worker）
- 数据库：SQLite（WAL 模式，磁盘文件，重启数据不丢）
- AI：DeepSeek API（OpenAI 兼容接口），超时/失败自动降级本地规则引擎
- 部署：自有轻量云服务器（systemd 守护 + 宝塔 nginx 反代 + Let's Encrypt HTTPS）
- CI/CD：GitHub Actions（lint + 测试阻断，main 分支通过后 SSH 自动部署）

## 本地启动

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # Linux/macOS: .venv/bin/pip
cp .env.example .env                              # 本地默认值即可跑；AI 诊断需填 LLM_API_KEY
.venv/Scripts/uvicorn app.main:app --reload       # Linux/macOS: .venv/bin/uvicorn
```

访问 http://127.0.0.1:8000，测试：`.venv/Scripts/python -m pytest -q`

## 部署说明（CI/CD）

- 流程：`git push` → GitHub Actions（ruff + pytest，**失败阻断**）→ main 分支通过后 SSH 连接服务器 → rsync 同步代码（排除 `.env`/`data/`/`logs/`/`uploads/`/`.venv`）→ `systemctl restart resume-clinic` → 健康检查
- 服务器 Secrets（GitHub 仓库 Settings → Secrets）：`SERVER_HOST` / `SERVER_PORT` / `SERVER_USER` / `SERVER_SSH_KEY`（仅密钥登录，密码认证已禁用）
- 首次引导 / 幂等重部署脚本：`scripts/first_deploy.sh`（CI 部署时自动执行；venv、`.env` 的 JWT_SECRET 由服务器本地生成，不经仓库与网络）
- 回滚方式：`git revert <commit>` 后 push，流水线自动重新部署上一版本；或服务器上直接 `systemctl restart`
- HTTPS / 反向代理：宝塔面板管理（反代 → `127.0.0.1:8000`），CI 不触碰 nginx 配置
- 密钥管理：`LLM_API_KEY`、`JWT_SECRET` 只存在于服务器 `.env` 与 GitHub Secrets，不进仓库、不进前端

## 项目结构

```
app/        FastAPI 应用（main / config / db / auth / ai / rules / routers）
static/     原生前端页面（index / resumes / resume / report / app.js）
tests/      pytest（认证、简历管理、AI 诊断、建议、隔离、健康检查）
scripts/    first_deploy.sh 首次部署 / 幂等重部署
spec.md     需求、数据模型、接口契约、验收标准、任务清单
AI_LOG.md   Vibe Coding 过程记录（含 AI 翻车证据）
```

<!-- rollback drill marker: this commit will be reverted -->
