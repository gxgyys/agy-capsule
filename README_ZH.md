<div align="center">

# AGY Capsule · 灵动胶囊

**不切屏，不打扰，不漏批。**  
*Zero tab-switching. Zero interruption. Zero missed approvals.*

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?style=flat-square)](#安装指南)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square)](#环境要求)
[![Demo Video](https://img.shields.io/badge/演示视频-2K%2060fps-C6F836?style=flat-square)](./docs/video/agy-capsule-demo-2k60.mp4)
[![License](https://img.shields.io/badge/License-MIT-C6F836?style=flat-square)](./LICENSE)

[English](./README.md) | **简体中文**

<br />

<a href="./docs/video/agy-capsule-demo-2k60.mp4">
  <img src="./docs/images/zh/01-hero.png" alt="AGY Capsule · 灵动胶囊 封面（点击观看 2K 60fps 演示视频）" width="100%" />
</a>

> 🎬 **观看官方 2K 60fps 完整宣传演示视频（64s）**：[`docs/video/agy-capsule-demo-2k60.mp4`](./docs/video/agy-capsule-demo-2k60.mp4)（[直链播放 / 下载](https://github.com/gxgyys/agy-capsule/raw/main/docs/video/agy-capsule-demo-2k60.mp4)）

</div>

**AGY Capsule · 灵动胶囊** 是为 Google Antigravity 2.0（AGY）打造的 Windows 原生桌面悬浮监控中枢与一体化侧边栏控制台插件（**非 Google 官方项目**）。

**不修改官方客户端本体与签名**，基于官方 Plugin / Hooks / Sidecar 扩展机制运行，所有状态与遥测数据仅在本机 `127.0.0.1` 读取，绝不上传。专为多任务并行与长任务场景设计，解决频繁 `Alt+Tab` 看进度、后台对话卡审批、后台提问漏答、长对话爆上下文等核心痛点。

---

## 核心特性

- **双视图实时遥测 & 三色动态预警**
  - 悬停顶边固定不动、下抽屉平滑展开（鼠标移开延迟 `1.5s` 自动收回）；
  - 单击上部同步联动切换「5h / 周额度倒计时」与「⚡ 实时速率 / ⇅ 当前上下文 Token（不含思考 token）」；
  - 随 5h 额度自动切换绿（`>50%`）/ 黄（`16%–50%`）/ 红（`≤15%`）三色预警弧线与呼吸辉光；
  - 单击下部打开 **Token Meter 统计详表**，悬停下部可查看 TTFT、缓存命中率与另一额度池余量；
  - 内置开源数字字体 `D-DIN-PRO`（SIL OFL 1.1），中文字体优先使用系统已装的 `HarmonyOS Sans SC` 并自动回退至微软雅黑 UI。

- **后台并行桌面气泡审批 & 行内改口**
  - 通过本地回环直连（绕过系统代理 / VPN）几乎即时在胶囊上方弹出审批气泡，清晰标注 `后台并行对话` 与命令中文摘要；
  - 支持工作区内文件读写与常规沙箱命令自动放行、`本对话允许` 按「对话 + 工具」记忆放行、多请求排队依次弹出；
  - 对客户端引擎强制确认的工作区外写入或 `BypassSandbox` 提权命令，0ms 交由原生处理并配合 `120ms` 防抖持久化直达气泡——彻底杜绝二次重复弹窗，且命中「始终允许」缓存时零闪屏；
  - 点击 `···` 展开完整命令与输入框，输入新指令后 **按下回车（Enter）** 即可带理由拒绝原命令并让 AI 转向重做；
  - **115 秒未处理自动交回主窗口原生审批**并保留持久化点击直达气泡，绝不卡死（点击气泡本体或 `回主窗口` 按钮亦可随时切回）。

- **无焦点完成提醒 & 后台提问防漏兜底**
  - 看全屏视频或玩无边框游戏时，任一并行任务完成（或后台对话卡在原生审批），胶囊通过 Win32 `SWP_NOACTIVATE` 无焦点浮到全屏画面之上，以 `0.62s` 亮-暗-亮节奏锁定实心高亮（颜色跟随当前 5h 额度）；
  - 后台并行对话发起多选提问（`ask_question`）时，Hook 零延迟放行并在桌面弹出**持久化提醒气泡**，**单击气泡即可直接跳转目标对话**选择方案；
  - 高亮期间再完成新任务会再次闪烁提醒，且不会被仍在运行的其他并行任务冲回呼吸态；**双击胶囊直达触发提醒的对话**，切回窗口也会自动熄灭高亮。

- **双模型额度池自动跟随 & 空闲超阈值提醒**
  - 切换模型后 **1–2 秒内自动跟随** `Gemini` 与 `其他模型 (Claude/GPT)` 独立额度池；
  - 右侧控制台支持自定义阈值（默认 `350K`，可在 `50–500K` 调整），**仅在对话空闲且超过阈值时弹出桌面气泡提醒一次**，绝不打断运行中的任务；支持侧边栏 / 右键 / 托盘一键立即发送 `/compact` 压缩。

- **灵活可配 & 中英双语界面**
  - 右键菜单与侧边栏支持 5 档尺寸（默认 `0.47x`）、3 种展开方式（悬停 / 常开 / 常收）、锁定坐标、手动锁定额度池、指定监控会话及预览气泡/高亮效果；
  - 内置 **简体中文 / English 双语界面**：默认自动跟随 Windows 系统语言，也可随时手动切换。

---

## 界面与功能预览

<p align="center">
  <img src="./docs/images/zh/02-telemetry.png" alt="双视图实时遥测与三色预警" width="100%" />
</p>
<p align="center">
  <img src="./docs/images/zh/03-approval.png" alt="后台并行审批与行内改口" width="100%" />
</p>
<p align="center">
  <img src="./docs/images/zh/04-alerts.png" alt="无焦点完成提醒与防漏兜底" width="100%" />
</p>
<p align="center">
  <img src="./docs/images/zh/05-sidebar.png" alt="右侧一体化控制台与空闲自动压缩" width="100%" />
</p>
<p align="center">
  <img src="./docs/images/zh/06-bilingual.png" alt="中英双语适配与完整状态" width="100%" />
</p>

---

## 快捷手势速查

| 操作 | 效果 |
| :--- | :--- |
| **悬停胶囊** | 顶边钉死，向下展开周额度 / 上下文抽屉（移开 1.5s 收回） |
| **单击上部** | 上下两行同步切换「5h/周倒计时」↔「⚡ 速率 / ⇅ 上下文 Token」 |
| **双击上部** | 切回 Antigravity 并**直达触发提醒的对话**，同时清除高亮 |
| **单击提醒气泡** | 直接切回并跳转到发起提问或等待审批的对应对话 |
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

### 一键安装（推荐）
1. 克隆或下载本仓库到本地任意目录：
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

## 安全、隐私与免责说明

- **非官方社区项目**：本项目为独立社区开源插件，与 Google 没有任何官方关联；所有产品名称与商标归其各自所有者所有。
- **零侵入、纯本地**：绝不修改 Antigravity 官方二进制文件与数字签名；遥测与审批通信全部限制在本机 `127.0.0.1`，不向任何第三方服务器上传数据。
- **前台命令自动放行机制**：为减少你在前台专注对话时的重复弹窗打断，当 Antigravity 位于前台且命令来自**当前正在查看的对话**时，Hook 会自动放行**沙箱内的终端命令**，仅需要绕过沙箱的命令交由原生审批；**工作区外文件读写**与**后台并行对话的命令请求**均会正常触发审批。

---

## 致谢与协议

- 本项目基于开源项目 [`Gengetau/antigravity-pet`](https://github.com/Gengetau/antigravity-pet) 重构与演进，谨向原作者的灵感与基础架构致谢。如原作者对本衍生仓库的署名或分发方式有任何建议，欢迎随时通过 Issue 联系，我们将第一时间配合处理。
- 本仓库原创及重构代码采用 [MIT License](./LICENSE) 开源；内置字体 `D-DIN-PRO` 遵循 [SIL Open Font License 1.1](https://scripts.sil.org/OFL)。
