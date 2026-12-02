# 启动工作区内的 CreatorHub 源码版服务（后台常驻，不依赖 agent 会话）。
# 用法：双击同目录 start-creatorhub.cmd，或桌面快捷方式「CreatorHub 启动」。
param([switch]$NoPause)
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..\..')).Path
$Hub = Join-Path $Root 'creatorhub'
$Py = Join-Path $Hub '.venv\Scripts\python.exe'
$Url = 'http://127.0.0.1:8000'

function Finish([int]$code) { if (-not $NoPause) { Write-Host ''; Read-Host '按回车关闭此窗口' | Out-Null }; exit $code }

if (-not (Test-Path $Py)) { Write-Host "未找到 $Py，请先按 references/setup.md 安装 CreatorHub。" -ForegroundColor Red; Finish 1 }

# 已在运行就不重复启动
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
  try { $null = Invoke-RestMethod "$Url/health" -TimeoutSec 5; Write-Host "CreatorHub 已在运行：$Url" -ForegroundColor Green }
  catch { Write-Host '端口 8000 已被其它程序占用，且不是可用的 CreatorHub，请先排查。' -ForegroundColor Yellow }
  Finish 0
}

# 与 env.sh 一致：浏览器内核、缓存都指向工作区内
$env:SVP_ROOT = $Root
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $Root 'browsers\ms-playwright'
$env:npm_config_cache = Join-Path $Root '.local\npm-cache'
$env:PIP_CACHE_DIR = Join-Path $Root '.local\pip-cache'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'

Write-Host '正在后台启动 CreatorHub（日志：creatorhub\logs\app.log）...'
Start-Process -FilePath $Py -ArgumentList 'creatorhub.py', 'start', '--no-open', '--skip-install' `
  -WorkingDirectory $Hub -WindowStyle Hidden | Out-Null

$ok = $false
for ($i = 0; $i -lt 60; $i++) {
  Start-Sleep -Seconds 1
  try { $null = Invoke-RestMethod "$Url/health" -TimeoutSec 2; $ok = $true; break } catch {}
}
if (-not $ok) { Write-Host '60 秒内没有启动成功，请查看 creatorhub\logs\error.log。' -ForegroundColor Red; Finish 1 }

Write-Host "CreatorHub 已启动：$Url" -ForegroundColor Green
try {
  $s = (Invoke-RestMethod "$Url/api/task-queue/summary" -TimeoutSec 5).summary
  if (($s.pending + $s.running) -gt 0) {
    Write-Host "注意：队列里有 $($s.pending) 个待执行、$($s.running) 个执行中的任务，会被后台引擎自动执行。" -ForegroundColor Yellow
  }
} catch {}
Finish 0
