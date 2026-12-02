<div align="center">

# AGY Capsule · 灵动胶囊

**Zero tab-switching. Zero interruption. Zero missed approvals.**

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?style=flat-square)](#installation)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square)](#requirements)
[![Demo Video](https://img.shields.io/badge/Demo-2K%2060fps%20Video-C6F836?style=flat-square)](./docs/video/agy-capsule-demo-2k60.mp4)
[![License](https://img.shields.io/badge/License-MIT-C6F836?style=flat-square)](./LICENSE)

**English** | [简体中文](./README_ZH.md)

<br />

<a href="./docs/video/agy-capsule-demo-2k60.mp4">
  <img src="./docs/images/en/01-hero.png" alt="AGY Capsule Hero — Click to watch 2K 60fps Demo Video" width="100%" />
</a>

> 🎬 **Watch Official 2K 60fps Demo Video (64s)**: [`docs/video/agy-capsule-demo-2k60.mp4`](./docs/video/agy-capsule-demo-2k60.mp4) ([Direct Download / Raw](https://github.com/gxgyys/agy-capsule/raw/main/docs/video/agy-capsule-demo-2k60.mp4))

</div>

**AGY Capsule** is a native Windows floating telemetry hub & integrated sidebar console plugin for Google Antigravity 2.0 (AGY) (**unofficial community project, not affiliated with Google**).

It **never modifies official client binaries or signatures**—running strictly through official Plugin / Hooks / Sidecar mechanisms with all telemetry read locally on `127.0.0.1` and never uploaded. Built to solve real multitasking pain points: frequent `Alt+Tab` checking, background chats hanging on approvals or questions, and context overflow.

---

## Key Features

- **Synced Dual-View Telemetry & 3-Tier Alerts**
  - Top-pinned hover drawer expands smoothly downward (retracts after a calm `1.5s` delay);
  - Click the top half to flip both rows in sync between `5h / Weekly Quota Countdown` and `⚡ Live Speed / ⇅ Context Tokens (excluding thinking tokens)`;
  - Dynamic green (`>50%`), yellow (`16%–50%`), and red (`≤15%`) quota rim and subtle breathing glow;
  - Click the bottom half to open the **Token Meter** breakdown, or hover for TTFT, cache hit rate, and alternate pool quota;
  - Bundles open-source `D-DIN-PRO` (SIL OFL 1.1) for crisp numeric rendering with clean system CJK fallback.

- **Background Parallel Approval Bubbles & Inline Redirect**
  - Connects via local loopback (bypassing system proxies/VPNs) for near-instant approval popups clearly labeled with the parallel-chat tag and command summary;
  - Auto-allows safe in-workspace file I/O & sandbox commands, remembers `Allow in Chat` per `(conversation + tool)`, and queues multiple requests cleanly;
  - For engine-gated operations (outside-workspace file writes or `BypassSandbox` elevated commands), hands off in `0ms` with a `120ms`-debounced one-click handoff bubble—avoiding duplicate confirmations while never blinking on cached "Always Allow" rules;
  - Click `···` to inspect the full command and type a new instruction + press **Enter** to deny with reason and redirect the agent;
  - **Automatically falls back to native approval after 115s** with a persistent one-click handoff bubble so tasks never stall silently.

- **Non-Intrusive Fullscreen Alerts & Background Question Handoff**
  - Never steals focus or exits fullscreen. When any parallel task finishes—or a background chat pauses on native approval—the capsule surfaces above fullscreen windows via Win32 `SWP_NOACTIVATE` with a `0.62s` flash-dip-lock pulse into a solid highlight (color follows 5h quota);
  - When a background chat triggers a multi-choice prompt (`ask_question`), the hook allows it in 0ms and pops a **persistent desktop handoff bubble**—click once to jump straight to that chat;
  - **Double-click the capsule to jump straight to the exact conversation** that triggered the alert; manually switching back to Antigravity clears it automatically.

- **Dual-Pool Auto-Follow & Idle Context Threshold Alert**
  - Follows `Gemini` vs. `Claude/GPT` quota pools within **1–2 seconds** when switching models;
  - Alerts once on the desktop **only when idle and above your token threshold** (default `350K`, configurable `50–500K`) without interrupting active runs, plus one-click manual `/compact` from the sidebar, context menu, or tray.

- **Customizable & Bilingual UI (EN / 简体中文)**
  - Right-click or use the sidebar for 5 scale presets (default `0.47x`), 3 expand modes (Hover / Always Open / Always Collapsed), position lock, manual quota pool lock, target session pinning, and alert previews;
  - Auto-detects your Windows UI language (`English` / `简体中文`) with manual override anytime.

---

## Showcase

<p align="center">
  <img src="./docs/images/en/02-telemetry.png" alt="Dual-View Telemetry and Three-Tier Alerts" width="100%" />
</p>
<p align="center">
  <img src="./docs/images/en/03-approval.png" alt="Background Parallel Approval and Inline Redirect" width="100%" />
</p>
<p align="center">
  <img src="./docs/images/en/04-alerts.png" alt="Non-Intrusive Completion Alerts and Handoff Bubbles" width="100%" />
</p>
<p align="center">
  <img src="./docs/images/en/05-sidebar.png" alt="Integrated Sidebar Console and Idle Auto-Compact" width="100%" />
</p>
<p align="center">
  <img src="./docs/images/en/06-bilingual.png" alt="Bilingual UI and Complete States" width="100%" />
</p>

---

## Quick Gestures

| Gesture | Action |
| :--- | :--- |
| **Hover capsule** | Top-pinned downward expansion showing weekly quota / context (1.5s retract delay) |
| **Click top half** | Sync-flip both rows between `5h / Weekly Countdown` and `⚡ Speed / ⇅ Context` |
| **Double-click top half** | Bring Antigravity to front, **jump to the alerting chat**, and clear highlight |
| **Click handoff bubble** | Jump directly to the background chat waiting for a choice or approval |
| **Hover bottom drawer** | Rich telemetry tooltip (TTFT, cache hit rate, cumulative tokens, alternate pool) |
| **Click bottom drawer** | Open the full **Token Meter** breakdown window |
| **Drag / Right-click** | Reposition freely (lockable) / open full customization context menu |

---

## Installation

### Requirements
- Windows 10 / 11
- Google Antigravity 2.0
- Python 3.10+ (with `Add Python to PATH` enabled)

### One-Click Setup (Recommended)
```powershell
git clone https://github.com/gxgyys/agy-capsule.git
cd agy-capsule
powershell -ExecutionPolicy Bypass -File .\install.ps1
```
(Or simply double-click `install.bat`, and launch manually anytime via `start_capsule.cmd`.)

The installer creates an isolated `.venv`, installs dependencies (`PySide6`, `psutil`, `pillow`), deploys the plugin to `%USERPROFILE%\.gemini\config\plugins\agy-capsule\`, and safely merges `agy-capsule-approval` into `%USERPROFILE%\.gemini\config\hooks.json` without overwriting existing hooks. Restart Antigravity afterwards.

### Uninstall
```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
```

---

## Security, Privacy & Disclaimer

- **Unofficial Community Project**: Independently developed community plugin, not affiliated with or endorsed by Google. All trademarks belong to their respective owners.
- **Zero-Intrusion & Local-Only**: Never modifies Antigravity binaries or signatures. All local bridge & telemetry traffic stays strictly on `127.0.0.1`.
- **Foreground Sandbox Auto-Allow**: To minimize repetitive popups while you actively watch a foreground chat, in-sandbox terminal commands from the active foreground conversation are auto-allowed by the Hook; commands requiring sandbox bypass are handed to native approval. Out-of-workspace file access and background parallel chat commands always prompt for approval.

---

## Acknowledgments & License

- Rebuilt and evolved from [`Gengetau/antigravity-pet`](https://github.com/Gengetau/antigravity-pet). Full credit and respect to the original author; if the upstream author has any requests regarding attribution or redistribution, please open an issue and we will promptly cooperate.
- Original and refactored code in this repository is released under the [MIT License](./LICENSE). Bundled `D-DIN-PRO` fonts are licensed under [SIL Open Font License 1.1](https://scripts.sil.org/OFL).
