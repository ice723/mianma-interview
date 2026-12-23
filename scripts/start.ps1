# Windows Docker Desktop / WSL2 启动脚本。在仓库根目录执行：
#   powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path .env)) {
  Copy-Item .env.example .env
  Write-Host "已从 .env.example 生成 .env。没有模型 Key 时会进入 mock 模式。"
}
docker compose up -d --build
Write-Host "前端: http://127.0.0.1:8090"
Write-Host "Java: http://127.0.0.1:8081/actuator/health"
Write-Host "Agent: http://127.0.0.1:8000/health"
Write-Host "请确认 Docker Desktop 已启动，并使用 Linux 容器。"
