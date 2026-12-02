# -*- coding: utf-8 -*-
"""Lightweight bilingual (zh-CN / en) localization for AGY Capsule."""

from __future__ import annotations

import ctypes
import locale
import os
import sys

VALID_LANG_PREFS = ("auto", "zh", "en")

_lang_pref: str = "auto"
_active_lang: str = "zh"


def detect_system_lang() -> str:
    """Detect OS UI language: return 'zh' for Chinese environments, otherwise 'en'."""
    env_override = os.environ.get("AGY_CAPSULE_LANG", "").strip().lower()
    if env_override in {"zh", "zh-cn", "zh_cn"}:
        return "zh"
    if env_override in {"en", "en-us", "en_us"}:
        return "en"

    if sys.platform == "win32":
        try:
            lang_id = int(ctypes.windll.kernel32.GetUserDefaultUILanguage() or 0)
            # Primary language ID 0x04 = Chinese (Simplified / Traditional)
            if (lang_id & 0x3FF) == 0x04:
                return "zh"
            if lang_id > 0:
                return "en"
        except Exception:
            pass

    try:
        loc = (locale.getlocale()[0] or "").lower()
        if loc.startswith("zh") or "chinese" in loc:
            return "zh"
    except Exception:
        pass
    return "en"


def resolve_lang(pref: str | None) -> str:
    val = str(pref or "auto").strip().lower()
    if val in {"zh", "zh-cn", "zh_cn"}:
        return "zh"
    if val in {"en", "en-us", "en_us"}:
        return "en"
    return detect_system_lang()


def set_language(pref: str | None) -> str:
    global _lang_pref, _active_lang
    norm = str(pref or "auto").strip().lower()
    if norm not in VALID_LANG_PREFS:
        norm = "auto"
    _lang_pref = norm
    _active_lang = resolve_lang(norm)
    return _active_lang


def get_language() -> str:
    return _active_lang


def get_language_pref() -> str:
    return _lang_pref


# Initialize once from OS locale so early UI construction already matches the system.
_active_lang = detect_system_lang()


STRINGS: dict[str, dict[str, str]] = {
    # Window & tray
    "win_capsule_title": {"zh": "AGY Capsule · 灵动胶囊", "en": "AGY Capsule"},
    "win_approval_title": {"zh": "AGY 审批提醒", "en": "AGY Approval"},
    "capsule_offline": {"zh": "离线", "en": "OFF"},
    "tray_show_top": {"zh": "显示 / 置顶灵动胶囊", "en": "Show / Pin Capsule on Top"},
    "tray_back_agy": {"zh": "切回 Antigravity 窗口", "en": "Switch to Antigravity"},
    "tray_open_meter": {"zh": "打开 Token Meter 详表", "en": "Open Token Meter"},
    "tray_compact_now": {"zh": "立即压缩当前对话 (/compact)", "en": "Compact Current Chat (/compact)"},
    "tray_refresh": {"zh": "立即刷新数据", "en": "Refresh Now"},
    "tray_restart": {"zh": "重启 {app}", "en": "Restart {app}"},
    "tray_quit": {"zh": "退出 {app}", "en": "Quit {app}"},

    # Telemetry source names
    "src_ls": {"zh": "语言服务实时", "en": "Language Server (Live)"},
    "src_pet_live": {"zh": "AGY Capsule 实时", "en": "AGY Capsule (Live)"},
    "src_hud_live": {"zh": "Token Meter 侧边栏", "en": "Token Meter Sidebar"},
    "src_transcript": {"zh": "本地会话日志（离线）", "en": "Local Transcript (Offline)"},

    # Approval bubble
    "bubble_allow_once": {"zh": "允许本次", "en": "Allow Once"},
    "bubble_allow_session": {"zh": "本对话允许", "en": "Allow in Chat"},
    "bubble_deny": {"zh": "拒绝", "en": "Deny"},
    "bubble_main_win": {"zh": "回主窗口", "en": "Main Window"},
    "bubble_redirect_placeholder": {
        "zh": "否，告诉智能体改做什么…（回车）",
        "en": "No, tell agent what to do… (Enter)",
    },
    "bubble_default_title": {"zh": "允许执行此请求？", "en": "Allow this request?"},
    "bubble_default_target": {"zh": "请确认操作", "en": "Confirm action"},
    "bubble_tool_prefix": {"zh": "工具：{tool}", "en": "Tool: {tool}"},
    "bubble_deny_reason": {
        "zh": "用户在桌面悬浮胶囊拒绝了此操作",
        "en": "Denied from AGY Capsule desktop bubble",
    },
    "bubble_redirect_reason": {
        "zh": "用户拒绝并要求：{msg}",
        "en": "Denied with instruction: {msg}",
    },
    "bubble_handoff_reason": {
        "zh": "交回反重力主窗口处理",
        "en": "Handed off to Antigravity main window",
    },
    "bridge_session_allowed": {"zh": "本对话已允许此类操作", "en": "Allowed for this conversation"},
    "bridge_timeout_reason": {
        "zh": "桌面胶囊等待超时，已交回主窗口",
        "en": "Capsule approval timed out; handed off to main window",
    },
    "bridge_turn_done": {"zh": "本轮任务已完成", "en": "Turn completed"},

    # Approval hook titles
    "hook_allow_cmd": {"zh": "允许执行此命令？", "en": "Allow this command?"},
    "hook_cmd_fallback": {"zh": "终端命令", "en": "Terminal command"},
    "hook_allow_read_outside": {"zh": "允许读取工作区外文件？", "en": "Allow reading outside workspace?"},
    "hook_allow_write_outside": {"zh": "允许写入工作区外路径？", "en": "Allow writing outside workspace?"},
    "hook_allow_edit_outside": {"zh": "允许修改工作区外文件？", "en": "Allow editing outside workspace?"},
    "hook_bg_prefix": {"zh": "后台并行对话 · {title}", "en": "Background chat · {title}"},

    # Demo & notices
    "demo_target": {"zh": "测试桌面灵动胶囊审批气泡", "en": "AGY Capsule approval bubble preview"},
    "demo_detail": {"zh": "echo AGY Capsule 审批预览测试", "en": "echo AGY Capsule approval preview"},
    "notice_multi_wait": {
        "zh": "有 {count} 个对话等待你审批（点击直达）",
        "en": "{count} chats waiting for approval (click to open)",
    },
    "notice_bg_wait": {
        "zh": "后台对话等待你确认（点击气泡直达）",
        "en": "Background chat waiting for you (click to open)",
    },
    "notice_native_wait": {
        "zh": "需要回主窗口确认审批（点击气泡直达）",
        "en": "Approval waiting in Antigravity (click to open)",
    },
    "handoff_ask_question": {
        "zh": "后台对话等你选择方案（点击气泡直达）",
        "en": "Choice needed in chat (click to open)",
    },
    "handoff_ask_default": {
        "zh": "请返回对话窗口查看并选择方案",
        "en": "Open chat to review options",
    },
    "handoff_timeout": {
        "zh": "审批已交回主窗口（点击气泡直达）",
        "en": "Handed off to main window (click to open)",
    },
    "handoff_native_write": {
        "zh": "写工作区外文件需回主窗口确认（点击直达）",
        "en": "Outside-workspace write needs main window (click)",
    },
    "handoff_native_cmd": {
        "zh": "提权命令需回主窗口确认（点击直达）",
        "en": "Elevated command needs main window (click)",
    },
    "notice_compact_sent": {"zh": "已发送 /compact 压缩指令", "en": "Sent /compact command"},
    "notice_compact_failed": {"zh": "发送压缩指令失败", "en": "Failed to send /compact"},

    # Tooltip
    "tip_waiting": {
        "zh": "等待连接 Antigravity 会话数据…\n右键可打开灵动胶囊设置菜单",
        "en": "Waiting for Antigravity session data…\nRight-click to open AGY Capsule menu",
    },
    "tip_idle_rate": {"zh": "0.0 tok/s（空闲）", "en": "0.0 tok/s (Idle)"},
    "tip_pool_gemini_locked": {"zh": "Gemini（已锁定）", "en": "Gemini (Locked)"},
    "tip_pool_other_locked": {"zh": "Claude / GPT（已锁定）", "en": "Claude / GPT (Locked)"},
    "tip_quota_5h": {"zh": "5 小时", "en": "5h"},
    "tip_quota_week": {"zh": "每周", "en": "Weekly"},
    "tip_other_pool": {
        "zh": "📦 另一额度池 [{name}]: 5h {q5:.0f}% | 每周 {qw:.0f}%",
        "en": "📦 Other Pool [{name}]: 5h {q5:.0f}% | Weekly {qw:.0f}%",
    },
    "tip_mode_pinned": {"zh": "[已锁定会话]", "en": "[Pinned]"},
    "tip_mode_auto": {"zh": "[自动跟随当前对话]", "en": "[Auto-follow]"},
    "tip_auto_on": {"zh": "已开启（{k}K）", "en": "On ({k}K)"},
    "tip_auto_off": {"zh": "已关闭", "en": "Off"},
    "tip_conv": {"zh": "会话: {title} {mode}", "en": "Chat: {title} {mode}"},
    "tip_model": {
        "zh": "当前模型: {sel}   最近一步: {last}",
        "en": "Model: {sel}   Last Step: {last}",
    },
    "tip_speed": {
        "zh": "⚡ 生成速率: {rate} | 会话均值 {avg} | TTFT {ttft}",
        "en": "⚡ Speed: {rate} | Avg {avg} | TTFT {ttft}",
    },
    "tip_quota_cur": {
        "zh": "🔋 当前额度池 [{group}]: {detail}",
        "en": "🔋 Active Pool [{group}]: {detail}",
    },
    "tip_cache": {"zh": "🎯 缓存命中: 累计 {pct:.1f}%", "en": "🎯 Cache Hit: {pct:.1f}%"},
    "tip_context": {
        "zh": "🧠 上下文占用: {used:,} / {limit:,} tokens ({pct:.2f}%)",
        "en": "🧠 Context: {used:,} / {limit:,} tokens ({pct:.2f}%)",
    },
    "tip_auto_compact": {"zh": "🗜️ 自动压缩提醒: {state}", "en": "🗜️ Compact Alert: {state}"},
    "tip_total_tokens": {
        "zh": "📊 会话累计总消耗: {total} tokens",
        "en": "📊 Session Total: {total} tokens",
    },
    "tip_source": {"zh": "数据来源: {src}", "en": "Source: {src}"},
    "tip_footer": {
        "zh": "单击此处打开统计详表 · 双击上部回 Antigravity · 右键菜单",
        "en": "Click bottom for Meter · Double-click top for Antigravity · Right-click menu",
    },

    # Context menu
    "menu_back_agy": {"zh": "切回 Antigravity 窗口", "en": "Switch to Antigravity"},
    "menu_open_meter": {"zh": "打开 Token Meter 统计详表", "en": "Open Token Meter"},
    "menu_compact_now": {"zh": "立即压缩当前对话 (/compact)", "en": "Compact Current Chat (/compact)"},
    "menu_auto_compact": {"zh": "上下文超阈值提醒（达 {k}K）", "en": "Context Threshold Alert ({k}K)"},
    "menu_compact_threshold": {"zh": "提醒阈值", "en": "Alert Threshold"},
    "menu_default_suffix": {"zh": "（默认）", "en": " (Default)"},
    "menu_size": {"zh": "胶囊尺寸", "en": "Capsule Size"},
    "menu_size_040": {"zh": "超迷你（0.40x）", "en": "Tiny (0.40x)"},
    "menu_size_047": {"zh": "矢量原寸（0.47x · 推荐）", "en": "Vector Native (0.47x · Recommended)"},
    "menu_size_056": {"zh": "小巧（0.56x）", "en": "Compact (0.56x)"},
    "menu_size_068": {"zh": "标准（0.68x）", "en": "Standard (0.68x)"},
    "menu_size_085": {"zh": "大号（0.85x）", "en": "Large (0.85x)"},
    "menu_expand": {"zh": "胶囊展开方式", "en": "Expand Behavior"},
    "menu_expand_hover": {"zh": "常态单行，悬停向下展开（推荐）", "en": "Hover to Expand (Recommended)"},
    "menu_expand_expanded": {"zh": "始终展开双行", "en": "Always Expanded"},
    "menu_expand_compact": {"zh": "始终收起单行", "en": "Always Compact"},
    "menu_lock_pos": {"zh": "锁定当前坐标（防误拖动）", "en": "Lock Position"},
    "menu_auto_allow_fg_sandbox": {
        "zh": "前台沙箱命令自动放行",
        "en": "Auto-allow Foreground Sandbox Commands",
    },
    "menu_pool": {"zh": "额度池显示（远程任务快捷切换）", "en": "Quota Pool (Remote Session Switch)"},
    "menu_pool_auto": {"zh": "自动跟随当前对话（推荐）", "en": "Auto-follow Active Chat (Recommended)"},
    "menu_pool_gemini": {"zh": "查看 Gemini 额度", "en": "Show Gemini Quota"},
    "menu_pool_other": {"zh": "查看 Claude / GPT 额度", "en": "Show Claude / GPT Quota"},
    "menu_auto_follow": {"zh": "自动跟随最新活跃对话", "en": "Auto-follow Active Conversation"},
    "menu_pin_conv": {"zh": "指定监控某个会话", "en": "Pin Conversation"},
    "menu_language": {"zh": "语言 / Language", "en": "Language / 语言"},
    "menu_lang_auto": {"zh": "跟随系统（Auto）", "en": "Auto (System)"},
    "menu_lang_zh": {"zh": "简体中文", "en": "简体中文 (Chinese)"},
    "menu_lang_en": {"zh": "English", "en": "English"},
    "menu_preview_approval": {"zh": "预览审批气泡", "en": "Preview Approval Bubble"},
    "menu_preview_highlight": {"zh": "预览任务完成高亮", "en": "Preview Completion Highlight"},
    "menu_refresh": {"zh": "立即刷新数据", "en": "Refresh Data"},
    "menu_hide": {"zh": "暂时隐藏胶囊", "en": "Hide Capsule"},
    "menu_restart": {"zh": "重启 AGY Capsule", "en": "Restart AGY Capsule"},
    "menu_quit": {"zh": "退出 AGY Capsule", "en": "Quit AGY Capsule"},
}


def tr(key: str, **kwargs: object) -> str:
    entry = STRINGS.get(key)
    if entry is None:
        return key
    template = entry.get(_active_lang) or entry.get("en") or entry.get("zh") or key
    if kwargs:
        try:
            return template.format(**kwargs)
        except Exception:
            return template
    return template
