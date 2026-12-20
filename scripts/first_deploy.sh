#!/usr/bin/env bash
# resume-clinic 首次部署脚本（在服务器上以 root 运行）
# 前提：代码已同步到 /opt/resume-clinic（见 README / 对话指引）
# 用法：bash scripts/first_deploy.sh
set -euo pipefail

APP_DIR=/opt/resume-clinic
SERVICE=resume-clinic

echo "==> 1/5 检查 Python 版本（需 >= 3.10）"
python3 -c 'import sys; assert sys.version_info >= (3, 10), "Python 版本过低: " + sys.version' \
  || { echo "请先安装 Python 3.10+（如 yum install python3.11 / apt install python3.11）"; exit 1; }

echo "==> 2/5 准备目录与虚拟环境"
mkdir -p "$APP_DIR/data" "$APP_DIR/logs" "$APP_DIR/uploads"
cd "$APP_DIR"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

echo "==> 3/5 准备 .env（已存在则跳过）"
if [ ! -f "$APP_DIR/.env" ]; then
  SECRET=$(.venv/bin/python -c "import secrets; print(secrets.token_hex(32))")
  sed "s|^JWT_SECRET=.*|JWT_SECRET=$SECRET|" .env.example > .env
  echo ">> 已自动生成 .env（JWT_SECRET 为服务器本地随机值，不经仓库/网络）"
  echo ">> 如需 AI 诊断，稍后编辑 $APP_DIR/.env 填入 LLM_API_KEY 并 systemctl restart $SERVICE"
else
  echo ">> .env 已存在，保持不动"
fi
chmod 600 "$APP_DIR/.env"

echo "==> 4/5 写入 systemd 服务"
cat > /etc/systemd/system/$SERVICE.service <<EOF
[Unit]
Description=resume-clinic (AI resume clinic)
After=network.target

[Service]
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 4
Restart=always
RestartSec=3
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable $SERVICE
systemctl restart $SERVICE

echo "==> 5/5 健康检查"
sleep 3
systemctl --no-pager -l status $SERVICE | head -n 5
curl -fsS http://127.0.0.1:8000/health && echo "  <== 服务健康，部署完成"
echo "下一步：在宝塔面板创建站点 $域名（resume.glowfeng.cn）并配置反向代理 -> http://127.0.0.1:8000"
