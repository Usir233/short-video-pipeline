# 停止工作区内的 CreatorHub 源码版服务（连同它打开的账号浏览器窗口）。
# 用法：双击同目录 stop-creatorhub.cmd，或桌面快捷方式「CreatorHub 停止」。
param([switch]$Force)
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..\..')).Path
$Url = 'http://127.0.0.1:8000'

function Finish([int]$code) { if (-not $Force) { Write-Host ''; Read-Host '按回车关闭此窗口' | Out-Null }; exit $code }

# 有任务在执行时先确认，强停会让发布结果变成「待确认」
try {
  $s = (Invoke-RestMethod "$Url/api/task-queue/summary" -TimeoutSec 5).summary
  if ($s.running -gt 0 -and -not $Force) {
    Write-Host "有 $($s.running) 个任务正在执行，现在停止可能导致发布结果需要去平台核对。" -ForegroundColor Yellow
    if ((Read-Host '仍要停止吗？输入 Y 确认') -ne 'Y') { Write-Host '已取消。'; Finish 0 }
  }
} catch {}

# 只认工作区内 Python 启动的 CreatorHub 进程，不碰 rea-video 等其它 Python
$rootLower = $Root.ToLower()
$all = Get-CimInstance Win32_Process
$hub = $all | Where-Object {
  $_.ExecutablePath -and $_.ExecutablePath.ToLower().StartsWith($rootLower) -and
  $_.Name -match '^python' -and $_.CommandLine -match 'creatorhub\.py|uvicorn\s+app\.main:app'
}
if (-not $hub) {
  Write-Host 'CreatorHub 没有在运行。' -ForegroundColor Green
  Finish 0
}

$ids = @($hub.ProcessId)
$tops = $hub | Where-Object { $ids -notcontains $_.ParentProcessId }
foreach ($p in $tops) {
  & taskkill.exe /PID $p.ProcessId /T /F | Out-Null
}
Start-Sleep -Seconds 2

if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
  Write-Host '端口 8000 仍在监听，可能还有残留进程，请稍后再试或重启电脑。' -ForegroundColor Yellow
  Finish 1
}
Write-Host 'CreatorHub 已停止。' -ForegroundColor Green
Finish 0
