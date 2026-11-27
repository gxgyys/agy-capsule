@echo off
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $root=(Resolve-Path -LiteralPath '%~dp0.').Path; $ps1=Join-Path $root 'install.ps1'; $script=[IO.File]::ReadAllText($ps1, [Text.Encoding]::UTF8); & ([ScriptBlock]::Create($script)) $root"
echo.
pause
