# sim_watch.ps1 -- 通用仿真值班器 v1.1（2026-10-16，脱敏通用版）
# ─────────────────────────────────────────────────────────────────────────────
# 用途：在 COMSOL 专机（B 机）上值守"共享任务队列"——每 10 秒轮询共享盘
#   tasks\inbox 里的 *.task 卡；卡首行是命令码，只有【白名单】里的命令码会被执行，
#   其它一律 REJECTED。执行输出落 tasks\logs\<卡名>.log，卡移入 tasks\done。
#
# 启动：双击同目录 启动值班器.bat 即以本脚本【内置默认参数】运行（bat 不传参）。
#   ★ 部署前先改上方 param 里的 $Share / $PackDir，再双击 bat。
#   ★ 窗口关闭/Ctrl+C = 杀掉正在跑的 python 算例！要停请先等回执出现。
#
# 安全模型：唯一能触发执行的路径 = 白名单键。收卡逻辑本身不解析卡内其它内容。
#   新算例必须先在下方 $WL 里加键（由 B 机维护者人工添加），否则卡会被 REJECTED。
#
# 血泪修复（保持勿删）：
#   v1.1 fix (a) 卡读取失败（共享掉线/缓存过期）必须"跳过"，绝不能让 $cmd 残留
#     上一张卡的命令——否则白名单检查会通过并启动【错误的作业】。
#   v1.1 fix (b) $seen：本会话内执行过的卡名永不二次执行（防止 done 搬移失败后重跑）。
# ─────────────────────────────────────────────────────────────────────────────
param(
  [string]$Share   = "\\<控制机IP>\<共享名>",   # ← 部署时改成实际共享路径
  [string]$PackDir = "D:\sim_pack",            # ← 算例包解压目录（含 90_smoke_test.py 与 models\）
  [switch]$Once
)

$ErrorActionPreference = "Continue"

# ---- 占位符预检：没改路径就报错退出，绝不带病运行 ----
if ($Share -match "[<>]" -or $PackDir -match "[<>]") {
  Write-Host "!! 请先编辑本脚本顶部的 `$Share / `$PackDir（当前还是占位符）。"
  Write-Host "   `$Share   = $Share"
  Write-Host "   `$PackDir = $PackDir"
  exit 1
}

$Inbox  = Join-Path $Share "tasks\inbox"
$Done   = Join-Path $Share "tasks\done"
$Logs   = Join-Path $Share "tasks\logs"
$Exch   = Join-Path $Share "exchange"
$Models = Join-Path $PackDir "models"
# -ErrorAction SilentlyContinue：共享不可达/未认证时不刷红错，由下方 Test-Path 统一给出一次 [warn]
foreach ($d in @($Inbox, $Done, $Logs, $Exch)) { New-Item -ItemType Directory -Force -Path $d -ErrorAction SilentlyContinue | Out-Null }

$env:PYTHONIOENCODING = "utf-8"
# 把本 PowerShell 解码"外部程序输出"的编码固定为 UTF-8：
#   python 侧已强制 UTF-8 输出；若不设这里，PS 5.1 会按 GBK 解码 → 回执里中文变乱码。
#   注意：由此 cmd.exe 的中文内建输出（如 %DATE%）也会被误码 → 白名单里的 cmd 命令只用 ASCII。
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
# 若 COMSOL 不在常见安装路径，取消下面一行并改成实际根目录（_comsol_env.py 会优先使用它）：
# $env:COMSOL_ROOT = "D:\COMSOL63"

# ---- 白名单：卡命令码 -> @(工作目录, 可执行程序, 参数数组) ----
$WL = @{
  "PING"     = @($PackDir, "cmd",    @("/c", "echo pong"))
  "SMOKE"    = @($PackDir, "python", @("90_smoke_test.py"))
  "DEMO"     = @($Models,  "python", @("demo_heat.py"))
  "LIST"     = $null   # 特殊：把 models\ 下已产出的 csv/log 文件名列进回执
  "PACKBACK" = $null   # 特殊：把产物拷贝到 exchange\results_<时间戳>\
  # ── 新算例白名单模板（复制一行改掉）──
  # "M1-RUN" = @($Models, "python", @("my_model.py", "prod"))
  # 说明：键=卡首行命令码（大写字母/数字/减号）；值=@(工作目录, 可执行程序, 参数数组)。
  #   "python" 不在 PATH 时，把这里整列换成 python.exe 全路径。加完键后卡才会被受理。
}

Write-Host "=================================================="
Write-Host "  Simulation duty watcher v1.1 (generic)"
Write-Host "  share root : $Share"
Write-Host "  pack dir   : $PackDir"
Write-Host "  polling    : $Inbox  (every 10 s)"
Write-Host "  stop       : close window / Ctrl+C"
Write-Host "  !! 关闭窗口会杀掉正在跑的算例：等回执出现后再停 !!"
Write-Host "=================================================="

if (-not (Test-Path $Inbox)) {
  Write-Host "[warn] 共享暂不可达（$Inbox 不存在）——继续轮询，共享恢复后会自动接卡。"
}

$seen = @{}   # v1.1: 本会话内已执行过的卡名
while ($true) {
  $cards = Get-ChildItem -Path $Inbox -Filter *.task -File -ErrorAction SilentlyContinue
  foreach ($card in $cards) {
    $name  = [System.IO.Path]::GetFileNameWithoutExtension($card.Name)
    if ($seen.ContainsKey($name)) { continue }
    $stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    # v1.1: 读取失败绝不能带着残缺 $cmd 走到白名单判断——跳过，下轮重试。
    $cmd = ""
    try { $cmd = ((Get-Content $card.FullName -TotalCount 1 -ErrorAction Stop) -replace '\s','').ToUpper() } catch { }
    if (-not $cmd) {
      Write-Host "[$stamp] card UNREADABLE (share down?): $name -- skipped, retry next poll"
      continue
    }
    $log   = Join-Path $Logs "$name.log"
    Add-Content -Path $log -Value "=== [$stamp] CARD: $name  CMD: $cmd ===" -Encoding utf8
    Write-Host "[$stamp] card received: $name ($cmd)"

    if ($WL.ContainsKey($cmd)) {
      if ($cmd -eq "LIST") {
        $out = Get-ChildItem -Path "$Models\*" -Include *.csv,*.log -File |
               Select-Object -ExpandProperty Name
        if ($out) {
          Add-Content -Path $log -Value ($out -join "`n") -Encoding utf8
          Add-Content -Path $log -Value "## Result: LIST OK" -Encoding utf8
        }
        else {
          # models\ 不存在或没有 csv/log：如实报 EMPTY，绝不假报 OK
          Add-Content -Path $log -Value "## Result: LIST EMPTY -- no csv/log in $Models" -Encoding utf8
        }
      }
      elseif ($cmd -eq "PACKBACK") {
        $dst = Join-Path $Exch ("results_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
        New-Item -ItemType Directory -Force -Path $dst | Out-Null
        Copy-Item -Path "$Models\*.csv"            -Destination $dst -ErrorAction SilentlyContinue
        Copy-Item -Path "$Models\*.log"            -Destination $dst -ErrorAction SilentlyContinue
        Copy-Item -Path "$PackDir\smoke_report.md" -Destination $dst -ErrorAction SilentlyContinue
        # 拷贝用 SilentlyContinue（缺文件不报错），所以回执按"实际落盘文件数"判定成败
        $n = @(Get-ChildItem -Path $dst -File -ErrorAction SilentlyContinue).Count
        if ($n -gt 0) {
          Add-Content -Path $log -Value "## Result: PACKBACK -> $dst ($n files)" -Encoding utf8
          Write-Host "  products copied to: $dst ($n files)"
        }
        else {
          Add-Content -Path $log -Value "## Result: PACKBACK FAILED -- nothing copied (no csv/log in $Models, no smoke_report.md)" -Encoding utf8
          Write-Host "  [warn] PACKBACK copied nothing -- check $Models / $PackDir"
        }
      }
      else {
        $dir     = $WL[$cmd][0]
        $exe     = $WL[$cmd][1]
        $cmdArgs = $WL[$cmd][2]
        Push-Location $dir
        $t0 = Get-Date
        $LASTEXITCODE = $null
        & $exe @cmdArgs 2>&1 | ForEach-Object {
          $_ | Out-File -Append -Encoding utf8 -FilePath $log
          Write-Host $_
        }
        # 命令不存在（如 python 不在 PATH）时 $LASTEXITCODE 为 $null → 记 -1，避免空 rc
        if ($null -eq $LASTEXITCODE) { $rc = -1 } else { $rc = $LASTEXITCODE }
        Pop-Location
        $dt = (Get-Date) - $t0
        # duration 用"天.时:分:秒"：超 24h 的作业必须能看出天数（旧版 hh:mm:ss 会丢天，曾两次误读）
        Add-Content -Path $log -Value ("## Result: rc={0}  duration={1:d\.hh\:mm\:ss}" -f $rc, $dt) -Encoding utf8
        Write-Host "  done: rc=$rc  elapsed $dt"
      }
    }
    else {
      Add-Content -Path $log -Value "## Result: REJECTED -- '$cmd' not whitelisted" -Encoding utf8
      Write-Host "  rejected: '$cmd' not whitelisted"
    }

    Move-Item -Path $card.FullName -Destination (Join-Path $Done ($name + ".done")) -Force
    $seen[$name] = $true   # v1.1: 即使 Move 失败，也不允许重跑这张卡
  }
  if ($Once) { break }
  Start-Sleep -Seconds 10
}
