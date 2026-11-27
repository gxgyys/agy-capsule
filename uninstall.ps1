[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = "Stop"

try {
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "  AGY Capsule · 灵动胶囊 插件卸载程序" -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan

    $geminiCfgDir    = Join-Path $env:USERPROFILE ".gemini\config"
    $pluginDir       = Join-Path $geminiCfgDir "plugins\agy-capsule"
    $globalHooksPath = Join-Path $geminiCfgDir "hooks.json"

    if (Test-Path -LiteralPath $globalHooksPath) {
        $parsed = Get-Content -LiteralPath $globalHooksPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($parsed -is [PSCustomObject] -and $parsed.PSObject.Properties.Name -contains "agy-capsule-approval") {
            $newHooks = [ordered]@{}
            foreach ($prop in $parsed.PSObject.Properties) {
                if ($prop.Name -ne "agy-capsule-approval") {
                    $newHooks[$prop.Name] = $prop.Value
                }
            }
            [IO.File]::WriteAllText(
                $globalHooksPath,
                ($newHooks | ConvertTo-Json -Depth 12),
                [Text.UTF8Encoding]::new($false)
            )
            Write-Host "[1/2] 已从全局 hooks.json 移除 agy-capsule-approval。" -ForegroundColor Green
        } else {
            Write-Host "[1/2] 全局 hooks.json 中未找到 agy-capsule-approval，跳过。" -ForegroundColor Gray
        }
    }

    if (Test-Path -LiteralPath $pluginDir) {
        Remove-Item -LiteralPath $pluginDir -Recurse -Force
        Write-Host "[2/2] 已移除插件目录: $pluginDir" -ForegroundColor Green
    } else {
        Write-Host "[2/2] 未检测到已部署的插件目录，跳过。" -ForegroundColor Gray
    }

    Write-Host ""
    Write-Host "[卸载完成] 重启 Antigravity 后生效。本仓库源码文件未受影响。" -ForegroundColor Green
} catch {
    Write-Host "[卸载失败] $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
