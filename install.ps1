param([string]$RepoRoot)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = "Stop"

try {
    if (-not $RepoRoot) {
        $RepoRoot = $PSScriptRoot
    }
    $RepoRoot = (Resolve-Path -LiteralPath $RepoRoot).Path

    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "  AGY Capsule · 灵动胶囊 一键安装程序 (Windows)" -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "项目目录: $RepoRoot" -ForegroundColor Gray
    Write-Host ""

    # 1. 检测 Python 3.10+
    $pyCmd = $null
    $pyArgs = @()
    foreach ($cand in @(
        @{ Cmd = "py";     Args = @("-3") },
        @{ Cmd = "python"; Args = @() }
    )) {
        try {
            $verOut = & $cand.Cmd @($cand.Args + @("-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")) 2>$null
            if ($LASTEXITCODE -eq 0 -and $verOut) {
                $parts = $verOut.Trim().Split(".")
                if ([int]$parts[0] -eq 3 -and [int]$parts[1] -ge 10) {
                    $pyCmd = $cand.Cmd
                    $pyArgs = $cand.Args
                    Write-Host "[1/4] 检测到 Python $($verOut.Trim()) ($($cand.Cmd))" -ForegroundColor Green
                    break
                }
            }
        } catch {}
    }
    if (-not $pyCmd) {
        Write-Host "[失败] 未检测到 Python 3.10+，请先安装 Python 3.10 及以上版本并勾选 Add to PATH。" -ForegroundColor Red
        exit 1
    }

    # 2. 创建 .venv 并安装依赖
    $venvDir = Join-Path $RepoRoot ".venv"
    $venvPy  = Join-Path $venvDir "Scripts\python.exe"
    $venvPyw = Join-Path $venvDir "Scripts\pythonw.exe"
    if (-not (Test-Path -LiteralPath $venvPy)) {
        Write-Host "[2/4] 正在创建独立虚拟环境 (.venv)..." -ForegroundColor Cyan
        & $pyCmd @($pyArgs + @("-m", "venv", $venvDir))
        if ($LASTEXITCODE -ne 0) { throw "创建 .venv 失败" }
    } else {
        Write-Host "[2/4] 检测到已有 .venv 虚拟环境，跳过创建。" -ForegroundColor Green
    }

    $reqPath = Join-Path $RepoRoot "requirements.txt"
    Write-Host "      正在安装/校验 Python 依赖 (PySide6 / psutil / pillow)..." -ForegroundColor Cyan
    & $venvPy -m pip install --upgrade pip --quiet
    & $venvPy -m pip install -r $reqPath
    if ($LASTEXITCODE -ne 0) { throw "安装依赖失败，请检查网络或配置 pip 镜像源后重试。" }
    Write-Host "      依赖安装完成！" -ForegroundColor Green

    # 3. 部署 Antigravity 插件到 ~/.gemini/config/plugins/agy-capsule
    $geminiCfgDir = Join-Path $env:USERPROFILE ".gemini\config"
    $pluginDir    = Join-Path $geminiCfgDir "plugins\agy-capsule"
    New-Item -ItemType Directory -Path $pluginDir -Force | Out-Null

    Write-Host "[3/4] 正在部署插件至: $pluginDir" -ForegroundColor Cyan
    Copy-Item -LiteralPath (Join-Path $RepoRoot "plugin.json") -Destination (Join-Path $pluginDir "plugin.json") -Force
    foreach ($sub in @("sidecars", "skills")) {
        $srcSub = Join-Path $RepoRoot $sub
        $dstSub = Join-Path $pluginDir $sub
        if (Test-Path -LiteralPath $dstSub) { Remove-Item -LiteralPath $dstSub -Recurse -Force }
        Copy-Item -LiteralPath $srcSub -Destination $dstSub -Recurse -Force
    }
    $dstAssets = Join-Path $pluginDir "assets"
    New-Item -ItemType Directory -Path $dstAssets -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $RepoRoot "assets\logo.png") -Destination (Join-Path $dstAssets "logo.png") -Force

    # 写入 .capsule_root 指向本仓库绝对路径
    [IO.File]::WriteAllText((Join-Path $pluginDir ".capsule_root"), $RepoRoot, [Text.UTF8Encoding]::new($false))

    # 生成指向本机真实路径的插件 hooks.json
    $trackScript = Join-Path $RepoRoot "hooks\track_session.py"
    $trackCmd    = "`"$venvPy`" `"$trackScript`""
    $pluginHooks = [ordered]@{
        "agy-capsule-session-tracker" = [ordered]@{
            "SessionStart" = @(
                [ordered]@{ type = "command"; command = $trackCmd; timeout = 5 }
            )
            "PreInvocation" = @(
                [ordered]@{ type = "command"; command = $trackCmd; timeout = 5 }
            )
        }
    }
    [IO.File]::WriteAllText(
        (Join-Path $pluginDir "hooks.json"),
        ($pluginHooks | ConvertTo-Json -Depth 10),
        [Text.UTF8Encoding]::new($false)
    )
    Write-Host "      插件与侧边栏文件部署完成！" -ForegroundColor Green

    # 4. 无损合并注册全局审批 Hook (~/.gemini/config/hooks.json)
    Write-Host "[4/4] 正在注册桌面审批与任务提醒 Hook..." -ForegroundColor Cyan
    $globalHooksPath = Join-Path $geminiCfgDir "hooks.json"
    $globalHooks = [ordered]@{}
    if (Test-Path -LiteralPath $globalHooksPath) {
        try {
            $parsed = Get-Content -LiteralPath $globalHooksPath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($parsed -is [PSCustomObject]) {
                foreach ($prop in $parsed.PSObject.Properties) {
                    $globalHooks[$prop.Name] = $prop.Value
                }
            }
        } catch {
            $bak = "$globalHooksPath.bak_$(Get-Date -Format 'yyyyMMdd_HHmmss')"
            Copy-Item -LiteralPath $globalHooksPath -Destination $bak -Force
            Write-Host "      [提示] 原 hooks.json 解析异常，已备份至 $bak" -ForegroundColor Yellow
        }
    }

    $approvalScript = Join-Path $RepoRoot "hooks\approval_hook.py"
    $matcher = ".*command.*|.*shell.*|read_file|view_file|edit_file|write_file|write_to_file|replace_file_content|multi_replace_file_content"
    $globalHooks["agy-capsule-approval"] = [ordered]@{
        "PreInvocation" = @(
            [ordered]@{ type = "command"; command = "`"$venvPy`" `"$approvalScript`" pre_inv"; timeout = 3 }
        )
        "PreToolUse" = @(
            [ordered]@{
                matcher = $matcher
                hooks   = @(
                    [ordered]@{ type = "command"; command = "`"$venvPy`" `"$approvalScript`" pre_tool"; timeout = 140 }
                )
            }
        )
        "PostToolUse" = @(
            [ordered]@{
                matcher = $matcher
                hooks   = @(
                    [ordered]@{ type = "command"; command = "`"$venvPy`" `"$approvalScript`" post_tool"; timeout = 3 }
                )
            }
        )
        "Stop" = @(
            [ordered]@{ type = "command"; command = "`"$venvPy`" `"$approvalScript`" stop"; timeout = 3 }
        )
    }

    [IO.File]::WriteAllText(
        $globalHooksPath,
        ($globalHooks | ConvertTo-Json -Depth 12),
        [Text.UTF8Encoding]::new($false)
    )
    Write-Host "      全局 Hooks 注册完成！（已保留其他已有配置）" -ForegroundColor Green

    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "  [安装成功] 请重启 Antigravity 客户端使侧边栏与 Hook 生效。" -ForegroundColor Green
    Write-Host "  平时也可随时双击「启动AGY灵动胶囊.cmd」单独拉起悬浮胶囊。" -ForegroundColor White
    Write-Host "============================================================" -ForegroundColor Cyan

    $ans = Read-Host "是否现在立即启动桌面灵动胶囊？输入 Y 启动，其他键结束"
    if ($ans -eq "Y" -or $ans -eq "y") {
        Start-Process -FilePath $venvPyw -ArgumentList "main.py" -WorkingDirectory $RepoRoot
        Write-Host "已拉起桌面灵动胶囊！" -ForegroundColor Green
    }
} catch {
    Write-Host ""
    Write-Host "[安装失败] $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
