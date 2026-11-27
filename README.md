<div align="center">

# AGY Capsule · 灵动胶囊

**不切屏，不打扰，不漏批。**  
*Zero tab-switching. Zero interruption. Zero missed approvals.*

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?style=flat-square)](#安装指南)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square)](#环境要求)
[![License](https://img.shields.io/badge/License-MIT-C6F836?style=flat-square)](./LICENSE)

**简体中文** | [English](./README_EN.md)

</div>

<!-- 演示 GIF 占位：制作完成后放入 docs/demo.gif 并取消注释
<p align="center">
  <img src="docs/demo.gif" alt="AGY Capsule 演示" width="760" />
</p>
-->

**AGY Capsule** 是为 Google Antigravity 2.0（AGY）打造的 Windows 原生桌面悬浮监控中枢与一体化侧边栏控制台插件（**非 Google 官方项目**）。

**不修改官方客户端本体与签名**，基于官方 Plugin / Hooks / Sidecar 扩展机制运行，所有状态与遥测数据仅在本机 `127.0.0.1` 读取，绝不上传。专为多任务并行与长任务场景设计，解决频繁 `Alt+Tab` 看进度、后台对话卡审批、长对话爆上下文等核心痛点。

---

## 核心特性

- **免切窗查看额度、速率与上下文**
  - 悬停顶边固定不动、下抽屉平滑展开（鼠标移开延迟 `1.5s` 自动收回）；
  - 单击上部同步联动切换「5h / 周额度倒计时」与「⚡ 实时速率 / ⇅ 当前上下文 Token（不含思考 token）」；
  - 单击下部打开 **Token Meter 统计详表**，悬停下部可查看 TTFT、缓存命中率与另一额度池余量；
  - 内置开源字体 `D-DIN-PRO`（SIL OFL）与 `HarmonyOS Sans Medium`，开箱即 1:1 渲染，无需手动安装字体。

- **后台并行桌面气泡审批 & 行内改口**
  - 通过本地回环直连（绕过系统代理 / VPN）几乎即时在胶囊上方弹出审批气泡，清晰标注 `后台并行对话` 与命令中文摘要；
  - 支持工作区内文件读写自动放行、`本对话允许` 按「对话 + 工具」记忆放行、多请求排队依次弹出；
  - 点击 `···` 展开完整命令与输入框，输入新指令后 **按下回车（Enter）** 即可带理由拒绝原命令并让 AI 转向重做；
  - **45 秒未处理自动交回主窗口原生审批**，绝不卡死（点击气泡本体或 `回主窗口` 按钮也可随时切回）。

- **不抢焦点、不退全屏的完成提醒**
  - 看全屏视频或玩无边框游戏时，任一并行任务完成（或后台对话卡在原生审批），胶囊通过 Win32 `SWP_NOACTIVATE` 无焦点浮到全屏画面之上，以 `0.62s` 亮-暗-亮节奏锁定实心高亮（颜色跟随当前 5h 额度）；
  - 高亮期间再完成新任务会再次闪烁提醒，且不会被仍在运行的其他并行任务冲回呼吸态；
  - **双击胶囊直接跳转到触发提醒的那个对话**，手动 `Alt+Tab` 切回 Antigravity 也会自动熄灭高亮。

- **双模型额度池自动跟随 & 空闲自动压缩**
  - 切换模型后 **1–2 秒内自动跟随** `Gemini` 与 `其他模型 (Claude/GPT)` 独立额度池；
  - 右侧控制台支持自定义阈值（默认 `350K`，可在 `50–500K` 调整），**仅在对话空闲且超过阈值时自动发送 `/compact`**，绝不打断运行中的任务；同时也支持侧边栏/右键/托盘一键立即压缩。

- **灵活可配 & 中英双语**
  - 右键菜单与侧边栏支持 5 档尺寸（默认 `0.47x`）、3 种展开方式（悬停 / 常开 / 常收）、锁定坐标、手动锁定额度池、指定监控会话及预览气泡/高亮效果；
  - 内置 **简体中文 / English 双语界面**：默认自动跟随 Windows 系统语言，也可随时手动切换。

---

## 快捷手势速查

| 操作 | 效果 |
| :--- | :--- |
| **悬停胶囊** | 顶边钉死，向下展开周额度 / 上下文抽屉（移开 1.5s 收回） |
| **单击上部** | 上下两行同步切换「5h/周倒计时」↔「⚡ 速率 / ⇅ 上下文 Token」 |
| **双击上部** | 切回 Antigravity 并**直达触发提醒的对话**，同时清除高亮 |
| **悬停下部抽屉** | 显示完整遥测提示（TTFT、缓存命中、累计消耗、另一额度池） |
| **单击下部抽屉** | 打开 **Token Meter** 完整统计详表 |
| **拖动胶囊** | 自由调整桌面悬浮坐标（右键可锁定防误拖） |
| **右键胶囊** | 打开完整设置与快捷操作菜单 |

---

## 安装指南

### 环境要求
- Windows 10 / 11
- Google Antigravity 2.0（已安装）
- Python 3.10 及以上（安装时勾选 `Add Python to PATH`）

### 方式一：一键安装（推荐）
1. 克隆或下载本仓库到本地任意目录（路径尽量不含特殊符号）：
   ```powershell
   git clone https://github.com/gxgyys/agy-capsule.git
   cd agy-capsule
   ```
2. 双击运行 **`一键安装.bat`**（或在终端执行 `powershell -ExecutionPolicy Bypass -File .\install.ps1`）。
3. 脚本会自动完成以下工作：
   - 创建独立虚拟环境 `.venv` 并安装 `PySide6`、`psutil`、`pillow`；
   - 部署插件与侧边栏至 `%USERPROFILE%\.gemini\config\plugins\agy-capsule\`；
   - 无损合并注册桌面审批 Hook 到 `%USERPROFILE%\.gemini\config\hooks.json`（保留你已有的其他 Hooks）。
4. **重启 Antigravity 客户端**，即可在右侧栏看到 `AGY Capsule` 控制台并联动桌面悬浮胶囊。

### 卸载方法
在仓库目录运行以下命令即可干净移除插件与全局 Hook（不会删除仓库源码）：
```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
```

---

## 安全与隐私说明

- **零侵入、纯本地**：绝不修改 Antigravity 官方二进制文件与数字签名；遥测与审批通信全部限制在本机 `127.0.0.1`，不向任何第三方服务器发送数据。
- **前台命令自动放行机制**：为减少你在前台专注对话时的重复弹窗打断，当 Antigravity 位于前台且命令来自**当前正在查看的对话**时，Hook 会自动放行**沙箱内的终端命令**，仅需要绕过沙箱的命令交由原生审批；**工作区外文件读写**与**后台并行对话的命令请求**均会正常触发审批。

---

## 致谢与协议

- 本项目基于开源项目 [`Gengetau/antigravity-pet`](https://github.com/Gengetau/antigravity-pet) 重构与演进，感谢原作者的灵感与基础架构。
- 本仓库代码采用 [MIT License](./LICENSE) 开源；内置字体保留其各自原许可协议（D-DIN-PRO 为 SIL OFL 1.1，HarmonyOS Sans 遵循其原许可协议）。
