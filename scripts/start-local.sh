#!/bin/sh
# 无 Docker 时的本机启动，供开发环境使用。Windows 日常请用 start.ps1。
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [ ! -f .env ]; then
  cp .env.example .env
fi
set -a
. ./.env
set +a
export DATA_DIR="${DATA_DIR:-$ROOT/data}"
# .env 里的 ./data 是相对路径，Java 和 Python 的工作目录不同，统一转成仓库根目录下的绝对路径
case "$DATA_DIR" in
  /*) ;;
  *) DATA_DIR="$ROOT/${DATA_DIR#./}" ;;
esac
export CHECKPOINT_PATH="$DATA_DIR/checkpoints.sqlite"
export EVENT_PATH="$DATA_DIR/events.sqlite"
export REPO_STORE="$DATA_DIR/repos"
export JAVA_BASE_URL="${JAVA_BASE_URL:-http://127.0.0.1:8081}"
export AGENT_BASE_URL="${AGENT_BASE_URL:-http://127.0.0.1:8000}"
mkdir -p "$DATA_DIR" logs

if [ ! -x agent/.venv/bin/python ]; then
  python3 -m venv agent/.venv
  agent/.venv/bin/pip install -r agent/requirements.txt
fi

# Agent
if ! curl -sf http://127.0.0.1:8000/health >/dev/null; then
  (cd agent && nohup .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 > "$ROOT/logs/agent.log" 2>&1 &)
fi

# Java
if ! curl -sf http://127.0.0.1:8081/actuator/health >/dev/null; then
  (cd java && mvn -q -DskipTests package)
  nohup java -Xms96m -Xmx320m -jar java/mianma-server/target/mianma-server-0.1.0.jar > "$ROOT/logs/java.log" 2>&1 &
fi

# Frontend preview
if ! curl -sf http://127.0.0.1:8090 >/dev/null; then
  (cd frontend && npm install && npm run build && nohup npm run preview > "$ROOT/logs/frontend.log" 2>&1 &)
fi

echo "前端: http://127.0.0.1:8090"
echo "Java: http://127.0.0.1:8081/actuator/health"
echo "Agent: http://127.0.0.1:8000/health"
