/**
 * AGY Capsule · 灵动胶囊 侧边栏前端控制器 (Bilingual zh-CN / en)
 * Based on Gengetau/antigravity-pet
 */

(function () {
  const $ = (id) => document.getElementById(id);
  const fetcher = window.sidecar?.fetch ? window.sidecar.fetch : window.fetch.bind(window);

  const I18N = {
    zh: {
      page_title: 'AGY Capsule · 灵动胶囊',
      status_checking: '正在检测灵动胶囊状态…',
      status_online: '灵动胶囊运行中（实时热同步）',
      status_offline: '灵动胶囊未运行',
      btn_launch_init: '启动 / 唤醒',
      btn_wake: '唤醒置顶',
      btn_launch: '启动胶囊',
      github_title: '致敬开源原作：Gengetau/antigravity-pet',
      card_context: '当前会话上下文',
      waiting_session: '等待会话数据…',
      no_session_badge: '无会话',
      no_session_title: '暂无活跃会话',
      model_prefix: '当前模型：',
      last_step_prefix: ' · 最近一步：',
      unknown_model: '未知模型',
      new_chat: '新对话',
      running_prefix: '生成中 · ',
      ctx_label: '上下文占用（不含思考 token）',
      kpi_speed: '流式速率',
      kpi_cache: '缓存命中',
      pool_active: '当前',
      pool_week: '周',
      pool_other_name: '其他模型 (Claude/GPT)',
      meta_first: '首次',
      meta_last: '最近',
      meta_msgs: '我的消息',
      meta_compacted: (n) => `已压缩 ×${n}`,
      compact_title: '上下文超阈值提醒',
      compact_after: '达到',
      btn_compact_now: '立即压缩 (/compact)',
      compact_hint: '对话空闲且超阈值时桌面气泡提醒',
      compact_sending: '正在发送 /compact 指令…',
      compact_done: '已触发上下文压缩',
      compact_sent: '已发送 /compact 压缩指令',
      compact_none: '未找到可压缩的会话',
      compact_fail: '压缩失败',
      compact_req_fail: '发送压缩请求失败',
      card_settings: '灵动胶囊设置',
      field_lang: '语言 / Language',
      lang_auto: '跟随系统（Auto）',
      field_pinned: '监控会话',
      pinned_auto: '自动跟随当前活跃会话',
      pinned_badge: '已锁定会话',
      focus_live: '实时追踪',
      field_pool: '额度池显示',
      pool_opt_auto: '自动跟随当前对话（推荐）',
      pool_opt_gemini: '查看 Gemini 额度',
      pool_opt_other: '查看 Claude / GPT 额度',
      field_scale: '胶囊尺寸',
      scale_040: '超迷你（0.40x）',
      scale_047: '矢量原寸（0.47x · 推荐）',
      scale_056: '小巧（0.56x）',
      scale_068: '标准（0.68x）',
      scale_085: '大号（0.85x）',
      field_expand: '展开方式',
      expand_hover: '常态单行，悬停向下展开（推荐）',
      expand_expanded: '始终展开双行',
      expand_compact: '始终收起单行',
      chk_hud_enabled: '显示桌面灵动胶囊',
      chk_hud_locked: '锁定胶囊坐标（防误拖动）',
      chk_auto_allow_fg_sandbox: '前台沙箱命令自动放行',
      chk_auto_launch: '随插件启动自动拉起灵动胶囊',
      tips_title: '快捷手势与特性',
      tip_1: '<strong>单击上部</strong>：上下联动切换「5h / 周倒计时」↔「⚡ 消耗速率 / 上下文 Token」',
      tip_2: '<strong>双击上部</strong>：切回 Antigravity 目标窗口并清除完成高亮',
      tip_3: '<strong>悬停下部</strong>：查看完整遥测；<strong>单击下部</strong>：打开统计详表',
      tip_4: '<strong>桌面审批</strong>：切离反重力窗口或后台并行对话自动弹胶囊审批，前台交还原生审批',
      footer_default: '致敬原作 Gengetau/antigravity-pet',
      err_load: '读取灵动胶囊状态失败',
      msg_syncing: '正在同步配置…',
      err_save: '保存配置失败',
      msg_synced: '已同步，灵动胶囊约 1.2s 内应用',
      err_write: '写入配置失败',
      msg_launching: '正在启动或唤醒灵动胶囊…',
      msg_launch_ok: '已发送启动/唤醒指令',
      msg_launch_fail: (e) => `启动失败：${e || '未知错误'}`,
      err_launch_req: '启动请求异常',
      msg_opened_gh: '已打开原作者开源仓库 Gengetau/antigravity-pet',
      err_open_gh: '打开仓库链接失败',
      focus: {
        hook: 'Hook 实时锁定',
        host: '侧边栏会话绑定',
        view: '当前浏览标签',
        input: '最近发送输入',
        running: '正在生成',
        recent: '最近活动会话',
        project_empty: '新项目空白会话',
      },
    },
    en: {
      page_title: 'AGY Capsule',
      status_checking: 'Checking capsule status…',
      status_online: 'Capsule running (live sync)',
      status_offline: 'Capsule not running',
      btn_launch_init: 'Launch / Wake',
      btn_wake: 'Bring to Front',
      btn_launch: 'Launch Capsule',
      github_title: 'Inspired by Gengetau/antigravity-pet',
      card_context: 'Active Session Context',
      waiting_session: 'Waiting for session data…',
      no_session_badge: 'Idle',
      no_session_title: 'No active conversation',
      model_prefix: 'Model: ',
      last_step_prefix: ' · Last step: ',
      unknown_model: 'Unknown model',
      new_chat: 'New chat',
      running_prefix: 'Running · ',
      ctx_label: 'Context usage (excl. thinking tokens)',
      kpi_speed: 'Speed',
      kpi_cache: 'Cache Hit',
      pool_active: 'Active',
      pool_week: 'Week',
      pool_other_name: 'Other Models (Claude/GPT)',
      meta_first: 'First',
      meta_last: 'Last',
      meta_msgs: 'My Msgs',
      meta_compacted: (n) => `Compacted ×${n}`,
      compact_title: 'Context Threshold Alert',
      compact_after: 'At',
      btn_compact_now: 'Compact Now (/compact)',
      compact_hint: 'Shows desktop alert once when idle above threshold',
      compact_sending: 'Sending /compact…',
      compact_done: 'Triggered /compact',
      compact_sent: 'Sent /compact command',
      compact_none: 'No active conversation to compact',
      compact_fail: 'Compact failed',
      compact_req_fail: 'Failed to send compact request',
      card_settings: 'Capsule Settings',
      field_lang: 'Language / 语言',
      lang_auto: 'Auto (System)',
      field_pinned: 'Monitor Chat',
      pinned_auto: 'Auto-follow active conversation',
      pinned_badge: 'Pinned',
      focus_live: 'Live',
      field_pool: 'Quota Pool',
      pool_opt_auto: 'Auto-follow active chat (Recommended)',
      pool_opt_gemini: 'Show Gemini quota',
      pool_opt_other: 'Show Claude / GPT quota',
      field_scale: 'Capsule Size',
      scale_040: 'Tiny (0.40x)',
      scale_047: 'Vector Native (0.47x · Recommended)',
      scale_056: 'Compact (0.56x)',
      scale_068: 'Standard (0.68x)',
      scale_085: 'Large (0.85x)',
      field_expand: 'Expand Mode',
      expand_hover: 'Hover to expand drawer (Recommended)',
      expand_expanded: 'Always expanded',
      expand_compact: 'Always compact',
      chk_hud_enabled: 'Show floating desktop capsule',
      chk_hud_locked: 'Lock capsule position',
      chk_auto_allow_fg_sandbox: 'Auto-allow foreground sandbox commands',
      chk_auto_launch: 'Auto-launch capsule with plugin',
      tips_title: 'Gestures & Features',
      tip_1: '<strong>Click top</strong>: toggle 5h/Weekly countdown ↔ ⚡ tok/s & context tokens',
      tip_2: '<strong>Double-click top</strong>: focus target Antigravity chat & clear highlight',
      tip_3: '<strong>Hover bottom</strong>: full telemetry tooltip; <strong>Click bottom</strong>: Token Meter',
      tip_4: '<strong>Desktop Approval</strong>: pops above fullscreen/background chats; yields to native chat in foreground',
      footer_default: 'Based on Gengetau/antigravity-pet',
      err_load: 'Failed to load capsule status',
      msg_syncing: 'Syncing config…',
      err_save: 'Failed to save config',
      msg_synced: 'Synced — capsule applies within ~1.2s',
      err_write: 'Failed to write config',
      msg_launching: 'Launching or waking capsule…',
      msg_launch_ok: 'Launch / wake command sent',
      msg_launch_fail: (e) => `Launch failed: ${e || 'unknown error'}`,
      err_launch_req: 'Launch request error',
      msg_opened_gh: 'Opened repository Gengetau/antigravity-pet',
      err_open_gh: 'Failed to open repository link',
      focus: {
        hook: 'Hook locked',
        host: 'Sidebar bound',
        view: 'Active tab',
        input: 'Recent input',
        running: 'Running',
        recent: 'Recent chat',
        project_empty: 'Empty project',
      },
    },
  };

  let activeLang = (navigator.language || '').toLowerCase().startsWith('zh') ? 'zh' : 'en';
  let appliedLang = '';

  function resolveLang(pref) {
    const v = String(pref || 'auto').trim().toLowerCase();
    if (v === 'zh' || v === 'zh-cn') return 'zh';
    if (v === 'en' || v === 'en-us') return 'en';
    return (navigator.language || '').toLowerCase().startsWith('zh') ? 'zh' : 'en';
  }

  function t(key) {
    return I18N[activeLang]?.[key] ?? I18N.en[key] ?? key;
  }

  function applyStaticI18n(lang) {
    activeLang = lang;
    if (appliedLang === lang) return;
    appliedLang = lang;
    document.documentElement.lang = lang === 'en' ? 'en' : 'zh-CN';
    document.title = t('page_title');
    const ghBtn = $('btn-github');
    if (ghBtn) {
      ghBtn.title = t('github_title');
      ghBtn.setAttribute('aria-label', t('github_title'));
    }
    document.querySelectorAll('[data-i18n]').forEach((el) => {
      const key = el.getAttribute('data-i18n');
      const val = t(key);
      if (typeof val === 'string') el.textContent = val;
    });
    document.querySelectorAll('[data-i18n-html]').forEach((el) => {
      const key = el.getAttribute('data-i18n-html');
      const val = t(key);
      if (typeof val === 'string') el.innerHTML = val;
    });
  }

  function syncThemeSchemeFromBg() {
    const bg = getComputedStyle(document.documentElement).getPropertyValue('--background').trim();
    if (!bg) return;
    const probe = document.createElement('span');
    probe.style.color = bg;
    probe.style.display = 'none';
    document.body.appendChild(probe);
    const rgb = getComputedStyle(probe).color;
    probe.remove();
    const m = /rgba?\((\d+),\s*(\d+),\s*(\d+)/.exec(rgb);
    if (!m) return;
    const lum = (0.2126 * Number(m[1]) + 0.7152 * Number(m[2]) + 0.0722 * Number(m[3])) / 255;
    document.documentElement.dataset.theme = lum < 0.48 ? 'dark' : 'light';
  }

  window.addEventListener('message', (ev) => {
    if (ev.data?.type === 'theme-change') {
      requestAnimationFrame(syncThemeSchemeFromBg);
    }
  });

  function fmtTokens(n) {
    const v = Number(n || 0);
    if (v >= 1_000_000) return `${(v / 1_000_000).toFixed(2)}M`;
    if (v >= 1_000) return `${(v / 1_000).toFixed(1)}k`;
    return `${Math.round(v)}`;
  }

  function classifyWindow(bucket) {
    const text = `${bucket?.window || ''} ${bucket?.name || ''} ${bucket?.description || ''}`;
    if (/(?<!\d)5\s*h(?:ours?|rs?)?(?![a-z])|(?<!\d)5[-_ ]?hours?|five[-_ ]?hours?|PT5H|(?<!\d)18000s?(?!\d)|(?<!\d)5\s*小时/i.test(text)) {
      return '5h';
    }
    if (/week|(?<!\d)7\s*d(?:ays?)?(?![a-z])|(?<!\d)7[-_ ]?days?|seven[-_ ]?days?|P7D|P1W|(?<!\d)604800s?(?!\d)|周|(?<!\d)7\s*天|七天/i.test(text)) {
      return 'week';
    }
    return '';
  }

  function fmtShortTime(isoStr) {
    if (!isoStr) return '—';
    const ms = Date.parse(isoStr);
    if (!Number.isFinite(ms)) return '—';
    const d = new Date(ms);
    const mon = d.getMonth() + 1;
    const day = d.getDate();
    const hh = String(d.getHours()).padStart(2, '0');
    const mm = String(d.getMinutes()).padStart(2, '0');
    if (activeLang === 'en') {
      const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
      return `${months[d.getMonth()]} ${day} ${hh}:${mm}`;
    }
    return `${mon}月${day}日 ${hh}:${mm}`;
  }

  function isThirdPartyModel(modelLabel) {
    return /(claude|gpt|oss|opus|sonnet|haiku|openai|anthropic|other|\bo[134]\b)/i.test(modelLabel || '');
  }

  function pickPoolQuota(buckets, poolKind, windowKind) {
    const valid = (buckets || []).filter(
      (b) => !b.disabled && typeof b.remainingPct === 'number' && classifyWindow(b) === windowKind
    );
    const matched = valid.filter((b) => {
      const g = (b.group || '').toLowerCase();
      if (!g) return false;
      return poolKind === 'other'
        ? /(claude|gpt|other|3p|third)/.test(g) || !g.includes('gemini')
        : g.includes('gemini');
    });
    if (!matched.length) return null;
    return matched.reduce((min, cur) => (cur.remainingPct < min.remainingPct ? cur : min)).remainingPct;
  }

  let currentState = null;

  function pickScaleOption(val) {
    const num = Number(val || 0.47);
    const presets = [0.40, 0.47, 0.56, 0.68, 0.85];
    let best = presets[1];
    let bestDiff = Infinity;
    for (const p of presets) {
      const d = Math.abs(num - p);
      if (d < bestDiff) {
        bestDiff = d;
        best = p;
      }
    }
    return best.toFixed(2);
  }

  function render(state) {
    currentState = state;
    const cfg = state.capsuleConfig || {};
    applyStaticI18n(resolveLang(cfg.language));

    const dot = $('capsule-dot');
    dot.classList.toggle('online', Boolean(state.capsuleRunning));
    if (state.version) {
      $('ver-text').textContent = `v${state.version}`;
    }
    $('capsule-status-text').textContent = state.capsuleRunning ? t('status_online') : t('status_offline');
    $('btn-launch').textContent = state.capsuleRunning ? t('btn_wake') : t('btn_launch');

    $('chk-auto-compact').checked = cfg.auto_compact_enabled !== false;
    const kInput = $('inp-compact-k');
    if (kInput && document.activeElement !== kInput) {
      kInput.value = String(Math.max(50, Math.min(500, Number(cfg.auto_compact_threshold_k || 350))));
    }
    $('chk-hud-enabled').checked = cfg.hud_enabled !== false;
    $('chk-hud-locked').checked = Boolean(cfg.hud_locked);
    $('chk-auto-allow-fg-sandbox').checked = cfg.auto_allow_fg_sandbox !== false;
    $('chk-auto-launch').checked = Boolean(state.bridgeSettings?.autoLaunchCapsule);
    $('sel-lang').value = ['auto', 'zh', 'en'].includes(cfg.language) ? cfg.language : 'auto';
    $('sel-pool').value = ['auto', 'gemini', 'other'].includes(cfg.quota_pool_override) ? cfg.quota_pool_override : 'auto';
    $('sel-scale').value = pickScaleOption(cfg.capsule_scale);
    $('sel-expand').value = cfg.capsule_expand_mode || 'hover';

    const live = state.live || {};
    const tierEl = $('tier-badge');
    if (tierEl) {
      const tierName = String(live.userTierName || '').trim();
      tierEl.hidden = !tierName;
      if (tierName) tierEl.textContent = `💎 ${tierName}`;
    }
    const convs = Array.isArray(live.conversations) ? live.conversations : [];
    const pinned = cfg.pinned_conversation || '';
    const sel = $('sel-pinned');
    const options = [];
    const autoOpt = document.createElement('option');
    autoOpt.value = '';
    autoOpt.textContent = t('pinned_auto');
    options.push(autoOpt);
    for (const c of convs) {
      const opt = document.createElement('option');
      opt.value = c.conversationId;
      opt.textContent = c.title || c.conversationId.slice(0, 8);
      options.push(opt);
    }
    sel.replaceChildren(...options);
    sel.value = convs.some((c) => c.conversationId === pinned) ? pinned : '';

    const shown =
      (pinned ? convs.find((c) => c.conversationId === pinned) : null) || live.active || null;
    const g5 = pickPoolQuota(live.quotaBuckets, 'gemini', '5h');
    const gw = pickPoolQuota(live.quotaBuckets, 'gemini', 'week');
    const o5 = pickPoolQuota(live.quotaBuckets, 'other', '5h');
    const ow = pickPoolQuota(live.quotaBuckets, 'other', 'week');
    $('kpi-gemini-5h').textContent = g5 !== null ? `${g5.toFixed(0)}%` : '—';
    $('kpi-gemini-week').textContent = gw !== null ? `${gw.toFixed(0)}%` : '—';
    $('kpi-other-5h').textContent = o5 !== null ? `${o5.toFixed(0)}%` : '—';
    $('kpi-other-week').textContent = ow !== null ? `${ow.toFixed(0)}%` : '—';

    if (!shown) {
      $('focus-badge').textContent = t('no_session_badge');
      $('conv-title').textContent = t('no_session_title');
      $('conv-model').textContent = `${t('model_prefix')}—`;
      $('ctx-text').textContent = '—';
      $('ctx-bar').style.width = '0%';
      $('kpi-speed').textContent = '—';
      $('kpi-cache').textContent = '—';
      $('pool-gemini').classList.remove('active');
      $('pool-other').classList.remove('active');
      $('pool-gemini-tag').hidden = true;
      $('pool-other-tag').hidden = true;
      $('meta-first').textContent = '—';
      $('meta-last').textContent = '—';
      $('meta-msgs').textContent = '0';
      $('meta-compacted').textContent = I18N[activeLang].meta_compacted(0);
      $('meta-compacted').classList.remove('active');
    } else {
      const running = shown.status === 'CASCADE_RUN_STATUS_RUNNING';
      const activeModel = running && shown.lastStepModelLabel ? shown.lastStepModelLabel : shown.selectedModelLabel;
      const poolOverride = cfg.quota_pool_override || 'auto';
      const useOther = poolOverride === 'other' ? true : poolOverride === 'gemini' ? false : isThirdPartyModel(activeModel);
      $('pool-gemini').classList.toggle('active', !useOther);
      $('pool-other').classList.toggle('active', useOther);
      $('pool-gemini-tag').hidden = useOther;
      $('pool-other-tag').hidden = !useOther;

      const focusDict = I18N[activeLang].focus || {};
      $('focus-badge').textContent = pinned ? t('pinned_badge') : focusDict[shown.focusSource || live.focusSource] || t('focus_live');
      $('conv-title').textContent = `${running ? t('running_prefix') : ''}${shown.title || t('new_chat')}`;
      $('conv-model').textContent = `${t('model_prefix')}${activeModel || t('unknown_model')}${shown.lastStepModelLabel ? `${t('last_step_prefix')}${shown.lastStepModelLabel}` : ''}`;

      const used = Number(shown.contextUsedTokens || 0);
      const limit = Number(shown.contextLimitTokens || 524288);
      const pct = limit > 0 ? (used / limit) * 100 : 0;
      $('ctx-text').textContent = `${fmtTokens(used)} / ${fmtTokens(limit)} · ${pct.toFixed(1)}%`;
      const bar = $('ctx-bar');
      bar.style.width = `${Math.min(100, Math.max(0, pct)).toFixed(1)}%`;
      bar.classList.toggle('danger', pct >= 80);
      bar.classList.toggle('warn', pct >= 55 && pct < 80);

      const rate = running ? (shown.latestDecodeTokPerSec || shown.avgDecodeTokPerSec) : 0;
      $('kpi-speed').textContent = running && rate ? `${rate.toFixed(1)} t/s` : '0.0 t/s';
      $('kpi-cache').textContent = `${Number(shown.cacheHitRatePct || 0).toFixed(1)}%`;

      $('meta-first').textContent = fmtShortTime(shown.firstStepTime);
      $('meta-last').textContent = fmtShortTime(shown.lastModifiedTime);
      $('meta-msgs').textContent = String(Number(shown.userMessageCount || 0));
      const comp = Number(shown.compactedCount || 0);
      $('meta-compacted').textContent = I18N[activeLang].meta_compacted(comp);
      $('meta-compacted').classList.toggle('active', comp > 0);
    }

    $('last-sync').textContent = new Date().toLocaleTimeString(activeLang === 'en' ? 'en-US' : 'zh-CN', { hour12: false });
  }

  async function loadState() {
    try {
      const res = await fetcher('/api/state');
      if (!res.ok) return;
      const state = await res.json();
      render(state);
    } catch {
      $('status-msg').textContent = t('err_load');
    }
  }

  async function saveConfig(patch) {
    try {
      $('status-msg').textContent = t('msg_syncing');
      const res = await fetcher('/api/capsule/config', {
        method: 'POST',
        body: JSON.stringify(patch),
      });
      if (!res.ok) {
        $('status-msg').textContent = t('err_save');
        return;
      }
      const result = await res.json();
      if (currentState) {
        currentState.capsuleConfig = result.capsuleConfig;
        currentState.bridgeSettings = result.bridgeSettings;
        render(currentState);
      }
      $('status-msg').textContent = t('msg_synced');
    } catch {
      $('status-msg').textContent = t('err_write');
    }
  }

  let lastReportedHostCid = '';

  async function reportHostFocus(force = false) {
    const cid = String(window.sidecar?.conversationId || '').trim();
    if (!cid) return;
    if (!force && cid === lastReportedHostCid) return;
    lastReportedHostCid = cid;
    let uris = [];
    try {
      if (window.sidecar?.getWorkspaceUris) {
        uris = await window.sidecar.getWorkspaceUris();
      }
    } catch {
      uris = [];
    }
    try {
      await fetcher('/api/host-focus', {
        method: 'POST',
        body: JSON.stringify({ conversationId: cid, workspaceUris: uris, initial: force }),
      });
    } catch {
      // Non-fatal.
    }
  }

  $('btn-launch').addEventListener('click', async () => {
    $('status-msg').textContent = t('msg_launching');
    try {
      const res = await fetcher('/api/capsule/launch', { method: 'POST', body: '{}' });
      const body = await res.json();
      $('status-msg').textContent = body.ok ? t('msg_launch_ok') : I18N[activeLang].msg_launch_fail(body.error);
      setTimeout(loadState, 800);
    } catch {
      $('status-msg').textContent = t('err_launch_req');
    }
  });

  $('btn-github').addEventListener('click', async () => {
    try {
      await fetcher('/api/open-github', { method: 'POST', body: '{}' });
      $('status-msg').textContent = t('msg_opened_gh');
    } catch {
      $('status-msg').textContent = t('err_open_gh');
    }
  });

  $('chk-auto-compact').addEventListener('change', (e) => saveConfig({ auto_compact_enabled: e.target.checked }));
  const commitCompactK = () => {
    const raw = Number($('inp-compact-k').value);
    const clamped = Math.max(50, Math.min(500, Math.round(Number.isFinite(raw) ? raw : 350)));
    $('inp-compact-k').value = String(clamped);
    saveConfig({ auto_compact_threshold_k: clamped });
  };
  $('inp-compact-k').addEventListener('change', commitCompactK);
  $('inp-compact-k').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.target.blur();
      commitCompactK();
    }
  });

  $('btn-compact-now').addEventListener('click', async () => {
    const btn = $('btn-compact-now');
    const hint = $('compact-status-hint');
    btn.disabled = true;
    hint.textContent = t('compact_sending');
    try {
      const pinned = currentState?.capsuleConfig?.pinned_conversation || '';
      const activeCid = pinned || currentState?.live?.activeConversationId || '';
      const res = await fetcher('/api/capsule/compact', {
        method: 'POST',
        body: JSON.stringify({ conversationId: activeCid }),
      });
      const body = await res.json();
      hint.textContent = body.message || (body.ok ? t('compact_done') : t('compact_none'));
      $('status-msg').textContent = body.message || (body.ok ? t('compact_sent') : t('compact_fail'));
    } catch {
      hint.textContent = t('compact_req_fail');
      $('status-msg').textContent = t('compact_req_fail');
    } finally {
      setTimeout(() => {
        btn.disabled = false;
      }, 1200);
    }
  });

  $('chk-hud-enabled').addEventListener('change', (e) => saveConfig({ hud_enabled: e.target.checked }));
  $('chk-hud-locked').addEventListener('change', (e) => saveConfig({ hud_locked: e.target.checked }));
  $('chk-auto-allow-fg-sandbox').addEventListener('change', (e) => saveConfig({ auto_allow_fg_sandbox: e.target.checked }));
  $('chk-auto-launch').addEventListener('change', (e) => saveConfig({ autoLaunchCapsule: e.target.checked }));
  $('sel-lang').addEventListener('change', (e) => saveConfig({ language: e.target.value }));
  $('sel-pool').addEventListener('change', (e) => saveConfig({ quota_pool_override: e.target.value }));
  $('sel-scale').addEventListener('change', (e) => saveConfig({ capsule_scale: Number(e.target.value) }));
  $('sel-expand').addEventListener('change', (e) => saveConfig({ capsule_expand_mode: e.target.value }));
  $('sel-pinned').addEventListener('change', (e) => saveConfig({ pinned_conversation: e.target.value }));

  applyStaticI18n(activeLang);
  syncThemeSchemeFromBg();
  reportHostFocus(true).finally(loadState);
  const timer = setInterval(loadState, 2000);
  const focusTimer = setInterval(() => {
    const cid = String(window.sidecar?.conversationId || '').trim();
    if (cid && cid !== lastReportedHostCid) {
      reportHostFocus(false).finally(loadState);
    }
  }, 500);
  const onFocusBack = () => {
    if (!document.hidden) reportHostFocus(true).finally(loadState);
  };
  document.addEventListener('visibilitychange', onFocusBack);
  window.addEventListener('focus', onFocusBack);
  window.addEventListener('beforeunload', () => {
    clearInterval(timer);
    clearInterval(focusTimer);
  });
})();
