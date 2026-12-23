#!/bin/sh
# Linux / macOS / WSL 启动。Windows 请用 scripts/start.ps1
set -e
cd "$(dirname "$0")/.."
if [ ! -f .env ]; then
  cp .env.example .env
  echo "已从 .env.example 生成 .env。没有模型 Key 时会进入 mock 模式。"
fi
docker compose up -d --build
echo "前端: http://127.0.0.1:8090"
echo "Java: http://127.0.0.1:8081/actuator/health"
echo "Agent: http://127.0.0.1:8000/health"
