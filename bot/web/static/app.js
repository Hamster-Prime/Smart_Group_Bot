(() => {
  "use strict";

  const tg = window.Telegram?.WebApp;
  const app = document.getElementById("app");
  const content = document.getElementById("content");
  const desktopNav = document.getElementById("desktop-nav");
  const pageTitle = document.getElementById("page-title");
  const searchButton = document.getElementById("search-button");
  const settingsDialog = document.getElementById("settings-dialog");
  const dialogContent = document.getElementById("dialog-content");
  const themeButton = document.getElementById("theme-button");
  const saveButton = document.getElementById("save-button");
  const reloadButton = document.getElementById("reload-button");
  const saveState = document.getElementById("save-state");
  const sidebarStatus = document.getElementById("sidebar-status");
  const sidebar = document.querySelector(".sidebar");
  const sidebarToggle = document.getElementById("sidebar-toggle");
  const sidebarClose = document.getElementById("sidebar-close");
  const topbarActions = document.querySelector(".topbar-actions");
  const mobileSidebarMedia = window.matchMedia("(max-width: 820px)");
  const toastRegion = document.getElementById("toast-region");
  const confirmDialog = document.getElementById("confirm-dialog");
  const confirmTitle = document.getElementById("confirm-title");
  const confirmMessage = document.getElementById("confirm-message");

  const ALL_NAV_ITEMS = [
    { id: "overview", label: "运行概览", icon: "layout-dashboard", group: "" },
    { id: "groups", label: "群组设置", icon: "users", group: "群组管理" },
    { id: "access", label: "权限与封禁", icon: "user-round-cog", group: "群组管理" },
    { id: "models", label: "模型管理", icon: "boxes", group: "AI 配置" },
    { id: "prompts", label: "提示词", icon: "text-quote", group: "AI 配置" },
    { id: "bot", label: "Bot 行为", icon: "bot", group: "机器人能力" },
    { id: "safety", label: "审核与验证", icon: "shield-check", group: "机器人能力" },
    { id: "media", label: "媒体能力", icon: "audio-waveform", group: "机器人能力" },
    { id: "integrations", label: "外部服务", icon: "plug", group: "系统设置" },
    { id: "logging", label: "日志设置", icon: "scroll-text", group: "系统设置" },
  ];

  const GROUP_SECTION_NAV = [
    { key: "reply-media", label: "回复与媒体", icon: "message-circle", category: "互动与消息", hint: "回复模式、语音与媒体检索" },
    { key: "onboarding", label: "入群欢迎", icon: "user-plus", category: "互动与消息", hint: "入群验证、欢迎语与按钮" },
    { key: "automation", label: "关键词与定时", icon: "timer", category: "互动与消息", hint: "关键词回复、定时消息" },
    { key: "permissions", label: "成员权限", icon: "key-round", category: "成员与治理", hint: "日常权限、定时权限" },
    { key: "safety", label: "安全防护", icon: "shield-check", category: "成员与治理", hint: "自动巡检、爆破防护" },
    { key: "management", label: "呼叫与投票", icon: "badge-check", category: "成员与治理", hint: "呼叫管理员、投票封禁" },
    { key: "member-lists", label: "成员名单", icon: "contact-round", category: "成员与治理", hint: "警告、封禁、豁免与静默" },
    { key: "rules-memory", label: "群规与记忆", icon: "book-open-check", category: "AI 与知识", hint: "管理群规和永久记忆" },
    { key: "proactive-style", label: "主动发言与风格", icon: "sparkles", category: "AI 与知识", hint: "话题任务、风格学习" },
    { key: "model-api", label: "模型 API", icon: "server", category: "AI 与知识", hint: "模型查询、连接与超时" },
  ];

  const GROUP_SECTION_SETTING_KEYS = {
    "reply-media": ["mute_all_replies", "at_reply_mode", "av_enabled", "tts_mode"],
    "model-api": [
      "api_model_query_enabled", "api_model_query_base_url",
      "api_model_query_http_timeout_sec", "api_model_query_check_timeout_sec",
      "api_model_query_api_key_configured",
    ],
    onboarding: [
      "join_verification_enabled", "join_verification_provider", "welcome_message",
      "welcome_disable_link_preview", "welcome_buttons",
    ],
    permissions: ["default_permissions"],
    safety: [
      "patrol_enabled", "raid_guard_enabled", "raid_guard_pin_message", "raid_guard_join_threshold",
      "raid_guard_window_seconds", "raid_guard_lockdown_seconds",
      "raid_guard_lookback_seconds", "raid_guard_challenge_timeout_seconds",
    ],
    management: [
      "call_admin_enabled", "call_admin_pin_message", "call_admin_targets", "vote_ban_enabled",
      "vote_ban_pin_message",
      "vote_ban_threshold", "vote_ban_duration_seconds", "vote_ban_trigger_limit",
      "vote_ban_trigger_window_seconds",
    ],
    "proactive-style": ["proactive_enabled", "proactive_task_brief", "mimic_target_user_id", "mimic_target_user_name", "mimic_profile_text"],
  };

  const RESOURCE_TYPE_META = {
    "keyword-replies": { property: "keyword_replies", category: "automation", response: "keyword_reply", label: "关键词回复" },
    "scheduled-messages": { property: "scheduled_messages", category: "automation", response: "scheduled_message", label: "定时消息" },
    rules: { property: "rules", category: "rules-memory", response: "rule", label: "群规" },
    memories: { property: "memories", category: "rules-memory", response: "memory", label: "永久记忆" },
    warnings: { property: "warnings", category: "member-lists", response: "", label: "警告记录" },
    bans: { property: "bans", category: "member-lists", response: "ban", label: "群内封禁" },
    "moderation-exemptions": { property: "exemptions", category: "member-lists", response: "exemption", label: "审核豁免" },
    "reply-mutes": { property: "reply_mutes", category: "member-lists", response: "reply_mute", label: "回复静默" },
  };

  const ROLE_META = {
    main: { label: "主模型", icon: "message-square", parent: "", embed: false, deadlineDefault: 120 },
    vision: { label: "视觉模型", icon: "scan-eye", parent: "继承主模型", embed: false, deadlineDefault: 90 },
    decision: { label: "决策模型", icon: "route", parent: "继承主模型", embed: false, deadlineDefault: 35 },
    moderation: { label: "审核模型", icon: "shield-alert", parent: "继承决策模型", embed: false, deadlineDefault: 35 },
    compress: { label: "压缩模型", icon: "minimize-2", parent: "继承主模型", embed: false, deadlineDefault: 90 },
    embed: { label: "向量模型", icon: "binary", parent: "继承主模型", embed: true, deadlineDefault: 60 },
  };

  const PROMPT_META = {
    decision: "回复决策",
    moderation: "内容审核",
    casual: "日常对话",
    manage_intent: "管理意图",
    compress: "上下文压缩",
    skill_tools: "技能工具",
    sticker_decision: "贴纸决策",
    reply_mode: "回复模式",
    persona: "角色人格",
    proactive_topic: "主动话题",
    style_distill: "风格提炼",
  };

  const GROUP_EDITABLE_KEYS = new Set([
    "av_enabled",
    "mute_all_replies",
    "at_reply_mode",
    "join_verification_enabled",
    "join_verification_provider",
    "welcome_message",
    "welcome_disable_link_preview",
    "welcome_buttons",
    "default_permissions",
    "patrol_enabled",
    "raid_guard_enabled",
    "raid_guard_pin_message",
    "raid_guard_join_threshold",
    "raid_guard_window_seconds",
    "raid_guard_lockdown_seconds",
    "raid_guard_lookback_seconds",
    "raid_guard_challenge_timeout_seconds",
    "call_admin_enabled",
    "call_admin_pin_message",
    "call_admin_targets",
    "vote_ban_enabled",
    "vote_ban_pin_message",
    "vote_ban_threshold",
    "vote_ban_duration_seconds",
    "vote_ban_trigger_limit",
    "vote_ban_trigger_window_seconds",
    "tts_mode",
    "proactive_enabled",
    "proactive_task_brief",
    "mimic_target_user_id",
    "mimic_target_user_name",
    "mimic_profile_text",
    "api_model_query_enabled",
    "api_model_query_base_url",
    "api_model_query_http_timeout_sec",
    "api_model_query_check_timeout_sec",
  ]);

  const RAID_GUARD_GROUP_INT_FIELDS = [
    { key: "raid_guard_join_threshold", label: "触发阈值（人数）", min: 2, max: 1000 },
    { key: "raid_guard_window_seconds", label: "检测窗口（秒）", min: 5, max: 3600 },
    { key: "raid_guard_lockdown_seconds", label: "锁定时长（秒）", min: 60, max: 86400 },
    { key: "raid_guard_lookback_seconds", label: "追溯窗口（秒）", min: 0, max: 86400 },
    { key: "raid_guard_challenge_timeout_seconds", label: "质询超时（秒）", min: 60, max: 86400 },
  ];

  const VOTE_BAN_GROUP_INT_FIELDS = [
    { key: "vote_ban_threshold", label: "封禁票数阈值", min: 2, max: 1000 },
    { key: "vote_ban_duration_seconds", label: "投票有效期（秒）", min: 60, max: 86400 },
    { key: "vote_ban_trigger_limit", label: "单用户触发上限", min: 1, max: 1000 },
    { key: "vote_ban_trigger_window_seconds", label: "触发统计窗口（秒）", min: 60, max: 604800 },
  ];

  const TEMPLATE_BUTTON_STYLES = ["primary", "success", "danger"];

  const AUTO_DELETE_CATEGORY_META = [
    { key: "reply", label: "普通 AI 回复" },
    { key: "management", label: "命令与管理提示" },
    { key: "moderation", label: "审核通知" },
    { key: "media", label: "语音、音乐与贴纸" },
    { key: "proactive", label: "主动话题" },
    { key: "keyword", label: "关键词回复" },
    { key: "scheduled", label: "定时消息" },
    { key: "welcome", label: "入群欢迎" },
    { key: "call_admin", label: "呼叫管理员" },
    { key: "vote", label: "民主投票" },
  ];

  const PERMISSION_FIELD_FALLBACK = [
    ["can_send_messages", "发送文字消息"],
    ["can_send_audios", "发送音频"],
    ["can_send_documents", "发送文件"],
    ["can_send_photos", "发送图片"],
    ["can_send_videos", "发送视频"],
    ["can_send_video_notes", "发送视频消息"],
    ["can_send_voice_notes", "发送语音消息"],
    ["can_send_polls", "发送投票"],
    ["can_send_other_messages", "发送贴纸/动画/游戏"],
    ["can_add_web_page_previews", "添加链接预览"],
    ["can_react_to_messages", "添加消息反应"],
    ["can_edit_tag", "编辑成员标签"],
    ["can_change_info", "修改群组信息"],
    ["can_invite_users", "邀请用户"],
    ["can_pin_messages", "置顶消息"],
    ["can_manage_topics", "管理话题"],
  ].map(([key, label]) => ({ key, label }));

  const state = {
    session: null,
    activeTab: "overview",
    document: null,
    config: null,
    baseline: null,
    configuredSecrets: new Set(),
    secretChanges: {},
    groups: [],
    groupBaselines: new Map(),
    groupsError: "",
    loading: true,
    saving: false,
    reloadingGroups: false,
    accessMutating: false,
    immediateMutations: 0,
    groupSaving: new Set(),
    groupResources: new Map(),
    resourceViews: new Map(),
    groupResourceLoads: new Map(),
    groupResourceMutationEpochs: new Map(),
    groupPermissionLoads: new Map(),
    groupTelegramAdmins: new Map(),
    groupTemplateButtonDrafts: new Map(),
    groupApiModelQuerySecretChanges: new Map(),
    groupCardOpen: new Map(),
    groupSectionOpen: new Map(),
    groupExtraOpen: new Map(),
    groupLevel: "categories",
    groupListScroll: 0,
    resourceFormDrafts: new Map(),
    resourceFormBaselines: new Map(),
    pendingResourceCreates: new Map(),
    pendingResourceDeletes: new Map(),
    resourceDraftSequence: 0,
    permissionFields: PERMISSION_FIELD_FALLBACK,
    access: null,
    accessLoadToken: null,
    accessAdminGroup: null,
    accessSearches: {
      "global-bans": "",
      "global-exemptions": "",
    },
    promptKey: "decision",
    openModelRows: new Set(),
    listPages: new Map(),
    activeSections: new Map(),
    groupSearch: "",
    groupFilter: "all",
  };

  const LIST_PAGE_SIZE = 8;
  const RESOURCE_DRAFT_FORM_SELECTOR = [
    "[data-entry-edit-form]",
    "[data-rule-edit-form]",
    "[data-memory-edit-form]",
    '[data-resource-form][data-save-scope="deferred"]',
  ].join(", ");

  function paginate(items, key) {
    const total = items.length;
    const pages = Math.max(1, Math.ceil(total / LIST_PAGE_SIZE));
    const current = Math.min(Math.max(1, state.listPages.get(key) || 1), pages);
    const start = (current - 1) * LIST_PAGE_SIZE;
    return { slice: items.slice(start, start + LIST_PAGE_SIZE), current, pages, total };
  }

  function pagerMarkup(key, current, pages, total) {
    if (pages <= 1) return "";
    return `
      <div class="list-pager">
        <button class="mini-icon-button" type="button" data-action="list-page" data-list-key="${attr(key)}" data-page="${current - 1}"${current <= 1 ? " disabled" : ""} aria-label="上一页" title="上一页">${icon("chevron-left")}</button>
        <span>${current} / ${pages} 页 · 共 ${total} 条</span>
        <button class="mini-icon-button" type="button" data-action="list-page" data-list-key="${attr(key)}" data-page="${current + 1}"${current >= pages ? " disabled" : ""} aria-label="下一页" title="下一页">${icon("chevron-right")}</button>
      </div>`;
  }

  function paginatedRows(items, key, renderRow, emptyText = "暂无记录") {
    if (!items.length) return `<p class="field-hint">${escapeHtml(emptyText)}</p>`;
    const page = paginate(items, key);
    return page.slice.map(renderRow).join("") + pagerMarkup(key, page.current, page.pages, page.total);
  }

  function navItems() {
    return state.session?.can_manage_global
      ? ALL_NAV_ITEMS
      : ALL_NAV_ITEMS.filter(item => item.id === "groups");
  }

  class ApiError extends Error {
    constructor(message, status, body) {
      super(message);
      this.name = "ApiError";
      this.status = status;
      this.body = body;
    }
  }

  function clone(value) {
    return value == null ? value : JSON.parse(JSON.stringify(value));
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function attr(value) {
    return escapeHtml(value);
  }

  function getPath(object, path) {
    return String(path).split(".").reduce((current, key) => current?.[key], object);
  }

  function setPath(object, path, value) {
    const parts = String(path).split(".");
    const last = parts.pop();
    let current = object;
    for (const part of parts) {
      if (current[part] == null || typeof current[part] !== "object") current[part] = {};
      current = current[part];
    }
    current[last] = value;
  }

  function sameValue(left, right) {
    return JSON.stringify(left) === JSON.stringify(right);
  }

  function configDirty() {
    if (!state.config || !state.baseline) return false;
    return !sameValue(state.config, state.baseline) || Object.keys(state.secretChanges).length > 0;
  }

  function groupDirty(group) {
    const buttonDraft = state.groupTemplateButtonDrafts.get(String(group.id));
    return Boolean(buttonDraft?.error)
      || state.groupApiModelQuerySecretChanges.has(String(group.id))
      || !sameValue(group.settings, state.groupBaselines.get(String(group.id)));
  }

  function anyGroupDirty() {
    return state.groups.some(groupDirty)
      || [...state.groupTemplateButtonDrafts.values()].some(draft => Boolean(draft?.error));
  }

  function anyResourceFormDirty() {
    return state.resourceFormDrafts.size > 0
      || state.pendingResourceCreates.size > 0
      || state.pendingResourceDeletes.size > 0;
  }

  function resourceDraftType(key) {
    const parts = String(key).split(":");
    if (parts[0] === "entry" || parts[0] === "create") return parts[2] || "";
    if (parts[0] === "rule") return "rules";
    if (parts[0] === "memory") return "memories";
    return "";
  }

  function resourceDraftGroupId(key) {
    return String(key).split(":")[1] || "";
  }

  function groupResourceDraftDirty(groupId, category = "") {
    const target = String(groupId);
    const matches = operation => String(operation.groupId) === target
      && (!category || RESOURCE_TYPE_META[operation.type]?.category === category);
    return [...state.resourceFormDrafts.keys()].some(key => (
      resourceDraftGroupId(key) === target
      && (!category || RESOURCE_TYPE_META[resourceDraftType(key)]?.category === category)
    ))
      || [...state.pendingResourceCreates.values()].some(matches)
      || [...state.pendingResourceDeletes.values()].some(matches);
  }


  function hasUnsavedChanges() {
    return configDirty() || anyGroupDirty() || anyResourceFormDirty();
  }

  function restartChanges() {
    const paths = state.document?.restart_required_paths || [];
    return paths.filter(path => !sameValue(getPath(state.config, path), getPath(state.baseline, path)));
  }

  function icon(name, className = "") {
    return `<i data-lucide="${attr(name)}"${className ? ` class="${attr(className)}"` : ""}></i>`;
  }

  function refreshIcons() {
    if (!window.lucide?.createIcons || !document.querySelector("i[data-lucide]")) return;
    window.lucide.createIcons({ attrs: { "aria-hidden": "true" } });
    // Do not replace every existing SVG again on each keystroke.
    document.querySelectorAll("svg[data-lucide]").forEach(svg => svg.removeAttribute("data-lucide"));
  }

  const darkMedia = window.matchMedia("(prefers-color-scheme: dark)");
  const themeMenu = document.getElementById("theme-menu");
  const themes = { auto: "跟随系统", white: "纯白", paper: "暖色", dark: "深色" };
  let themeChoice = "auto";
  try {
    const choice = localStorage.getItem("settings-theme");
    if (Object.hasOwn(themes, choice)) themeChoice = choice;
  } catch (_) { /* storage is optional in WebViews */ }

  function applyTheme() {
    const dark = tg?.colorScheme ? tg.colorScheme === "dark" : darkMedia.matches;
    const theme = themeChoice === "auto" ? (dark ? "dark" : "white") : themeChoice;
    document.documentElement.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]').content = getComputedStyle(document.documentElement).getPropertyValue("--bg").trim();
    themeButton.innerHTML = icon(theme === "dark" ? "moon" : theme === "paper" ? "palette" : "sun");
    themeMenu.innerHTML = Object.entries(themes).map(([key, label]) =>
      `<button type="button" data-choice="${key}" aria-pressed="${themeChoice === key}"><span></span>${label}</button>`).join("");
    refreshIcons();
  }

  function toggleThemes(open) {
    themeMenu.hidden = !open;
    themeButton.setAttribute("aria-expanded", String(open));
    if (open) themeMenu.querySelector('[aria-pressed="true"]').focus();
  }

  themeButton.addEventListener("click", () => toggleThemes(themeMenu.hidden));
  themeMenu.addEventListener("click", event => {
    const option = event.target.closest("[data-choice]");
    if (!option) return;
    themeChoice = option.dataset.choice;
    try { localStorage.setItem("settings-theme", themeChoice); } catch (_) { /* session only */ }
    applyTheme();
    toggleThemes(false);
    themeButton.focus();
  });
  document.addEventListener("click", event => {
    if (!themeMenu.hidden && !themeButton.contains(event.target) && !themeMenu.contains(event.target)) toggleThemes(false);
  }, true);
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && !themeMenu.hidden) {
      toggleThemes(false);
      themeButton.focus();
    }
  });
  const compactButton = document.getElementById("sidebar-compact");
  compactButton.addEventListener("click", () => {
    const compact = app.classList.toggle("compact");
    compactButton.setAttribute("aria-expanded", String(!compact));
    compactButton.title = compact ? "展开侧栏" : "收起侧栏";
    compactButton.setAttribute("aria-label", compactButton.title);
  });
  darkMedia.addEventListener?.("change", applyTheme);
  tg?.onEvent?.("themeChanged", applyTheme);

  function telegramInit() {
    if (!tg) return;
    try {
      tg.ready();
      tg.expand();
      tg.disableVerticalSwipes?.();
    } catch (_) {
      // Older Telegram clients do not expose every WebApp method.
    }
  }

  function authHeaders(hasBody = false) {
    const headers = { Authorization: `tma ${tg?.initData || ""}` };
    if (hasBody) headers["Content-Type"] = "application/json";
    return headers;
  }

  function extractError(body, fallback) {
    const structuredError = body?.error && typeof body.error === "object" ? body.error : null;
    if (structuredError?.message) {
      const details = structuredError.details;
      if (typeof details === "string" && details.trim()) return `${structuredError.message}：${details}`;
      if (Array.isArray(details) && details.length) {
        const rendered = details.map(item => item?.message || item?.msg || String(item)).filter(Boolean).join("；");
        if (rendered) return `${structuredError.message}：${rendered}`;
      }
      return structuredError.message;
    }
    const detail = body?.detail ?? body?.error ?? body?.message;
    if (Array.isArray(detail)) {
      return detail
        .map(item => item?.msg || item?.message || String(item))
        .filter(Boolean)
        .join("；");
    }
    if (typeof detail === "string" && detail.trim()) return detail;
    return fallback;
  }

  async function apiFetch(url, options = {}) {
    const hasBody = options.body != null;
    const response = await fetch(url, {
      ...options,
      headers: { ...authHeaders(hasBody), ...(options.headers || {}) },
    });
    const text = await response.text();
    let body = null;
    if (text) {
      try {
        body = JSON.parse(text);
      } catch (_) {
        body = { message: text };
      }
    }
    if (!response.ok) {
      throw new ApiError(extractError(body, `请求失败 (${response.status})`), response.status, body);
    }
    return body;
  }

  function showToast(message, type = "success", duration = 3600) {
    const toast = document.createElement("div");
    toast.style.setProperty("--toast-duration", `${duration}ms`);
    const iconName = type === "error" ? "circle-x" : type === "warning" ? "triangle-alert" : "circle-check";
    toast.className = `toast ${type}`;
    toast.setAttribute("role", type === "error" ? "alert" : "status");
    toast.innerHTML = `${icon(iconName)}<span>${escapeHtml(message)}</span>`;
    toastRegion.appendChild(toast);
    if (toastRegion.childElementCount > 2) toastRegion.firstElementChild.remove();
    refreshIcons();
    window.setTimeout(() => toast.remove(), duration);
  }

  function askConfirmation(title, message) {
    if (!confirmDialog?.showModal) return Promise.resolve(window.confirm(message));
    confirmTitle.textContent = title;
    confirmMessage.textContent = message;
    confirmDialog.returnValue = "cancel";
    confirmDialog.showModal();
    refreshIcons();
    return new Promise(resolve => {
      confirmDialog.addEventListener("close", () => resolve(confirmDialog.returnValue === "confirm"), { once: true });
    });
  }

  function navMarkup(item) {
    return `
      <button class="nav-button${state.activeTab === item.id ? " active" : ""}" type="button" data-nav="${item.id}" title="${attr(item.label)}" aria-label="${attr(item.label)}" aria-current="${state.activeTab === item.id ? "page" : "false"}">
        ${icon(item.icon)}<span>${escapeHtml(item.label)}</span>
      </button>`;
  }

  function desktopNavMarkup(items) {
    let lastGroup = "";
    return items.map(item => {
      const heading = item.group !== lastGroup
        ? `<span class="nav-group-label">${escapeHtml(item.group)}</span>`
        : "";
      lastGroup = item.group;
      return `${heading}${navMarkup(item)}`;
    }).join("");
  }

  function updateNavigation() {
    const items = navItems();
    const active = items.find(item => item.id === state.activeTab) || items[0];
    if (desktopNav.dataset.current === active.id && desktopNav.childElementCount >= items.length
        && desktopNav.dataset.role === String(state.session?.can_manage_global)) return;
    desktopNav.dataset.current = active.id;
    desktopNav.dataset.role = String(state.session?.can_manage_global);
    desktopNav.innerHTML = desktopNavMarkup(items);
    pageTitle.textContent = active.label;
    document.title = active.label + " · Smart Group Bot";
  }

  function syncWorkspaceInteractionLock() {
    const locked = state.loading
      || state.saving
      || state.reloadingGroups
      || state.accessMutating
      || state.immediateMutations > 0;
    const drawerOpen = mobileSidebarMedia.matches && app.classList.contains("sidebar-open");
    content.inert = locked || drawerOpen;
    desktopNav.inert = locked;
    searchButton.disabled = locked || drawerOpen || !state.session || !state.config;
    topbarActions.inert = locked || drawerOpen;
    sidebarToggle.disabled = locked;
  }

  function updateChrome() {
    updateNavigation();
    app.setAttribute("aria-busy", String(state.loading || state.reloadingGroups));
    const dirty = hasUnsavedChanges();
    const restart = restartChanges();
    saveButton.hidden = !state.session;
    saveButton.disabled = !dirty
      || state.saving
      || state.loading
      || state.reloadingGroups
      || state.accessMutating
      || state.immediateMutations > 0
      || state.groupPermissionLoads.size > 0;
    reloadButton.disabled = state.saving
      || state.loading
      || state.reloadingGroups
      || state.accessMutating
      || state.immediateMutations > 0
      || state.groupSaving.size > 0;
    const saving = state.saving;
    if (saveButton.dataset.saving !== String(saving)) {
      saveButton.dataset.saving = String(saving);
      saveButton.innerHTML = saving
        ? `<span class="spinner spinner-compact"></span><span>保存中</span>`
        : `${icon("save")}<span>保存全部</span>`;
    }
    saveButton.setAttribute("aria-label", dirty ? "保存全部更改" : "保存全部");
    saveButton.title = dirty ? "保存全部更改" : "所有更改均已保存";
    const activity = saving ? "保存中" : state.loading || state.reloadingGroups ? "加载中"
      : state.accessMutating || state.immediateMutations ? "更新中" : "";
    const status = activity || (dirty ? `查看更改${restart.length ? " · 含重启项" : ""}` : "全部已保存");
    saveState.hidden = !state.session;
    saveState.disabled = !dirty || Boolean(activity);
    saveState.classList.toggle("dirty", dirty);
    saveState.title = dirty ? "查看待保存更改" : status;
    if (saveState.textContent !== status) {
      saveState.innerHTML = `${icon(activity ? "loader" : dirty ? "circle-dot" : "circle-check")}<span>${status}</span>`;
    }
    const role = state.session?.can_manage_global ? "全局管理员" : "群管理员";
    const demo = document.documentElement.dataset.demo;
    if (state.session && sidebarStatus.dataset.role !== role) {
      sidebarStatus.dataset.role = role;
      sidebarStatus.innerHTML = `<span class="admin-icon">${icon("user-round")}</span>
        <div><strong>${role}</strong><small>${demo ? "本地演示环境" : "Telegram Mini App"}</small></div>`;
    }
    syncWorkspaceInteractionLock();
    refreshIcons();
  }

  function pageHead(title, description, actions = "") {
    return `
      <div class="page-head">
        <div><h2>${escapeHtml(title)}</h2><p>${escapeHtml(description)}</p></div>
        ${actions ? `<div class="page-actions">${actions}</div>` : ""}
      </div>`;
  }

  function sectionHead(title, description = "", action = "") {
    return `
      <div class="section-heading">
        <div><h3>${escapeHtml(title)}</h3>${description ? `<p>${escapeHtml(description)}</p>` : ""}</div>
        ${action}
      </div>`;
  }

  function field(path, label, options = {}) {
    const value = getPath(state.config, path);
    const id = `field-${path.replaceAll(".", "-")}`;
    const full = options.full ? " full" : "";
    const kind = options.kind || (options.type === "number" ? "number" : "string");
    const restart = (state.document?.restart_required_paths || []).includes(path);
    const hint = options.hint || "";
    const labelRight = restart ? `<span class="badge warning">${icon("rotate-ccw")}需重启</span>` : "";
    const common = `id="${id}" data-path="${attr(path)}" data-kind="${attr(kind)}"${options.required ? " required" : ""}${options.disabled ? " disabled" : ""}`;
    let control;
    if (options.type === "select") {
      control = `<select ${common}>${(options.options || []).map(item => {
        const option = typeof item === "string" ? { value: item, label: item } : item;
        return `<option value="${attr(option.value)}"${String(value ?? "") === String(option.value) ? " selected" : ""}>${escapeHtml(option.label)}</option>`;
      }).join("")}</select>`;
    } else if (options.type === "textarea") {
      let textValue = value ?? "";
      if (kind === "json-object") {
        try {
          textValue = JSON.stringify(value && typeof value === "object" ? value : {}, null, 2);
        } catch (_error) {
          textValue = "{}";
        }
      }
      control = `<textarea ${common}${options.maxlength ? ` maxlength="${options.maxlength}"` : ""}${options.rows ? ` rows="${options.rows}"` : ""}>${escapeHtml(textValue)}</textarea>`;
    } else {
      let displayValue;
      if (kind === "array") displayValue = Array.isArray(value) ? value.join(", ") : "";
      else if (kind === "json-object") {
        try {
          displayValue = JSON.stringify(value && typeof value === "object" ? value : {}, null, 2);
        } catch (_error) {
          displayValue = "{}";
        }
      } else displayValue = value ?? "";
      const inputType = options.type === "url" ? "text" : (options.type || "text");
      control = `<input ${common} type="${attr(inputType)}" value="${attr(displayValue)}"${options.type === "url" ? " inputmode=\"url\"" : ""}${options.min != null ? ` min="${options.min}"` : ""}${options.max != null ? ` max="${options.max}"` : ""}${options.step != null ? ` step="${options.step}"` : ""}${options.maxlength ? ` maxlength="${options.maxlength}"` : ""}${options.placeholder ? ` placeholder="${attr(options.placeholder)}"` : ""}${options.list ? ` list="${attr(options.list)}"` : ""} autocomplete="off">`;
    }
    return `
      <div class="field${full}">
        <div class="field-label-row"><label class="field-label" for="${id}">${escapeHtml(label)}</label>${labelRight}</div>
        ${control}
        ${hint ? `<span class="field-hint">${escapeHtml(hint)}</span>` : ""}
      </div>`;
  }

  function toggle(path, label, hint = "", full = false) {
    const value = Boolean(getPath(state.config, path));
    const id = `field-${path.replaceAll(".", "-")}`;
    const restart = (state.document?.restart_required_paths || []).includes(path);
    return `
      <div class="toggle-field${full ? " full" : ""}">
        <div class="toggle-copy">
          <strong>${escapeHtml(label)}${restart ? ` <span class="badge warning">需重启</span>` : ""}</strong>
          ${hint ? `<small>${escapeHtml(hint)}</small>` : ""}
        </div>
        <label class="toggle" for="${id}">
          <input id="${id}" type="checkbox" data-path="${attr(path)}" data-kind="boolean" aria-label="${attr(label)}"${value ? " checked" : ""}>
          <span class="toggle-track"></span>
        </label>
      </div>`;
  }

  function secretField(path, label, hint = "") {
    const change = state.secretChanges[path];
    const configured = state.configuredSecrets.has(path);
    const clearing = change?.action === "clear";
    const replacing = change?.action === "replace";
    const status = clearing
      ? `<span class="badge danger">${icon("trash-2")}保存后清除</span>`
      : replacing
        ? `<span class="badge warning">${icon("pencil")}等待替换</span>`
        : configured
          ? `<span class="badge success">${icon("key-round")}已配置</span>`
          : `<span class="badge">未配置</span>`;
    const action = clearing
      ? `<button class="mini-icon-button" type="button" data-action="secret-undo" data-secret-path="${attr(path)}" aria-label="撤销清除" title="撤销清除">${icon("undo-2")}</button>`
      : (configured || replacing)
        ? `<button class="mini-icon-button danger" type="button" data-action="secret-clear" data-secret-path="${attr(path)}" aria-label="清除密钥" title="清除密钥">${icon("trash-2")}</button>`
        : "";
    return `
      <div class="field">
        <label class="field-label" for="secret-${attr(path)}">${escapeHtml(label)}</label>
        <div class="secret-control">
          <input type="password" id="secret-${attr(path)}" data-secret-input="${attr(path)}" value="${attr(replacing ? change.value || "" : "")}" placeholder="${configured ? "留空保留当前密钥" : "输入新密钥"}"${clearing ? " disabled" : ""} autocomplete="new-password">
          <div class="secret-status">${status}${action}</div>
        </div>
        ${hint ? `<span class="field-hint">${escapeHtml(hint)}</span>` : ""}
      </div>`;
  }

  function providerOptions(selected, allowInherit = true, inheritLabel = "继承主模型") {
    const providers = state.config.models.providers || [];
    const options = [];
    if (allowInherit) options.push({ value: "", label: inheritLabel });
    for (const provider of providers) options.push({ value: provider.name, label: provider.name });
    return options.map(item => `<option value="${attr(item.value)}"${String(selected ?? "") === item.value ? " selected" : ""}>${escapeHtml(item.label)}</option>`).join("");
  }

  function groupAvatar(group) {
    const colors = ["blue", "violet", "green", "orange", "rose", "cyan"];
    const color = colors[Math.abs(Number(group.id) || 0) % colors.length];
    const initial = Array.from(group.title.trim())[0] || "#";
    return `<span aria-hidden="true" class="group-avatar tone-${color}">${escapeHtml(initial)}</span>`;
  }

  function overviewMetric(tab, title, count, total, section = 0) {
    const meter = total > 0 ? `<progress aria-label="${attr(title)}" value="${count}" max="${total}"></progress>` : "";
    const target = tab === "secrets" ? 'id="show-key-list"' : `data-nav="${tab}" data-section="${section}"`;
    return `<button type="button" class="metric" ${target}>
      <span>${title}</span><strong>${count}</strong>${meter}
    </button>`;
  }

  function dashboardWire(groups, config) {
    if (groups.length < 2) return "";
    // A group-by-group snapshot, not a time series. Keep the path bounded on large installations.
    const shown = groups.slice(0, 30);
    const values = shown.map(({ settings: s }) => [
      s.join_verification_enabled ?? config.verification.enabled,
      s.patrol_enabled ?? config.patrol.enabled,
      s.raid_guard_enabled ?? config.raid_guard.enabled,
      s.proactive_enabled ?? config.bot.proactive_default_enabled,
      s.vote_ban_enabled ?? config.vote_ban.enabled,
      s.call_admin_enabled ?? config.call_admin.enabled,
    ].filter(Boolean).length);
    const step = 920 / (values.length - 1);
    const y = count => 96 - count * 13;
    let path = `M40 ${y(values[0])}`;
    values.slice(1).forEach((count, i) => {
      const mid = 40 + (i + .5) * step;
      path += ` C${mid} ${y(values[i])} ${mid} ${y(count)} ${40 + (i + 1) * step} ${y(count)}`;
    });
    const label = "各群启用功能数（入群验证、巡检、爆破防护、主动发言、投票封禁、呼叫管理员）";
    return `<button class="dashboard-wire" type="button" aria-label="查看各群启用的功能数" title="${attr(label)}">
      <svg viewBox="0 0 1000 110" preserveAspectRatio="none" role="img" aria-label="${attr(label)}">
        <defs>
          <linearGradient id="wire-fill" x1="0" y1="0" x2="0" y2="1">
            <stop stop-color="currentColor" stop-opacity=".2"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/>
          </linearGradient>
        </defs>
        <path fill="url(#wire-fill)" d="${path} V110 H40Z"/>
        <path d="${path}" pathLength="1" fill="none" stroke="currentColor" stroke-width="2" vector-effect="non-scaling-stroke"/>
        <path d="M960 ${y(values.at(-1))}h.01" stroke="currentColor" stroke-width="8" stroke-linecap="round" vector-effect="non-scaling-stroke"/>
      </svg>
      <span>各群启用功能数${groups.length > shown.length ? " · 前 30 个群" : ""}${icon("chevron-right")}</span>
      <template><p class="dialog-description">统计入群验证、巡检、爆破防护、主动发言、投票封禁和呼叫管理员的开关，包含继承的默认值。点击群组可直接设置。</p>
        ${shown.map((group, index) => `<button class="finder-item" type="button" data-chart-group="${attr(group.id)}">
          ${groupAvatar(group)}<span>${escapeHtml(group.title || group.id)}</span><b>${values[index]} / 6</b>${icon("chevron-right")}
        </button>`).join("")}
      </template>
    </button>`;
  }

  function overviewGroupRows(query = "") {
    const term = query.trim().toLowerCase();
    const groups = state.groups.filter(group => `${group.title} ${group.id}`.toLowerCase().includes(term));
    if (state.groupsError) return `<div class="notice danger">${icon("circle-x")}${escapeHtml(state.groupsError)}</div>`;
    if (!groups.length) return `<div class="empty-state empty-state-compact">${icon("users")}<p>${query ? "未找到匹配的群组" : "暂未授权群组"}</p>
      ${query ? "" : '<button type="button" class="text-button" data-nav="access">前往授权</button>'}</div>`;
    return groups.slice(0, 6).map(group => {
      const s = group.settings;
      const verify = s.join_verification_enabled ?? state.config.verification.enabled;
      const mode = s.mute_all_replies ? "paused" : s.at_reply_mode ? "mention" : "auto";
      const dirty = groupDirty(group) || groupResourceDraftDirty(group.id);
      return `<button type="button" class="summary-group" data-open-group="${attr(group.id)}">
        <span class="summary-name">${groupAvatar(group)}<span>
          <strong title="${attr(group.title)}">${escapeHtml(group.title || "未命名群组")}</strong>
          <small>${escapeHtml(group.id)}${dirty ? " · 待保存" : ""}</small>
        </span></span>
        <span class="reply-status ${mode}">${s.mute_all_replies ? "已暂停" : s.at_reply_mode ? "仅 @ 回复" : "智能回复"}</span>
        <span class="verify-status${verify ? " enabled" : ""}">${icon(verify ? "shield-check" : "shield-off")}${verify ? "已开启" : "已关闭"}</span>
        ${icon("chevron-right")}
      </button>`;
    }).join("") + (groups.length > 6 ? `<button type="button" data-nav="groups" class="text-button">前往群组设置查看全部</button>` : "");
  }

  function renderOverview() {
    const { config, groups, groupsError } = state;
    const { bootstrap, revision } = state.document;
    const countEnabled = (key, fallback) => groupsError ? "—" : groups.filter(group => group.settings[key] ?? fallback).length;
    const strategies = [
      ["moderation.enabled", "内容审核", "shield-check"],
      ["raid_guard.enabled", "爆破防护", "shield-alert"],
      ["call_admin.enabled", "呼叫管理员", "bell-ring"],
      ["vote_ban.enabled", "投票封禁", "vote"],
    ];
    const link = (tab, label) => `<button type="button" data-nav="${tab}" data-section="0" class="overview-link">${label}${icon("arrow-right")}</button>`;
    const paused = groups.filter(group => group.settings.mute_all_replies).length;
    const demo = document.documentElement.dataset.demo;
    return `
      <div class="dashboard-hero">
        <div class="hero-copy">
          <h2>${groupsError ? "加载异常" : "运行概览"}<span>。</span></h2>
          <p>Smart Group Bot · r${escapeHtml(revision)} · ${demo ? "本地演示" : "已连接"}</p>
          <div class="hero-links">
            <button class="primary-button" type="button" data-nav="groups">管理群组</button>
            <button class="text-button" type="button" id="bootstrap-button">查看启动参数${icon("arrow-right")}</button>
          </div>
        </div>
        <div class="hero-panel">
          <div class="hero-kicker">管理群组 <span class="badge ${groupsError ? "warning" : "success"}">${groupsError ? "加载失败" : demo ? "模拟数据" : "已加载"}</span></div>
          <strong>${groupsError ? "—" : groups.length}</strong>
          ${groupsError ? '<div class="hero-note">请重新加载群组数据</div>' : `
            <div class="hero-note">群组回复状态</div>
            ${groups.length ? `<progress aria-label="允许回复的群组" value="${groups.length - paused}" max="${groups.length}"></progress>` : ""}
            <div class="hero-legend"><span>允许回复 <b>${groups.length - paused}</b></span><span>暂停回复 <b>${paused}</b></span></div>`}
        </div>
        ${dashboardWire(groups, config)}
      </div>
      ${!bootstrap?.master_key_configured ? `
        <div class="notice">${icon("triangle-alert")}<span>未配置 CONFIG_MASTER_KEY。可以保存普通设置，不能新增或替换密钥。</span></div>` : ""}
      <div class="overview-grid">
        ${overviewMetric("safety", "入群验证 · 群组", countEnabled("join_verification_enabled", config.verification.enabled), groups.length, 1)}
        ${overviewMetric("safety", "自动巡检 · 群组", countEnabled("patrol_enabled", config.patrol.enabled), groups.length, 2)}
        ${overviewMetric("models", "模型供应商", config.models.providers.length)}
        ${overviewMetric("secrets", "已配置密钥", state.configuredSecrets.size)}
      </div>
      <div class="overview-main">
        <section class="overview-panel overview-groups">
          <header><h3>群组一览</h3>
            <button type="button" class="mini-icon-button" aria-label="查找群组" aria-expanded="false" id="find-group">${icon("search")}</button>
            ${link("groups", "全部群组")}
          </header>
          <input class="search-input" type="search" id="overview-search" placeholder="搜索群名称或 ID" aria-label="搜索群名称或 ID" hidden>
          <div class="summary-labels"><span>群组名称</span><span>回复模式</span><span>入群验证</span></div>
          <div id="overview-rows">${overviewGroupRows()}</div>
        </section>
        <section class="overview-panel overview-strategy">
          <header><h3>默认安全策略</h3>${link("safety", "详细设置")}</header>
          ${strategies.map(([path, label, glyph]) => `<label class="overview-line">
            ${icon(glyph)}${label}
            <span class="toggle"><input type="checkbox" data-path="${path}" data-kind="boolean" aria-label="${label}"${getPath(config, path) ? " checked" : ""}>
              <span class="toggle-track"></span></span>
          </label>`).join("")}
        </section>
        <section class="overview-panel overview-models">
          <header><h3>模型分配</h3>${link("models", "管理模型")}</header>
          ${["main", "vision", "decision"].map(role => {
            const model = config.models[role].model || ROLE_META[role].parent || "未指定";
            return `<button class="overview-line" type="button" data-open-model="models.${role}.model">
              ${icon(ROLE_META[role].icon)}${ROLE_META[role].label}
              <strong title="${attr(model)}">${escapeHtml(model)}</strong>
            </button>`;
          }).join("")}
        </section>
      </div>`;
  }

  function showBootstrap() {
    const { bootstrap: b, restart_required_paths: paths } = state.document;
    showSettingsDialog("启动参数", `
      <p class="dialog-description">由部署环境提供，只读。修改后需要重启 Bot。</p>
      <dl class="bootstrap-table">
        <div><dt>Mini App 公网地址</dt><dd>${escapeHtml(b.public_base_url || "未配置")}</dd></div>
        <div><dt>监听地址</dt><dd>${escapeHtml(b.listen_host || "-")}:${escapeHtml(b.listen_port ?? "-")}</dd></div>
        <div><dt>数据库</dt><dd>${escapeHtml(b.database_url || "-")}</dd></div>
        <div><dt>配置加密主密钥</dt><dd>${b.master_key_configured ? "已配置" : "未配置"}</dd></div>
      </dl>
      <h3>需要重启的设置</h3>
      <p class="dialog-description">${(paths || []).map(path => path === "bot.parse_mode" ? "消息解析格式 · bot.parse_mode" : escapeHtml(path)).join("、") || "无"}</p>
    `);
  }

  function focusModelSetting(path) {
    const key = CSS.escape(path);
    const control = content.querySelector(`[data-path="${key}"], [data-secret-input="${key}"]`)
      || content.querySelector(`[data-model-row="${key}"] > summary`);
    if (!control) return;
    for (let row = control.closest("details"); row; row = row.parentElement.closest("details")) {
      row.open = true;
    }
    control.focus({ preventScroll: true });
    control.scrollIntoView({ block: "center" });
  }

  function openModelSetting(path) {
    switchTab("models");
    focusModelSetting(path);
  }

  content.addEventListener("toggle", event => {
    const key = event.target.dataset.modelRow;
    if (!key) return;
    if (event.target.open) state.openModelRows.add(key);
    else state.openModelRows.delete(key);
  }, true);

  function providerInfo(provider) {
    const endpoint = { responses: "Responses", chat_completions: "Chat Completions" };
    return `${provider.provider || "未指定协议"} · ${endpoint[provider.chat_endpoint] || "自动识别"}${provider.stream ? " · 流式" : ""}`;
  }

  function roleInfo(roleName) {
    const { main, decision } = state.config.models;
    const role = state.config.models[roleName];
    const parent = roleName === "moderation" ? decision : main;
    const provider = role.provider || parent.provider || main.provider;
    const model = role.model.trim() || (ROLE_META[roleName].embed ? "" : parent.model.trim() || main.model.trim());
    return `${provider} / ${model || "未指定模型"}`;
  }

  function modelRowHead(path, iconName, title, description, status) {
    return `
      <details class="model-row" data-model-row="${path}"${state.openModelRows.has(path) ? " open" : ""}>
        <summary>
          <span class="model-icon">${icon(iconName)}</span>
          <strong class="model-name">${escapeHtml(title)}</strong>
          <span class="model-info">${escapeHtml(description)}</span>
          <span class="model-status">${status}</span>
          ${icon("chevron-down", "model-chevron")}
        </summary>`;
  }

  function providerKeyStatus(path) {
    if (state.secretChanges[path]?.action === "clear") return '<span class="badge danger">待清除</span>';
    if (state.secretChanges[path]?.action === "replace") return '<span class="badge warning">待替换</span>';
    return state.configuredSecrets.has(path)
      ? '<span class="badge success">已配置密钥</span>'
      : '<span class="badge">无密钥</span>';
  }

  function renderProviderCard(provider, index) {
    const secretPath = `providers.${String(provider.name || "").trim().toLowerCase()}.api_key`;
    return `
      ${modelRowHead(`models.providers.${index}`, "server", provider.name, providerInfo(provider), providerKeyStatus(secretPath))}
        <div class="model-row-body">
          <div class="field-grid">
            <div class="field">
              <label class="field-label" for="provider-name-${index}">配置名称</label>
              <input id="provider-name-${index}" type="text" value="${attr(provider.name)}" data-path="models.providers.${index}.name" data-kind="string" data-provider-index="${index}" data-provider-old-name="${attr(provider.name)}" maxlength="64" pattern="[A-Za-z0-9_\\-]+" required autocomplete="off">
              <span class="field-hint">唯一名称，仅限字母、数字、下划线和连字符。改名后需要重新填写密钥。</span>
            </div>
            <div class="field">
              <label class="field-label" for="provider-type-${index}">协议供应商</label>
              <input id="provider-type-${index}" type="text" value="${attr(provider.provider)}" data-path="models.providers.${index}.provider" data-kind="lower-string" list="provider-types" maxlength="64" required autocomplete="off">
            </div>
            <div class="field full">
              <label class="field-label" for="provider-base-${index}">API Base URL</label>
              <input id="provider-base-${index}" type="text" inputmode="url" value="${attr(provider.api_base)}" data-path="models.providers.${index}.api_base" data-kind="string" placeholder="使用供应商默认地址" autocomplete="off">
            </div>
            <div class="field">
              <label class="field-label" for="provider-endpoint-${index}">聊天接口</label>
              <select id="provider-endpoint-${index}" data-path="models.providers.${index}.chat_endpoint" data-kind="string">
                <option value="auto"${provider.chat_endpoint === "auto" ? " selected" : ""}>自动识别</option>
                <option value="chat_completions"${provider.chat_endpoint === "chat_completions" ? " selected" : ""}>Chat Completions</option>
                <option value="responses"${provider.chat_endpoint === "responses" ? " selected" : ""}>Responses</option>
              </select>
            </div>
            ${secretField(secretPath, "API Key")}
            ${toggle(`models.providers.${index}.stream`, "启用流式请求")}
            <button class="text-button danger remove-provider" type="button" data-action="remove-provider" data-index="${index}">${icon("trash-2")}删除供应商</button>
          </div>
        </div>
      </details>`;
  }

  const PARAMS_HINT = '仅用于此模型，例如 {"reasoning_effort":"low"}';

  function renderRequestParams(path) {
    const value = getPath(state.config, path);
    const invalid = typeof value === "string";
    const label = path.includes(".fallbacks.") ? "回退模型请求参数 JSON" : "主模型请求参数 JSON";
    const id = `field-${path.replaceAll(".", "-")}`;
    return `
      <details class="model-params" data-model-row="${path}"${invalid || state.openModelRows.has(path) ? " open" : ""}>
        <summary>${icon("chevron-right", "model-chevron")}${label}</summary>
        <div class="field">
          <textarea id="${id}" data-path="${path}" data-kind="json-object" spellcheck="false" rows="5" maxlength="20000"
            aria-label="${label}" aria-describedby="${id}-hint" aria-invalid="${invalid}">${escapeHtml(invalid ? value : JSON.stringify(value || {}, null, 2))}</textarea>
          <span id="${id}-hint" class="field-hint">${invalid ? "参数必须是有效的 JSON 对象" : PARAMS_HINT}</span>
        </div>
      </details>`;
  }

  function renderFallback(roleName, item, index) {
    const count = state.config.models[roleName].fallbacks.length;
    const attrs = `type="button" data-role="${roleName}" data-index="${index}"`;
    return `
      <div class="fallback-row">
        <div class="fallback-order">
          <strong>回退 ${index + 1}</strong>
          <button class="mini-icon-button" ${attrs} data-action="move-fallback" data-step="-1" aria-label="上移回退模型" title="上移"${index === 0 ? " disabled" : ""}>${icon("arrow-up")}</button>
          <button class="mini-icon-button" ${attrs} data-action="move-fallback" data-step="1" aria-label="下移回退模型" title="下移"${index === count - 1 ? " disabled" : ""}>${icon("arrow-down")}</button>
          <button class="mini-icon-button danger" ${attrs} data-action="remove-fallback" aria-label="删除回退模型" title="删除回退模型">${icon("trash-2")}</button>
        </div>
        <div class="field">
          <label class="field-label" for="fallback-provider-${roleName}-${index}">供应商</label>
          <select id="fallback-provider-${roleName}-${index}" data-path="models.${roleName}.fallbacks.${index}.provider" data-kind="string" required>
            ${providerOptions(item.provider, false)}
          </select>
        </div>
        <div class="field">
          <label class="field-label" for="fallback-model-${roleName}-${index}">模型</label>
          <input id="fallback-model-${roleName}-${index}" type="text" value="${attr(item.model)}" data-path="models.${roleName}.fallbacks.${index}.model" data-kind="string" maxlength="255" placeholder="留空沿用当前模型" autocomplete="off">
        </div>
        ${renderRequestParams(`models.${roleName}.fallbacks.${index}.request_params`)}
      </div>`;
  }

  function renderRoleCard(roleName) {
    const meta = ROLE_META[roleName];
    const role = state.config.models[roleName];
    const allowInherit = roleName !== "main";
    const count = role.fallbacks?.length || 0;
    return `
      ${modelRowHead(`models.${roleName}`, meta.icon, meta.label, roleInfo(roleName), count ? `${count} 个回退` : "无回退")}
        <div class="model-row-body">
          <div class="field-grid three">
            <div class="field">
              <label class="field-label" for="role-provider-${roleName}">供应商</label>
              <select id="role-provider-${roleName}" data-path="models.${roleName}.provider" data-kind="string"${allowInherit ? "" : " required"}>
                ${providerOptions(role.provider, allowInherit, meta.parent)}
              </select>
            </div>
            <div class="field">
              <label class="field-label" for="role-model-${roleName}">模型名称</label>
              <input id="role-model-${roleName}" type="text" value="${attr(role.model)}" data-path="models.${roleName}.model" data-kind="string" maxlength="255"${roleName === "main" || meta.embed ? " required" : ""} placeholder="${allowInherit && !meta.embed ? "留空继承上级模型" : "模型标识"}" autocomplete="off">
            </div>
            ${field(`models.${roleName}.timeout_sec`, "超时（秒）", { type: "number", min: 1, max: 600, step: 0.1, required: true })}
            ${field(`models.${roleName}.total_deadline_sec`, "总时限（秒）", { type: "number", min: 0, max: 3600, step: 0.1, required: true, hint: `含重试与回退链的整体预算，0 使用内置默认（${meta.deadlineDefault} 秒）` })}
            ${meta.embed ? "" : field(`models.${roleName}.temperature`, "采样温度", { type: "number", min: 0, max: 2, step: 0.05, required: true })}
            ${meta.embed ? "" : field(`models.${roleName}.max_tokens`, "最大输出 Token", { type: "number", min: 1, max: 2000000, step: 1, required: true })}
            ${renderRequestParams(`models.${roleName}.request_params`)}
          </div>
          <div class="subsection">
            <div class="subsection-head">
              <strong>回退顺序</strong>
              <button class="text-button" type="button" data-action="add-fallback" data-role="${roleName}">${icon("plus")}添加回退</button>
            </div>
            ${(role.fallbacks || []).map((item, index) => renderFallback(roleName, item, index)).join("") || `<span class="field-hint">未设置回退模型</span>`}
          </div>
        </div>
      </details>`;
  }

  function parseJsonObjectValue(rawValue, label = "请求参数") {
    const textValue = String(rawValue ?? "").trim();
    if (!textValue) return {};
    let parsed;
    try {
      parsed = JSON.parse(textValue);
    } catch (_error) {
      throw new Error(`${label}必须是有效 JSON`);
    }
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new Error(`${label}必须是 JSON 对象`);
    }
    return parsed;
  }

  function renderModels() {
    return `
      ${pageHead("模型路由", "分配任务模型，设置请求失败时的回退顺序。")}
      <datalist id="provider-types">
        <option value="gemini"></option><option value="openai"></option><option value="anthropic"></option><option value="openrouter"></option>
        <option value="openai_compatible"></option><option value="minimax"></option><option value="deepseek"></option><option value="moonshot"></option>
        <option value="dashscope"></option><option value="volcengine"></option><option value="xai"></option><option value="mistral"></option><option value="groq"></option>
      </datalist>
      <div class="section-stack">
        <section class="settings-section">
          ${sectionHead("供应商", "", `<button class="secondary-button" type="button" data-action="add-provider">${icon("plus")}添加供应商</button>`)}
          ${state.config.models.providers.map(renderProviderCard).join("")}
        </section>
        <section class="settings-section">
          ${sectionHead("模型角色", "未指定的供应商和模型沿用上级配置。")}
          ${Object.keys(ROLE_META).map(renderRoleCard).join("")}
        </section>
        <section class="settings-section">
          ${sectionHead("重试策略", "所有模型角色共用。")}
          <div class="field-grid three">
            ${field("models.retry_attempts", "尝试次数", { type: "number", min: 1, max: 10, step: 1, required: true })}
            ${field("models.retry_backoff_sec", "退避时间（秒）", { type: "number", min: 0, max: 60, step: 0.1, required: true })}
            ${field("models.retry_timeout_multiplier", "超时倍率", { type: "number", min: 1, max: 10, step: 0.05, required: true })}
          </div>
        </section>
      </div>`;
  }

  function advancedSettings(title, fields, columns = 2) {
    return `
      <details class="form-advanced">
        <summary>${escapeHtml(title)}<span>进阶</span>${icon("chevron-down")}</summary>
        <div class="field-grid${columns === 3 ? " three" : ""}">${fields}</div>
      </details>`;
  }

  function renderBot() {
    const hours = Array.from({ length: 24 }, (_, value) => ({
      value, label: `${String(value).padStart(2, "0")}:00`,
    }));
    const deleteCategories = new Set(state.config.bot.auto_delete_categories || []);
    const categorySeconds = state.config.bot.auto_delete_category_seconds || {};
    const categoryModes = state.config.bot.auto_delete_category_mode || {};
    const categoryRow = (value, label) => {
      const enabled = deleteCategories.has(value);
      const seconds = categorySeconds[value];
      const mode = categoryModes[value] === "button" ? "button" : "timer";
      return `
      <div class="delete-category-row">
        <label class="choice-row">
          <input type="checkbox" data-auto-delete-category="${value}"${enabled ? " checked" : ""}>
          <span>${escapeHtml(label)}</span>
        </label>
        <select class="delete-category-mode" data-auto-delete-mode="${value}" aria-label="${attr(label)}清理方式" title="定时自动删除或提供删除按钮（二选一）"${enabled ? "" : " disabled"}>
          <option value="timer"${mode === "timer" ? " selected" : ""}>自动删除</option>
          <option value="button"${mode === "button" ? " selected" : ""}>删除按钮</option>
        </select>
        <input class="delete-category-seconds" type="number" min="0" max="604800" step="1" data-auto-delete-seconds="${value}" value="${attr(seconds == null ? "" : seconds)}" placeholder="默认" aria-label="${attr(label)}自动删除秒数" title="留空使用上方全局秒数"${enabled && mode === "timer" ? "" : " disabled"}>
      </div>`;
    };
    return `
      ${pageHead("Bot 行为", "设置机器人如何回复、保留消息和主动发言。")}
      <datalist id="parse-modes"><option value="HTML"></option><option value="Markdown"></option><option value="MarkdownV2"></option></datalist>
      <div class="section-stack">
        <section class="settings-section">
          ${sectionHead("消息处理")}
          <div class="field-grid three">
            ${toggle("bot.enable_typing", "显示输入状态", "生成回复时显示「正在输入」")}
            ${toggle("bot.disable_link_preview", "关闭 AI 回复链接预览", "不显示链接对应的网页卡片")}
            <h4 class="form-subhead">回复格式与时限</h4>
            ${field("bot.parse_mode", "消息解析格式", { maxlength: 32, list: "parse-modes", placeholder: "留空发送纯文本" })}
            ${field("bot.inbound_debounce_seconds", "消息合并间隔（秒）", { type: "number", min: 0, max: 60, step: 0.1, required: true, hint: "在这段时间内收集连续消息，再统一回复" })}
            ${field("bot.reply_batch_timeout_seconds", "单次回复总时限（秒）", { type: "number", min: 5, max: 120, step: 1, required: true, hint: "包括判断、调用工具、生成和发送消息" })}
            ${toggle("bot.enable_streaming", "流式编辑消息", "边生成边更新同一条 Telegram 消息")}
            ${advancedSettings("流式更新频率", `
              ${field("bot.stream_chunk_size", "流式首段字符数", { type: "number", min: 8, max: 4096, step: 1, required: true })}
              ${field("bot.stream_edit_interval_sec", "流式编辑间隔（秒）", { type: "number", min: 0.3, max: 30, step: 0.1, required: true })}
            `)}
          </div>
        </section>
        <section class="settings-section">
          ${sectionHead("消息清理", "勾选要清理的类别。可定时删除，也可显示按钮让管理员手动删除。")}
          <div class="field-grid">
            ${field("bot.auto_delete_seconds", "默认自动删除时间（秒）", { type: "number", min: 0, max: 604800, step: 1, required: true, hint: "设为 0 时，只有单独指定时间的类别会自动删除" })}
            <h4 class="form-subhead">分类清理规则<small>秒数留空或填 0 时使用默认值</small></h4>
          </div>
          <div class="choice-grid full-width-control">
            ${AUTO_DELETE_CATEGORY_META.map(({ key, label }) => categoryRow(key, label)).join("")}
          </div>
        </section>
        <section class="settings-section">
          ${sectionHead("上下文与长期记忆", "最近的消息用于对话，较早的消息按群归档。")}
          <div class="field-grid three">
            ${toggle("bot.memory_recall_enabled", "启用长期记忆召回", "按当前问题检索本群已归档的原始消息")}
            ${toggle("bot.member_memory_enabled", "自动记住群友", "从群友自己的发言中提炼长期信息；群友可用 /mymemory 查看、删除或退出")}
            <h4 class="form-subhead">保留范围</h4>
            ${field("bot.memory_recent_messages", "近期消息条数", { type: "number", min: 50, max: 2000, step: 1, required: true, hint: "默认 500；每个群分别维护" })}
            ${field("bot.memory_retention_days", "原文保留天数", { type: "number", min: 1, max: 365, step: 1, required: true, hint: "默认 7 天，过期后按群清理" })}
            ${field("bot.memory_archive_max_messages_per_group", "每群归档上限（条）", { type: "number", min: 1000, max: 1000000, step: 1000, required: true, hint: "限制保留期内的消息总量" })}
            <h4 class="form-subhead">上下文与输出限制</h4>
            ${field("bot.decision_context_items", "决策上下文条数", { type: "number", min: 0, max: 20, step: 1, required: true })}
            ${field("bot.max_context_tokens", "最大上下文 Token", { type: "number", min: 1024, max: 2000000, step: 1, required: true })}
            ${field("bot.max_output_tokens", "全局最大输出 Token", { type: "number", min: 256, max: 2000000, step: 1, required: true })}
            ${advancedSettings("记忆召回与压缩", `
              ${field("bot.memory_recall_max_results", "召回候选条数", { type: "number", min: 1, max: 20, step: 1, required: true })}
              ${toggle("bot.memory_automatic_compaction", "兼容旧版自动压缩", "仅压缩近期对话，不删除归档原文")}
            `)}
          </div>
        </section>
        <section class="settings-section">
          ${sectionHead("主动发言")}
          <div class="field-grid">
            ${toggle("bot.proactive_default_enabled", "新群默认启用", "可在「群组设置」中单独开关和指定话题")}
            <h4 class="form-subhead">触发时间</h4>
            ${field("bot.proactive_idle_minutes", "空闲时长（分钟）", { type: "number", min: 180, max: 43200, step: 1, required: true, hint: "群聊至少空闲 180 分钟后才发起话题" })}
            ${field("bot.proactive_jitter_minutes", "随机延迟上限（分钟）", { type: "number", min: 0, max: 1440, step: 1, required: true, hint: "达到空闲时长后再随机等待，0 表示不等待" })}
            <h4 class="form-subhead">安静时段<small>按服务器本地时间，起止相同时不限制</small></h4>
            ${field("bot.proactive_quiet_hours_start", "安静时段开始", { type: "select", kind: "number", options: hours })}
            ${field("bot.proactive_quiet_hours_end", "安静时段结束", { type: "select", kind: "number", options: hours })}
            ${advancedSettings("检查与重试", `
              ${field("bot.proactive_check_interval_seconds", "检查间隔（秒）", { type: "number", min: 15, max: 3600, step: 1, required: true })}
              ${field("bot.proactive_retry_minutes", "失败重试（分钟）", { type: "number", min: 5, max: 1440, step: 1, required: true })}
            `)}
          </div>
        </section>
      </div>`;
  }

  function renderSafety() {
    return `
      ${pageHead("审核与验证", "设置全局规则。在「群组设置」中可为各群单独调整验证和防护策略。")}
      <div class="section-stack">
        <section class="settings-section">
          ${sectionHead("内容审核")}
          <div class="field-grid three">
            ${toggle("moderation.enabled", "启用内容审核", "按各群的群规审核消息")}
            <h4 class="form-subhead">封禁判定</h4>
            ${field("moderation.warn_threshold", "累计封禁阈值（次）", { type: "number", min: 1, max: 100, step: 1, required: true, hint: "仅累计命中封禁规则的次数" })}
            ${field("moderation.high_confidence_threshold", "置信度阈值（0–1）", { type: "number", min: 0, max: 1, step: 0.01, required: true, hint: "低于此值时先验证真人，不影响警告和删除规则" })}
            ${field("moderation.challenge_timeout_seconds", "封禁质询超时（秒）", { type: "number", min: 60, max: 86400, step: 1, required: true })}
            <h4 class="form-subhead">机器人白名单</h4>
            ${toggle("moderation.bot_screening_enabled", "审核其他机器人消息", "合规消息达到指定条数后自动加入白名单")}
            ${field("moderation.bot_screening_message_count", "加入白名单所需合规消息数", { type: "number", min: 1, max: 100, step: 1, required: true })}
          </div>
        </section>
        <section class="settings-section">
          ${sectionHead("入群验证")}
          <div class="field-grid">
            ${toggle("verification.enabled", "默认启用新成员验证", "新成员通过人机验证后恢复群权限")}
            ${field("verification.provider", "默认验证服务", { type: "select", options: [
              { value: "turnstile", label: "Cloudflare Turnstile" },
              { value: "hcaptcha", label: "hCaptcha" },
              { value: "turnstile_hcaptcha", label: "Turnstile + hCaptcha（双重验证）" },
            ], hint: "双重验证需配置两套密钥，成员需依次通过两项验证" })}
            ${field("verification.timeout_seconds", "验证超时（秒）", { type: "number", min: 60, max: 86400, step: 1, required: true })}
            <h4 class="form-subhead">Cloudflare Turnstile</h4>
            ${field("verification.turnstile_site_key", "Turnstile Site Key", { maxlength: 255 })}
            ${secretField("verification.turnstile_secret_key", "Turnstile Secret Key")}
            <h4 class="form-subhead">hCaptcha</h4>
            ${field("verification.hcaptcha_site_key", "hCaptcha Site Key", { maxlength: 255 })}
            ${secretField("verification.hcaptcha_secret_key", "hCaptcha Secret Key")}
            ${advancedSettings("验证状态检查", field("verification.check_interval_seconds", "状态检查间隔（秒）", { type: "number", min: 5, max: 3600, step: 0.1, required: true }))}
          </div>
        </section>
        <section class="settings-section">
          ${sectionHead("自动巡检", "每日检查成员资料。违规者会被暂时禁言，通过真人验证后恢复权限。")}
          <div class="field-grid">
            ${toggle("patrol.enabled", "默认启用自动巡检", "需先在「入群验证」中配置验证服务")}
            ${toggle("patrol.fetch_bio", "同时检查个人简介", "逐个获取成员简介，巡检耗时会增加")}
            <h4 class="form-subhead">巡检计划</h4>
            ${field("patrol.schedule_time", "每日巡检时间", { type: "time", required: true, hint: "北京时间（Asia/Shanghai）" })}
            ${field("patrol.challenge_timeout_seconds", "质询超时（秒）", { type: "number", min: 60, max: 86400, step: 1, required: true, hint: "超时未通过将被移出群聊，可重新加入" })}
            ${advancedSettings("分批与调度", `
              ${field("patrol.batch_size", "每批检查人数", { type: "number", min: 10, max: 5000, step: 1, required: true })}
              ${field("patrol.batch_pause_seconds", "批间停顿（秒）", { type: "number", min: 0, max: 600, step: 0.5, required: true })}
              ${field("patrol.check_interval_seconds", "调度检查间隔（秒）", { type: "number", min: 15, max: 3600, step: 1, required: true })}
            `, 3)}
          </div>
        </section>
        <section class="settings-section">
          ${sectionHead("呼叫管理员", "默认通知全部管理员，可在「群组设置」中指定接收人。")}
          <div class="field-grid">
            ${toggle("call_admin.enabled", "默认启用呼叫管理员", "成员发送 @admin 时通知管理员")}
            ${toggle("call_admin.pin_message", "呼叫管理员通知自动置顶", "管理员可标记已处理并取消置顶")}
            ${field("call_admin.cooldown_seconds", "呼叫冷却（秒）", { type: "number", min: 0, max: 86400, step: 1, required: true, hint: "同群两次 @admin 之间的最小间隔，防刷屏" })}
          </div>
        </section>
        <section class="settings-section">
          ${sectionHead("投票封禁", "回复消息发送 /voteban 或请 Bot 发起投票。票数达标后在本群封禁该成员，不能对管理员发起投票。")}
          <div class="field-grid">
            ${toggle("vote_ban.enabled", "默认启用民主投票封禁")}
            ${toggle("vote_ban.pin_message", "民主投票活动自动置顶", "投票完成、管理员终止或超时后取消置顶")}
            <h4 class="form-subhead">生效条件</h4>
            ${field("vote_ban.vote_threshold", "封禁票数阈值", { type: "number", min: 2, max: 1000, step: 1, required: true, hint: "含发起人自动投出的第一票" })}
            ${field("vote_ban.duration_seconds", "投票有效期（秒）", { type: "number", min: 60, max: 86400, step: 1, required: true, hint: "超时未达票数的投票自动失效" })}
            <h4 class="form-subhead">发起频率<small>命令和 AI 技能共用额度，重启后仍保留</small></h4>
            ${field("vote_ban.trigger_limit", "每人最多发起次数", { type: "number", min: 1, max: 1000, step: 1, required: true })}
            ${field("vote_ban.trigger_window_seconds", "统计时长（秒）", { type: "number", min: 60, max: 604800, step: 1, required: true })}
          </div>
        </section>
        <section class="settings-section">
          ${sectionHead("爆破防护", "短时间内大量成员加入时自动锁群。锁定期间移出新成员，但不封禁。")}
          <div class="field-grid three">
            ${toggle("raid_guard.enabled", "默认启用爆破防护", "追溯质询需要先配置真人验证服务")}
            ${toggle("raid_guard.pin_message", "爆破防护活动自动置顶", "自动或手动结束防护时取消置顶")}
            <h4 class="form-subhead">触发与锁定</h4>
            ${field("raid_guard.join_threshold", "触发阈值（人数）", { type: "number", min: 2, max: 1000, step: 1, required: true, hint: "检测窗口内加入人数达到该值即触发锁定" })}
            ${field("raid_guard.window_seconds", "检测窗口（秒）", { type: "number", min: 5, max: 3600, step: 1, required: true })}
            ${field("raid_guard.lockdown_seconds", "锁定时长（秒）", { type: "number", min: 60, max: 86400, step: 1, required: true, hint: "锁定期内的新加入会刷新锁定时间" })}
            <h4 class="form-subhead">回查近期入群成员</h4>
            ${field("raid_guard.lookback_seconds", "追溯窗口（秒）", { type: "number", min: 0, max: 86400, step: 1, required: true, hint: "锁群前这段时间内加入的成员需要验证真人" })}
            ${field("raid_guard.challenge_timeout_seconds", "质询超时（秒）", { type: "number", min: 60, max: 86400, step: 1, required: true, hint: "超时未完成质询将被移出群聊（可重新加入）" })}
          </div>
        </section>
      </div>`;
  }

  function renderMedia() {
    return `
      ${pageHead("媒体能力", "管理语音回复、媒体检索服务和备用贴纸。")}
      <div class="section-stack">
        <section class="settings-section">
          ${sectionHead("豆包 TTS", "通过豆包语音合成服务将文字转换为语音。")}
          <div class="field-grid">
            ${toggle("tts.enabled", "启用语音合成", "可在「群组设置」中为不同群选择语音回复模式")}
            <h4 class="form-subhead">服务接入</h4>
            ${field("tts.app_id", "App ID", { maxlength: 255 })}
            ${field("tts.resource_id", "Resource ID", { maxlength: 255 })}
            ${secretField("tts.app_key", "App Key")}
            ${secretField("tts.access_key", "Access Key")}
            <h4 class="form-subhead">声音风格</h4>
            ${field("tts.model", "模型", { maxlength: 255, placeholder: "使用服务默认模型" })}
            ${field("tts.speaker", "音色", { maxlength: 255, placeholder: "使用服务默认音色" })}
            ${advancedSettings("情感、语速与音量", `
              ${field("tts.emotion", "情感", { maxlength: 64, placeholder: "不指定" })}
              ${field("tts.emotion_scale", "情感强度（1–5）", { type: "number", min: 1, max: 5, step: 1, required: true })}
              ${field("tts.speech_rate", "语速调整（−100 至 100）", { type: "number", min: -100, max: 100, step: 1, required: true })}
              ${field("tts.loudness_rate", "音量调整（−100 至 100）", { type: "number", min: -100, max: 100, step: 1, required: true })}
            `)}
            ${advancedSettings("音频输出", `
              ${field("tts.audio_format", "音频格式", { maxlength: 64 })}
              ${field("tts.silence_duration_ms", "尾部静音（毫秒）", { type: "number", min: 0, max: 10000, step: 1, required: true })}
              ${field("tts.sample_rate", "采样率（Hz）", { type: "number", min: 8000, max: 192000, step: 1, required: true })}
              ${field("tts.bit_rate", "比特率（bps）", { type: "number", min: 8000, max: 512000, step: 1, required: true })}
            `)}
            ${advancedSettings("接口与请求限制", `
              ${field("tts.api_base", "API Base URL", { type: "url", maxlength: 1000, full: true })}
              ${field("tts.http_timeout_sec", "请求超时（秒）", { type: "number", min: 1, max: 300, step: 0.1, required: true })}
              ${field("tts.max_text_length", "最大文本长度（字符）", { type: "number", min: 1, max: 10000, step: 1, required: true })}
            `)}
          </div>
        </section>
        <section class="settings-section">
          ${sectionHead("音乐检索")}
          <div class="field-grid">
            ${toggle("music.enabled", "启用音乐检索", "允许音乐搜索与发送")}
            <h4 class="form-subhead">音源选择</h4>
            ${field("music.default_source", "默认音源", { maxlength: 64 })}
            ${field("music.stable_sources", "稳定音源", { kind: "array", hint: "多个音源用英文逗号分隔" })}
            <h4 class="form-subhead">服务连接</h4>
            ${field("music.base_url", "API 地址", { type: "url", maxlength: 1000, full: true })}
            ${field("music.http_timeout_sec", "请求超时（秒）", { type: "number", min: 1, max: 300, step: 0.1, required: true })}
          </div>
        </section>
        <section class="settings-section">
          ${sectionHead("AV 检索")}
          <div class="field-grid">
            ${toggle("av.enabled", "启用 AV 检索", "还可在「群组设置」中单独关闭")}
            ${field("av.http_timeout_sec", "请求超时（秒）", { type: "number", min: 1, max: 300, step: 0.1, required: true })}
            ${field("av.max_results", "最大结果数", { type: "number", min: 1, max: 100, step: 1, required: true })}
            ${advancedSettings("数据源地址", `
              ${field("av.javbus_base_url", "JavBus 地址", { type: "url", maxlength: 1000 })}
              ${field("av.madouqu_base_url", "Madouqu 地址", { type: "url", maxlength: 1000 })}
              ${field("av.dmm_base_url", "DMM 地址", { type: "url", maxlength: 1000 })}
              ${field("av.fc2_base_url", "FC2 地址", { type: "url", maxlength: 1000 })}
            `)}
          </div>
        </section>
        <section class="settings-section">
          ${sectionHead("贴纸回退", "指定 Telegram 贴纸作为备选。")}
          <div class="field-grid single">
            ${field("stickers.fallback_file_ids", "备用贴纸 File ID", { kind: "array", full: true, hint: "多个 File ID 用英文逗号分隔" })}
          </div>
        </section>
      </div>`;
  }

  function renderIntegrations() {
    return `
      ${pageHead("外部服务", "连接影片数据源，供机器人查询影片详情和评分。")}
      <div class="section-stack">
        <section class="settings-section">
          ${sectionHead("影片信息")}
          <div class="field-grid">
            ${toggle("movie_info.enabled", "启用影片信息查询", "先配置 TMDB 或 IMDb，并确保已获得适用于机器人的授权")}
            <h4 class="form-subhead">语言与地区</h4>
            ${field("movie_info.default_language", "默认语言", { maxlength: 6, placeholder: "zh-CN", required: true })}
            ${field("movie_info.default_region", "默认地区", { maxlength: 2, placeholder: "CN", required: true })}
            <h4 class="form-subhead">查询限制</h4>
            ${field("movie_info.max_results", "最大结果数", { type: "number", min: 1, max: 20, step: 1, required: true })}
            ${field("movie_info.http_timeout_sec", "单次请求超时（秒）", { type: "number", min: 1, max: 6, step: 0.1, required: true, hint: "每次请求最多等待 6 秒" })}
          </div>
        </section>
        <section class="settings-section">
          ${sectionHead("TMDB", "使用 TMDB 提供的只读访问令牌。")}
          <div class="field-grid single">
            ${secretField("movie_info.tmdb_read_access_token", "TMDB Read Access Token")}
          </div>
        </section>
        <section class="settings-section">
          ${sectionHead("IMDb", "官方实时 API 需要 AWS Data Exchange 商业订阅。")}
          <div class="field-grid three">
            <h4 class="form-subhead">数据集</h4>
            ${field("movie_info.imdb_data_set_id", "IMDb Data Set ID", { maxlength: 255 })}
            ${field("movie_info.imdb_revision_id", "IMDb Revision ID", { maxlength: 255 })}
            ${field("movie_info.imdb_asset_id", "IMDb Asset ID", { maxlength: 255 })}
          </div>
          <div class="field-grid">
            <h4 class="form-subhead">访问凭据<small>留空保留已保存的值</small></h4>
            ${secretField("movie_info.imdb_api_key", "IMDb API Key")}
            ${secretField("movie_info.imdb_aws_access_key_id", "AWS Access Key ID")}
            ${secretField("movie_info.imdb_aws_secret_access_key", "AWS Secret Access Key")}
            ${secretField("movie_info.imdb_aws_session_token", "AWS Session Token", "仅临时凭据需要填写")}
          </div>
        </section>
      </div>`;
  }

  function renderLogging() {
    const levels = [
      { value: "DEBUG", label: "DEBUG · 调试" },
      { value: "INFO", label: "INFO · 信息" },
      { value: "WARNING", label: "WARNING · 警告" },
      { value: "ERROR", label: "ERROR · 错误" },
      { value: "CRITICAL", label: "CRITICAL · 严重错误" },
    ];
    return `
      ${pageHead("日志设置", "日志级别与文件轮转策略在保存后立即生效。")}
      <div class="section-stack">
        <section class="settings-section">
          ${sectionHead("日志级别", "记录所选级别及更严重的日志。DEBUG 可能包含消息预览。")}
          <div class="field-grid three">
            ${field("logging.level", "应用日志级别", { type: "select", options: levels })}
            ${field("logging.third_party_level", "第三方日志级别", { type: "select", options: levels })}
            ${field("logging.color", "终端颜色", { type: "select", options: [
              { value: "on", label: "开启" }, { value: "off", label: "关闭" }, { value: "auto", label: "自动" },
            ] })}
          </div>
        </section>
        <section class="settings-section">
          ${sectionHead("文件输出")}
          <div class="field-grid">
            ${toggle("logging.to_file", "写入日志文件", "同时保留终端输出")}
            ${field("logging.file_path", "文件路径", { maxlength: 1000, full: true })}
            <h4 class="form-subhead">文件轮转<small>达到大小上限后开始写入新文件</small></h4>
            ${field("logging.file_max_bytes", "单文件上限（字节）", { type: "number", min: 1024, max: 10737418240, step: 1, required: true, hint: "例如 5 MiB = 5,242,880 字节" })}
            ${field("logging.file_backup_count", "保留备份数", { type: "number", min: 1, max: 100, step: 1, required: true })}
          </div>
        </section>
      </div>`;
  }

  function promptDirty(key) {
    return getPath(state.config, `prompts.${key}`) !== getPath(state.baseline, `prompts.${key}`);
  }

  function missingRulesPlaceholder() {
    const text = state.config.prompts.moderation;
    return text && !text.includes("{rules_json}");
  }

  function promptMeta(value) {
    return value
      ? `${value.split("\n").length} 行 · ${Array.from(value).length.toLocaleString("zh-CN")} 字符`
      : "使用内置默认";
  }

  function promptOptionText(key) {
    return PROMPT_META[key] + (promptDirty(key) ? " · 已修改" : "");
  }

  function renderPrompts() {
    const key = state.promptKey;
    const value = state.config.prompts[key] || "";
    return `
      ${pageHead("系统提示词", "按任务编辑模型指令。留空时使用内置提示词。")}
      <div class="prompt-layout">
        <nav class="prompt-list" aria-label="提示词列表">
          ${Object.entries(PROMPT_META).map(([promptKey, label]) => `
            <button class="prompt-button${key === promptKey ? " active" : ""}" type="button" data-action="select-prompt" data-prompt-key="${promptKey}" aria-current="${key === promptKey}">
              ${icon("file-text")}<span>${escapeHtml(label)}</span>
              <span class="prompt-dot" role="img" aria-label="已修改"${promptDirty(promptKey) ? "" : " hidden"}></span>
            </button>`).join("")}
        </nav>
        <section class="prompt-editor">
          <div class="field prompt-select">
            <select aria-label="选择提示词" data-prompt-select>
              ${Object.keys(PROMPT_META).map(name => `<option value="${name}"${key === name ? " selected" : ""}>${promptOptionText(name)}</option>`).join("")}
            </select>
          </div>
          <div class="prompt-editor-head">
            <h3>${escapeHtml(PROMPT_META[key])}</h3>
            <span class="prompt-meta" id="prompt-meta">${promptMeta(value)}</span>
            <button class="text-button" type="button" data-action="restore-prompt" title="恢复上次保存的内容"${promptDirty(key) ? "" : " disabled"}>${icon("undo-2")}撤回修改</button>
            <button class="text-button" type="button" data-action="clear-prompt" title="清空并使用内置默认"${value ? "" : " disabled"}>${icon("eraser")}用默认值</button>
          </div>
          ${key === "moderation" ? `
            <div class="prompt-rules${missingRulesPlaceholder() ? " missing" : ""}" id="prompt-rules">
              <span>用 <code>{rules_json}</code> 插入群规。其他 { 和 } 请双写。</span>
              <button class="text-button" type="button" data-action="insert-rules">插入占位符</button>
            </div>` : ""}
          <textarea data-prompt-input="${key}" aria-label="${attr(PROMPT_META[key])}提示词"${key === "moderation" ? ' aria-describedby="prompt-rules"' : ""} placeholder="使用内置提示词，输入内容以自定义…" spellcheck="false">${escapeHtml(value)}</textarea>
        </section>
      </div>`;
  }

  function normalizeGroupSettings(settings = {}) {
    return {
      av_enabled: settings.av_enabled ?? false,
      mute_all_replies: settings.mute_all_replies ?? false,
      at_reply_mode: settings.at_reply_mode ?? false,
      join_verification_enabled: settings.join_verification_enabled == null ? null : Boolean(settings.join_verification_enabled),
      join_verification_provider: ["turnstile", "hcaptcha", "turnstile_hcaptcha"].includes(settings.join_verification_provider)
        ? settings.join_verification_provider
        : null,
      welcome_message: String(settings.welcome_message || ""),
      welcome_disable_link_preview: settings.welcome_disable_link_preview !== false,
      welcome_buttons: normalizeTemplateButtons(settings.welcome_buttons),
      default_permissions: normalizeDefaultPermissions(settings.default_permissions),
      patrol_enabled: settings.patrol_enabled == null ? null : Boolean(settings.patrol_enabled),
      raid_guard_enabled: settings.raid_guard_enabled == null ? null : Boolean(settings.raid_guard_enabled),
      raid_guard_pin_message: settings.raid_guard_pin_message == null ? null : Boolean(settings.raid_guard_pin_message),
      ...Object.fromEntries(RAID_GUARD_GROUP_INT_FIELDS.map(({ key }) => [
        key,
        settings[key] == null ? null : Number(settings[key]),
      ])),
      call_admin_enabled: settings.call_admin_enabled == null ? null : Boolean(settings.call_admin_enabled),
      call_admin_pin_message: settings.call_admin_pin_message == null ? null : Boolean(settings.call_admin_pin_message),
      call_admin_targets: Array.isArray(settings.call_admin_targets)
        ? settings.call_admin_targets.map(Number).filter(value => Number.isFinite(value) && value > 0).sort((a, b) => a - b)
        : [],
      vote_ban_enabled: settings.vote_ban_enabled == null ? null : Boolean(settings.vote_ban_enabled),
      vote_ban_pin_message: settings.vote_ban_pin_message == null ? null : Boolean(settings.vote_ban_pin_message),
      ...Object.fromEntries(VOTE_BAN_GROUP_INT_FIELDS.map(({ key }) => [
        key,
        settings[key] == null ? null : Number(settings[key]),
      ])),
      tts_mode: ["off", "on", "always"].includes(settings.tts_mode) ? settings.tts_mode : "off",
      proactive_enabled: settings.proactive_enabled == null ? null : Boolean(settings.proactive_enabled),
      proactive_task_brief: String(settings.proactive_task_brief || ""),
      mimic_target_user_id: Number(settings.mimic_target_user_id || 0),
      mimic_target_user_name: String(settings.mimic_target_user_name || ""),
      mimic_profile_text: String(settings.mimic_profile_text || ""),
      mimic_sample_count: Number(settings.mimic_sample_count || 0),
      mimic_distilled_at_count: Number(settings.mimic_distilled_at_count || 0),
      api_model_query_enabled: Boolean(settings.api_model_query_enabled),
      api_model_query_base_url: String(settings.api_model_query_base_url || ""),
      api_model_query_http_timeout_sec: Number(settings.api_model_query_http_timeout_sec ?? 15),
      api_model_query_check_timeout_sec: Number(settings.api_model_query_check_timeout_sec ?? 45),
      api_model_query_api_key_configured: Boolean(settings.api_model_query_api_key_configured),
    };
  }

  function normalizeDefaultPermissions(config) {
    if (!config || typeof config !== "object" || !config.base || typeof config.base !== "object") return null;
    const fields = state.permissionFields?.length ? state.permissionFields : PERMISSION_FIELD_FALLBACK;
    const base = Object.fromEntries(fields.map(({ key }) => [key, config.base[key] === true]));
    const windows = Array.isArray(config.windows) ? config.windows.map((window, index) => ({
      id: String(window?.id || `window_${index + 1}`),
      name: String(window?.name || `时段 ${index + 1}`),
      enabled: window?.enabled !== false,
      start: String(window?.start || "23:00"),
      end: String(window?.end || "07:00"),
      days: Array.isArray(window?.days)
        ? [...new Set(window.days.map(Number).filter(day => Number.isInteger(day) && day >= 0 && day <= 6))].sort()
        : [0, 1, 2, 3, 4, 5, 6],
      priority: Number.isInteger(Number(window?.priority)) ? Number(window.priority) : 0,
      overrides: Object.fromEntries(Object.entries(window?.overrides || {})
        .filter(([key, value]) => fields.some(field => field.key === key) && typeof value === "boolean")),
    })) : [];
    return {
      version: 1,
      timezone: String(config.timezone || "Asia/Shanghai"),
      schedule_enabled: config.schedule_enabled === true,
      base,
      windows,
    };
  }

  function normalizeTemplateButtons(buttons) {
    if (!Array.isArray(buttons)) return [];
    return buttons.slice(0, 12).map((button, index) => {
      const style = String(button?.style || "").trim().toLowerCase();
      return {
        text: String(button?.text || ""),
        action: ["url", "copy", "share", "dismiss"].includes(button?.action)
          ? button.action
          : "url",
        value: String(button?.value || ""),
        row: Number.isInteger(Number(button?.row)) ? Number(button.row) : index,
        ...(TEMPLATE_BUTTON_STYLES.includes(style) ? { style } : {}),
      };
    }).filter(button => button.text);
  }

  function escapeTemplateButtonPart(value) {
    return String(value ?? "")
      .replaceAll("\\", "\\\\")
      .replaceAll("|", "\\|")
      .replaceAll("\r", "\\r")
      .replaceAll("\n", "\\n");
  }

  function splitTemplateButtonLine(line) {
    const parts = [""];
    const source = String(line ?? "");
    for (let index = 0; index < source.length; index += 1) {
      const char = source[index];
      const next = source[index + 1];
      if (char === "\\" && ["\\", "|", "n", "r"].includes(next)) {
        parts[parts.length - 1] += next === "n" ? "\n" : next === "r" ? "\r" : next;
        index += 1;
      } else if (char === "|") {
        parts.push("");
      } else {
        parts[parts.length - 1] += char;
      }
    }
    return parts;
  }

  function templateButtonsToText(buttons) {
    return normalizeTemplateButtons(buttons).map(button => {
      const parts = [button.text, button.action, button.value, Number(button.row) + 1];
      if (button.style) parts.push(button.style);
      return parts.map(escapeTemplateButtonPart).join(" | ");
    }).join("\n");
  }

  function parseTemplateButtonsText(raw) {
    const lines = String(raw || "").split(/\r?\n/).map(line => line.trim()).filter(Boolean);
    if (lines.length > 12) throw new Error("内联按钮最多 12 个");
    return lines.map((line, index) => {
      const parts = splitTemplateButtonLine(line);
      if (parts.length > 5) {
        throw new Error(`第 ${index + 1} 行包含未转义的“|”，请写成 \\|`);
      }
      while (parts.length < 5) parts.push("");
      const normalizedParts = parts.map(part => part.trim());
      const text = normalizedParts[0] || "";
      const action = (normalizedParts[1] || "url").toLowerCase();
      const value = normalizedParts[2] || "";
      const rowValue = normalizedParts[3] || String(index + 1);
      const style = (normalizedParts[4] || "").toLowerCase();
      const row = Number(rowValue) - 1;
      if (!text) throw new Error(`第 ${index + 1} 行缺少按钮名称`);
      if (text.length > 64) throw new Error(`第 ${index + 1} 行按钮名称不能超过 64 字`);
      if (!["url", "copy", "share", "dismiss"].includes(action)) {
        throw new Error(`第 ${index + 1} 行操作无效，请使用 url/copy/share/dismiss`);
      }
      if (action === "url" && !/^(https?:\/\/|tg:\/\/)/i.test(value)) {
        throw new Error(`第 ${index + 1} 行需要有效的 http(s):// 或 tg:// 链接`);
      }
      if (["copy", "share"].includes(action) && !value) {
        throw new Error(`第 ${index + 1} 行需要填写复制/分享内容`);
      }
      if (["copy", "share"].includes(action) && value.length > 256) {
        throw new Error(`第 ${index + 1} 行复制/分享内容不能超过 256 字`);
      }
      if (action === "url" && value.length > 2048) {
        throw new Error(`第 ${index + 1} 行链接不能超过 2048 字`);
      }
      if (!Number.isInteger(row) || row < 0 || row > 7) {
        throw new Error(`第 ${index + 1} 行的行号需为 1-8`);
      }
      if (style && !TEMPLATE_BUTTON_STYLES.includes(style)) {
        throw new Error(`第 ${index + 1} 行颜色无效，请使用 primary/success/danger`);
      }
      return {
        text,
        action,
        value: action === "dismiss" ? "" : value,
        row,
        ...(style ? { style } : {}),
      };
    });
  }

  function templateButtonStyleLegend() {
    return `<span class="template-button-style-legend" aria-label="按钮颜色选项">
      <span><i class="template-button-style-swatch primary"></i><code>primary</code> 蓝</span>
      <span><i class="template-button-style-swatch success"></i><code>success</code> 绿</span>
      <span><i class="template-button-style-swatch danger"></i><code>danger</code> 红</span>
    </span>`;
  }

  function groupTemplateButtonsText(group) {
    const draft = state.groupTemplateButtonDrafts.get(String(group.id));
    return draft ? draft.raw : templateButtonsToText(group.settings.welcome_buttons);
  }

  function groupToggle(group, key, label, hint = "", disabled = false) {
    const id = `group-${group.id}-${key}`;
    return `
      <div class="toggle-field">
        <div class="toggle-copy"><strong>${escapeHtml(label)}</strong>${hint ? `<small>${escapeHtml(hint)}</small>` : ""}</div>
        <label class="toggle" for="${attr(id)}">
          <input id="${attr(id)}" type="checkbox" data-group-id="${attr(group.id)}" data-group-key="${key}" data-kind="boolean" aria-label="${attr(label)}"${group.settings[key] ? " checked" : ""}${disabled ? " disabled" : ""}>
          <span class="toggle-track"></span>
        </label>
      </div>`;
  }

  function groupApiModelQuerySecretChange(groupId) {
    return state.groupApiModelQuerySecretChanges.get(String(groupId));
  }

  function groupApiModelQuerySecretConfigured(group) {
    const change = groupApiModelQuerySecretChange(group.id);
    if (change?.action === "replace") return Boolean(String(change.value || "").trim());
    if (change?.action === "clear") return false;
    return Boolean(group.settings.api_model_query_api_key_configured);
  }

  function renderGroupApiModelQuerySecretField(group, saving) {
    const change = groupApiModelQuerySecretChange(group.id);
    const configured = Boolean(group.settings.api_model_query_api_key_configured);
    const replacing = change?.action === "replace";
    const clearing = change?.action === "clear";
    const status = clearing
      ? `<span class="badge warning">等待清除</span>`
      : replacing
        ? `<span class="badge warning">等待替换</span>`
        : configured
          ? `<span class="badge success">已配置</span>`
          : `<span class="badge">未配置</span>`;
    const action = clearing || replacing
      ? `<button class="mini-icon-button" type="button" data-action="group-api-model-query-secret-undo" data-group-id="${attr(group.id)}" aria-label="${clearing ? "撤销清除" : "撤销替换"}" title="${clearing ? "撤销清除" : "撤销替换"}"${saving ? " disabled" : ""}>${icon("undo-2")}</button>`
      : configured
        ? `<button class="mini-icon-button danger" type="button" data-action="group-api-model-query-secret-clear" data-group-id="${attr(group.id)}" aria-label="清除 API Key" title="清除 API Key"${saving ? " disabled" : ""}>${icon("trash-2")}</button>`
        : "";
    const placeholder = replacing
      ? "已暂存新密钥；再次输入可替换待保存值"
      : configured
        ? "留空保留当前密钥"
        : "输入 API Key";
    return `
      <div class="field full group-api-model-query-secret">
        <label class="field-label" for="group-${attr(group.id)}-api-model-query-api-key">API Key</label>
        <div class="secret-control">
          <input id="group-${attr(group.id)}-api-model-query-api-key" type="password" data-group-api-model-query-secret-input data-group-id="${attr(group.id)}" value="" maxlength="1024" placeholder="${attr(placeholder)}" autocomplete="new-password"${clearing || saving ? " disabled" : ""}>
          <div class="secret-status">${status}${action}</div>
        </div>
        <span class="field-hint">密钥不会回显；留空会保留已保存值，清除需与关闭此功能一并保存。</span>
      </div>`;
  }

  function renderCallAdminTargets(group, saving) {
    const key = String(group.id);
    const admins = state.groupTelegramAdmins.get(key);
    if (!admins) {
      return `<button class="secondary-button" type="button" data-action="load-call-admin-targets" data-group-id="${attr(group.id)}"${saving ? " disabled" : ""}>${icon("users")}<span>加载管理员列表</span></button>
        <span class="field-hint">默认全部勾选；仅勾选部分时只 @ 勾选的管理员</span>`;
    }
    if (admins.loading) {
      return `<div class="loading-inline"><span class="spinner spinner-small"></span><span>正在加载</span></div>`;
    }
    if (admins.error) {
      return `<div class="notice danger">${icon("circle-x")}<span>${escapeHtml(admins.error)}</span></div>`;
    }
    if (!admins.items.length) {
      return `<span class="field-hint">未找到可选管理员（bot 需要在群内且能读取管理员列表）</span>`;
    }
    const selected = new Set(group.settings.call_admin_targets || []);
    const selectAll = selected.size === 0;
    return `
      <div class="call-admin-target-list">
        ${admins.items.map(admin => `
        <label class="compact-check">
          <input type="checkbox" data-call-admin-target="${attr(admin.user_id)}" data-group-id="${attr(group.id)}"${selectAll || selected.has(Number(admin.user_id)) ? " checked" : ""}${saving ? " disabled" : ""}>
          <span>${escapeHtml(admin.display_name || admin.user_id)}</span>
        </label>`).join("")}
      </div>
      <span class="field-hint">全部勾选＝@所有管理员（默认，新管理员自动包含）；仅勾选部分时只 @ 勾选的人</span>`;
  }

  function renderGroupPermissions(group, saving) {
    const loading = state.groupPermissionLoads.has(String(group.id));
    const config = group.settings.default_permissions;
    if (!config) {
      return `
        <div class="field group-permissions-editor">
          <div class="field-label-row"><span class="field-label">群默认用户权限与定时模式</span></div>
          <p class="field-hint">尚未接管此群的默认权限。先读取 Telegram 当前值，再按群配置完整权限和夜间时段。</p>
          <button class="secondary-button" type="button" data-action="load-group-permissions" data-group-id="${attr(group.id)}"${saving || loading ? " disabled" : ""}>${loading ? `<span class="spinner spinner-small"></span><span>正在读取</span>` : `${icon("download")}<span>读取当前群权限</span>`}</button>
        </div>`;
    }
    const weekdays = ["一", "二", "三", "四", "五", "六", "日"];
    const fields = state.permissionFields?.length ? state.permissionFields : PERMISSION_FIELD_FALLBACK;
    return `
      <div class="field group-permissions-editor">
        <h4>日常权限</h4>
        <div class="permission-field-grid">
          ${fields.map(({ key, label }) => `
            <label class="compact-check">
              <input type="checkbox" data-permission-control data-permission-base="${attr(key)}" data-group-id="${attr(group.id)}"${config.base[key] ? " checked" : ""}${saving ? " disabled" : ""}>
              <span>${escapeHtml(label)}</span>
            </label>`).join("")}
        </div>
        <div class="permission-editor-head">
          <div>
            <h4>定时权限</h4>
            <span class="field-hint">仅在指定时段覆盖所选权限，结束后自动恢复日常设置。</span>
          </div>
          <button class="secondary-button" type="button" data-action="add-permission-window" data-group-id="${attr(group.id)}"${saving ? " disabled" : ""}>${icon("plus")}<span>新增时段</span></button>
        </div>
        <div class="permission-config-row">
          <label class="compact-check permission-schedule-toggle">
            <input type="checkbox" data-permission-control data-permission-config="schedule_enabled" data-group-id="${attr(group.id)}"${config.schedule_enabled ? " checked" : ""}${saving ? " disabled" : ""}>
            <span>启用定时权限</span>
          </label>
          <label class="permission-timezone">时区
            <input type="text" data-permission-control data-permission-config="timezone" data-group-id="${attr(group.id)}" value="${attr(config.timezone)}" maxlength="64" required${saving ? " disabled" : ""}>
          </label>
        </div>
        <div class="permission-window-list">
          ${config.windows.map((window, index) => `
            <details class="permission-window-card" data-group-extra="${attr(groupSectionStateKey(group.id, window.id))}"${state.groupExtraOpen.get(groupSectionStateKey(group.id, window.id)) ? " open" : ""}>
              <summary><strong>${escapeHtml(window.name || `时段 ${index + 1}`)}</strong>
                <span>${escapeHtml(window.start)} – ${escapeHtml(window.end)}${window.enabled ? "" : " · 已停用"}</span>${icon("chevron-down")}</summary>
              <div class="permission-window-head">
                <span>时段设置</span>
                <button class="mini-icon-button danger" type="button" data-action="remove-permission-window" data-group-id="${attr(group.id)}" data-window-index="${index}" aria-label="删除时段" title="删除时段"${saving ? " disabled" : ""}>${icon("trash-2")}</button>
              </div>
              <div class="permission-window-fields">
                <label>名称<input type="text" data-permission-control data-permission-window-field="name" data-window-index="${index}" data-group-id="${attr(group.id)}" value="${attr(window.name)}" maxlength="80" required${saving ? " disabled" : ""}></label>
                <label>开始<input type="time" data-permission-control data-permission-window-field="start" data-window-index="${index}" data-group-id="${attr(group.id)}" value="${attr(window.start)}" required${saving ? " disabled" : ""}></label>
                <label>结束<input type="time" data-permission-control data-permission-window-field="end" data-window-index="${index}" data-group-id="${attr(group.id)}" value="${attr(window.end)}" required${saving ? " disabled" : ""}></label>
                <label>优先级<input type="number" data-permission-control data-permission-window-field="priority" data-window-kind="number" data-window-index="${index}" data-group-id="${attr(group.id)}" value="${attr(window.priority)}" min="-1000" max="1000" step="1" required${saving ? " disabled" : ""}></label>
                <label class="compact-check"><input type="checkbox" data-permission-control data-permission-window-field="enabled" data-window-kind="boolean" data-window-index="${index}" data-group-id="${attr(group.id)}"${window.enabled ? " checked" : ""}${saving ? " disabled" : ""}><span>启用时段</span></label>
              </div>
              <div class="permission-weekdays" aria-label="生效星期">
                ${weekdays.map((label, day) => `<label class="compact-check"><input type="checkbox" data-permission-control data-permission-window-day="${day}" data-window-index="${index}" data-group-id="${attr(group.id)}"${window.days.includes(day) ? " checked" : ""}${saving ? " disabled" : ""}><span>周${label}</span></label>`).join("")}
              </div>
              <div class="permission-override-grid">
                ${fields.map(({ key, label }) => {
                  const value = Object.hasOwn(window.overrides, key) ? String(window.overrides[key]) : "";
                  return `<label>${escapeHtml(label)}<select data-permission-control data-permission-window-override="${attr(key)}" data-window-index="${index}" data-group-id="${attr(group.id)}"${saving ? " disabled" : ""}><option value=""${value === "" ? " selected" : ""}>不覆盖</option><option value="true"${value === "true" ? " selected" : ""}>允许</option><option value="false"${value === "false" ? " selected" : ""}>禁止</option></select></label>`;
                }).join("")}
              </div>
            </details>`).join("") || `<p class="field-hint">暂无定时时段；可新增“23:00–07:00 禁止发送图片”等夜间模式。</p>`}
        </div>
      </div>`;
  }

  const groupNarrow = window.matchMedia("(max-width: 960px)");

  function groupSectionStateKey(groupId, sectionKey) {
    return `${String(groupId)}:${String(sectionKey)}`;
  }

  function activeGroupSection(groupId) {
    return GROUP_SECTION_NAV.find(({ key }) =>
      state.groupSectionOpen.get(groupSectionStateKey(groupId, key))) || GROUP_SECTION_NAV[0];
  }

  function groupExtra(group, key, title, body) {
    const id = groupSectionStateKey(group.id, key);
    return `<details class="group-settings-section group-advanced" data-group-extra="${attr(id)}"${state.groupExtraOpen.get(id) ? " open" : ""}>
      <summary>${escapeHtml(title)}${icon("chevron-down")}</summary>
      <div class="group-settings-grid">${body}</div>
    </details>`;
  }

  function groupSectionSettingKeys(sectionKey) {
    return GROUP_SECTION_SETTING_KEYS[sectionKey] || [];
  }

  function groupSectionDirty(group, settingKeys = []) {
    const baseline = state.groupBaselines.get(String(group.id)) || {};
    if (settingKeys.includes("welcome_buttons") && state.groupTemplateButtonDrafts.get(String(group.id))?.error) {
      return true;
    }
    if (
      settingKeys.includes("api_model_query_api_key_configured")
      && state.groupApiModelQuerySecretChanges.has(String(group.id))
    ) return true;
    return settingKeys.some(key => !sameValue(group.settings[key], baseline[key]));
  }

  function updateRenderedGroupSectionDirty(section, dirty, label = "已修改") {
    if (!section) return;
    section.classList.toggle("dirty", dirty);
    const quickButton = section.closest("[data-group-card]")?.querySelector(
      `[data-action="jump-group-section"][data-group-section="${CSS.escape(section.dataset.groupSection || "")}"]`,
    );
    quickButton?.classList.toggle("dirty", dirty);
    if (quickButton) {
      let indicator = quickButton.querySelector("small");
      if (dirty && !indicator) {
        indicator = document.createElement("small");
        indicator.textContent = "待保存";
        quickButton.querySelector(".category-arrow").before(indicator);
      } else if (!dirty && indicator) {
        indicator.remove();
      }
      quickButton.setAttribute("aria-label", `${quickButton.querySelector("span")?.textContent || "分类"}${dirty ? "，有待保存更改" : ""}`);
    }
    const meta = section.querySelector(".group-section-meta");
    let badge = meta?.querySelector("[data-group-section-dirty]");
    if (dirty && !badge && meta) {
      badge = document.createElement("span");
      badge.className = "badge warning";
      badge.dataset.groupSectionDirty = "";
      meta.append(badge);
    }
    if (badge) badge.textContent = label;
    if (!dirty && badge) badge.remove();
  }

  function renderGroupSettingsSection(group, {
    key, title, description, itemLabel, content: sectionContent,
    settingKeys = groupSectionSettingKeys(key), additionalDirty = false, dirtyLabel = "已修改",
  }) {
    const sectionId = `group-${group.id}-section-${key}`;
    const dirty = additionalDirty || groupSectionDirty(group, settingKeys);
    const current = activeGroupSection(group.id).key === key;
    return `
      <section class="group-settings-section${dirty ? " dirty" : ""}" data-group-settings-section data-group-id="${attr(group.id)}" data-group-section="${key}" data-group-setting-keys="${attr(settingKeys.join(","))}" aria-labelledby="${attr(sectionId)}-title"${current ? "" : " hidden"}>
        <header class="group-section-copy">
          <div>
            <h3 id="${attr(sectionId)}-title" tabindex="-1">${escapeHtml(title)}</h3>
            ${description ? `<p>${escapeHtml(description)}</p>` : ""}
          </div>
          <span class="group-section-meta">
            ${itemLabel ? `<span class="group-section-count">${escapeHtml(itemLabel)}</span>` : ""}
            ${dirty ? `<span class="badge warning" data-group-section-dirty>${escapeHtml(dirtyLabel)}</span>` : ""}
          </span>
        </header>
        <div class="group-settings-section-body">${sectionContent}</div>
      </section>`;
  }

  const GROUP_FILTERS = {
    all: "全部群组",
    auto: "智能回复",
    mention: "仅 @ 回复",
    paused: "暂停回复",
    dirty: "待保存",
  };

  function groupReplyMode(settings) {
    return settings.mute_all_replies ? "paused" : settings.at_reply_mode ? "mention" : "auto";
  }

  function inheritedLabel(value) {
    if (value == null) return "继承全局默认";
    const label = typeof value === "boolean" ? (value ? "开启" : "关闭") : String(value);
    return `继承全局（${escapeHtml(label)}）`;
  }

  function groupStatusMarkup(settings) {
    const replyMode = groupReplyMode(settings);
    const verified = settings.join_verification_enabled;
    const inherited = state.config.verification?.enabled;
    const verification = verified == null
      ? inherited == null ? "继承全局" : `继承 · ${inherited ? "开启" : "关闭"}`
      : verified ? "已开启" : "已关闭";
    const tts = { off: "关闭", on: "按需", always: "始终发送" }[settings.tts_mode];
    return `
      <span class="group-mode ${replyMode}">${GROUP_FILTERS[replyMode]}</span>
      <span><span class="group-mobile-label">验证：</span>${verification}</span>
      <span><span class="group-mobile-label">语音：</span>${tts}</span>`;
  }

  function groupIdentity(group) {
    const dirty = groupDirty(group) || groupResourceDraftDirty(group.id);
    return `<span class="group-identity">
      ${groupAvatar(group)}
      <span class="group-title-block"><strong title="${attr(group.title)}">${escapeHtml(group.title || "未命名群组")}</strong><small>${escapeHtml(group.id)}</small></span>
      <span class="group-marker">${dirty ? '<span class="group-save-state" role="status">待保存</span>' : ""}</span>
    </span>`;
  }

  function groupRow(group) {
    const searchText = `${group.title} ${group.id}`.toLowerCase();
    return `<article class="group-card" data-group-card data-group-id="${attr(group.id)}" data-search="${attr(searchText)}" data-mode="${groupReplyMode(group.settings)}">
      <button class="group-card-toggle" id="group-${attr(group.id)}-settings-toggle" type="button" data-action="toggle-group-card" data-group-id="${attr(group.id)}">
        ${groupIdentity(group)}
        <span class="group-status">${groupStatusMarkup(group.settings)}</span>
        ${icon("chevron-right", "group-card-chevron")}
      </button>
    </article>`;
  }

  function groupNavigation(group) {
    let heading = "";
    const active = activeGroupSection(group.id);
    return `<nav class="group-quick-nav" aria-label="群组设置分类">
      ${GROUP_SECTION_NAV.map(item => {
        const dirty = groupResourceDraftDirty(group.id, item.key) || groupSectionDirty(group, groupSectionSettingKeys(item.key));
        const start = heading !== item.category;
        heading = item.category;
        return `${start ? `<h3>${heading}</h3>` : ""}
          <button class="group-quick-nav-button${dirty ? " dirty" : ""}" type="button" data-action="jump-group-section" data-group-id="${attr(group.id)}" data-group-section="${item.key}" aria-current="${active === item ? "page" : "false"}">
            ${icon(item.icon)}<span>${item.label}</span>
            ${dirty ? "<small>待保存</small>" : ""}
            ${icon("chevron-right", "category-arrow")}
          </button>`;
      }).join("")}
    </nav>`;
  }

  function renderGroupCard(group) {
    const saving = state.saving || state.groupSaving.has(String(group.id));
    return `
      <article class="group-workspace" data-group-card data-group-id="${attr(group.id)}" data-level="${state.groupLevel}">
        <nav class="group-trail" aria-label="返回上一级">
          <button type="button" data-action="group-list">${icon("arrow-left")}全部群组</button>
          <span class="group-category-back">${icon("chevron-right")}<button type="button" data-action="group-categories">功能分类</button></span>
        </nav>
        <header class="group-context">
          <h2 tabindex="-1">${groupIdentity(group)}</h2>
          ${state.groups.length > 1 ? `<button class="group-card-toggle" type="button" data-action="switch-group" aria-haspopup="dialog" aria-expanded="false">${icon("arrow-left-right")}切换群组</button>` : ""}
        </header>
        <div class="group-card-body" id="group-${attr(group.id)}-settings-body" data-group-card-body data-group-body-rendered="true">
          ${groupNavigation(group)}
          <div class="group-settings-sections">
            ${renderGroupSettingsSection(group, {
              key: "reply-media",
              title: "回复与媒体",
              description: "选择 Bot 在这个群中的回复方式。",
              content: `
                <div class="group-settings-grid">
                  <fieldset class="reply-choices">
                    <legend>回复模式</legend>
                    <div>${[
                      ["auto", "智能回复", "由 Bot 判断是否参与对话"],
                      ["mention", "仅 @ 回复", "仅在群成员提及时回复"],
                      ["paused", "暂停回复", "停止本群的所有回复"],
                    ].map(([id, label, help]) => `
                      <label>
                        <input type="radio" name="reply-mode" data-reply-mode data-group-id="${attr(group.id)}" value="${id}"${groupReplyMode(group.settings) === id ? " checked" : ""}${saving ? " disabled" : ""}>
                        <span><strong>${label}</strong><small>${help}</small></span>
                      </label>`).join("")}</div>
                  </fieldset>
                  <h4>媒体能力</h4>
                  <div class="field group-media-row">
                    <label class="field-label" for="group-${attr(group.id)}-tts">语音模式</label>
                    <select id="group-${attr(group.id)}-tts" data-group-id="${attr(group.id)}" data-group-key="tts_mode" data-kind="string"${saving ? " disabled" : ""}>
                      <option value="off"${group.settings.tts_mode === "off" ? " selected" : ""}>关闭</option>
                      <option value="on"${group.settings.tts_mode === "on" ? " selected" : ""}>允许按需语音</option>
                      <option value="always"${group.settings.tts_mode === "always" ? " selected" : ""}>始终发送语音</option>
                    </select>
                  </div>
                  ${groupToggle(group, "av_enabled", "允许 AV 检索", "允许本群使用 AV 内容检索能力", saving)}
                </div>`,
            })}
            ${renderGroupSettingsSection(group, {
              key: "model-api",
              title: "模型 API",
              description: "仅用于本群查询和测试模型，不影响全局模型分配。",
              content: `
                <div class="group-settings-grid">
                  <div class="notice info group-api-model-query-note">
                    ${icon("info")}
                    <span>兼容 OpenAI Chat Completions API；仅允许公网 HTTPS，Base URL 填写到服务根地址或包含 <code>/v1</code> 均可。</span>
                  </div>
                  ${groupToggle(group, "api_model_query_enabled", "启用模型 API", "允许本群查询模型列表并测试指定模型", saving)}
                  <div class="field full">
                    <label class="field-label" for="group-${attr(group.id)}-api-model-query-base-url">Base URL</label>
                    <input id="group-${attr(group.id)}-api-model-query-base-url" type="url" data-group-id="${attr(group.id)}" data-group-key="api_model_query_base_url" data-kind="string" value="${attr(group.settings.api_model_query_base_url)}" maxlength="1000" placeholder="https://api.example.com 或 https://api.example.com/v1"${saving ? " disabled" : ""}>
                    <span class="field-hint">开启时必填；不能包含账号、查询参数或 URL 片段。</span>
                  </div>
                  ${renderGroupApiModelQuerySecretField(group, saving)}
                  ${groupExtra(group, "api-timeout", "连接超时设置", `
                  <div class="field">
                    <label class="field-label" for="group-${attr(group.id)}-api-model-query-http-timeout">单请求超时（秒）</label>
                    <input id="group-${attr(group.id)}-api-model-query-http-timeout" type="number" min="1" max="300" step="0.1" required data-group-id="${attr(group.id)}" data-group-key="api_model_query_http_timeout_sec" data-kind="number" value="${attr(group.settings.api_model_query_http_timeout_sec)}"${saving ? " disabled" : ""}>
                  </div>
                  <div class="field">
                    <label class="field-label" for="group-${attr(group.id)}-api-model-query-check-timeout">模型测试总超时（秒）</label>
                    <input id="group-${attr(group.id)}-api-model-query-check-timeout" type="number" min="1" max="600" step="0.1" required data-group-id="${attr(group.id)}" data-group-key="api_model_query_check_timeout_sec" data-kind="number" value="${attr(group.settings.api_model_query_check_timeout_sec)}"${saving ? " disabled" : ""}>
                  </div>
                  `)}
                </div>`,
            })}
            ${renderGroupSettingsSection(group, {
              key: "onboarding",
              title: "入群欢迎",
              description: "选择新成员的验证方式，以及他们入群后看到的内容。",
              content: `
                <div class="group-settings-grid">
                  <div class="field">
                    <label class="field-label" for="group-${attr(group.id)}-join-verification-enabled">入群验证</label>
                    <select id="group-${attr(group.id)}-join-verification-enabled" data-group-id="${attr(group.id)}" data-group-key="join_verification_enabled" data-kind="nullable-boolean"${saving ? " disabled" : ""}>
                      <option value=""${group.settings.join_verification_enabled == null ? " selected" : ""}>${inheritedLabel(state.config.verification?.enabled)}</option>
                      <option value="true"${group.settings.join_verification_enabled === true ? " selected" : ""}>开启</option>
                      <option value="false"${group.settings.join_verification_enabled === false ? " selected" : ""}>关闭</option>
                    </select>
                  </div>
                  <div class="field">
                    <label class="field-label" for="group-${attr(group.id)}-join-verification-provider">入群验证服务</label>
                    <select id="group-${attr(group.id)}-join-verification-provider" data-group-id="${attr(group.id)}" data-group-key="join_verification_provider" data-kind="nullable-string"${saving ? " disabled" : ""}>
                      <option value=""${group.settings.join_verification_provider == null ? " selected" : ""}>${inheritedLabel(state.config.verification?.provider)}</option>
                      <option value="turnstile"${group.settings.join_verification_provider === "turnstile" ? " selected" : ""}>Cloudflare Turnstile</option>
                      <option value="hcaptcha"${group.settings.join_verification_provider === "hcaptcha" ? " selected" : ""}>hCaptcha</option>
                      <option value="turnstile_hcaptcha"${group.settings.join_verification_provider === "turnstile_hcaptcha" ? " selected" : ""}>Turnstile + hCaptcha（双重验证）</option>
                    </select>
                  </div>
                  <h4>欢迎消息</h4>
                  <div class="field welcome-message">
                    <label class="field-label" for="group-${attr(group.id)}-welcome">入群欢迎语</label>
                    <textarea id="group-${attr(group.id)}-welcome" data-group-id="${attr(group.id)}" data-group-key="welcome_message" data-kind="string" maxlength="4000" placeholder="留空不发送欢迎语；支持换行和 Markdown；{name} 为名称，{mention} 为可点击提及"${saving ? " disabled" : ""}>${escapeHtml(group.settings.welcome_message)}</textarea>
                    <span class="field-hint">留空不发送。支持 Markdown、{name} 名称和 {mention} 提及；开启入群验证后仅在验证通过时发送。</span>
                  </div>
                  ${groupToggle(group, "welcome_disable_link_preview", "关闭欢迎语链接预览", "开启后不生成网页链接预览卡片", saving)}
                  ${groupExtra(group, "welcome-buttons", "欢迎语按钮设置", `
                  <div class="field welcome-buttons">
                    <label class="field-label" for="group-${attr(group.id)}-welcome-buttons">欢迎语内联按钮</label>
                    <textarea id="group-${attr(group.id)}-welcome-buttons" data-template-buttons data-group-id="${attr(group.id)}" data-group-key="welcome_buttons" maxlength="30000" placeholder="每行：按钮名 | 操作 | 内容 | 行号 | 颜色（可选）&#10;官网 | url | https://example.com | 1 | primary&#10;复制群规 | copy | 群规文本 | 1 | success&#10;管理员删除 | dismiss | | 2 | danger"${saving ? " disabled" : ""}>${escapeHtml(groupTemplateButtonsText(group))}</textarea>
                    <span class="field-hint">操作：url 跳转、copy 复制、share 分享、dismiss 管理员删除；相同行号横向排列。内容中的 |、换行和反斜杠分别写成 \\|、\\n、\\\\。${templateButtonStyleLegend()}</span>
                  </div>
                  `)}
                </div>`,
            })}
            ${renderGroupSettingsSection(group, {
              key: "permissions",
              title: "成员权限与时段",
              description: "默认群权限与按时段覆盖的夜间模式",
              content: `<div class="group-settings-grid">${renderGroupPermissions(group, saving)}</div>`,
            })}
            ${renderGroupSettingsSection(group, {
              key: "safety",
              title: "安全防护",
              description: "定期检查成员资料，并限制短时间内大量新成员加入。",
              content: `
                <div class="group-settings-grid">
                  <div class="field full">
                    <label class="field-label" for="group-${attr(group.id)}-patrol-enabled">自动巡检</label>
                    <div class="input-with-action">
                    <select id="group-${attr(group.id)}-patrol-enabled" data-group-id="${attr(group.id)}" data-group-key="patrol_enabled" data-kind="nullable-boolean"${saving ? " disabled" : ""}>
                      <option value=""${group.settings.patrol_enabled == null ? " selected" : ""}>${inheritedLabel(state.config.patrol?.enabled)}</option>
                      <option value="true"${group.settings.patrol_enabled === true ? " selected" : ""}>开启</option>
                      <option value="false"${group.settings.patrol_enabled === false ? " selected" : ""}>关闭</option>
                    </select>
                    <button class="secondary-button patrol-trigger" type="button" data-action="trigger-patrol" data-group-id="${attr(group.id)}"${saving ? " disabled" : ""}>
                      ${icon("radar")}<span>立即巡检</span>
                    </button>
                    </div>
                    <span class="field-hint">巡检按全局时间执行。手动巡检确认后立即开始。</span>
                  </div>
                  <h4>爆破防护</h4>
                  <div class="field">
                    <label class="field-label" for="group-${attr(group.id)}-raid-guard-enabled">自动锁群</label>
                    <select id="group-${attr(group.id)}-raid-guard-enabled" data-group-id="${attr(group.id)}" data-group-key="raid_guard_enabled" data-kind="nullable-boolean"${saving ? " disabled" : ""}>
                      <option value=""${group.settings.raid_guard_enabled == null ? " selected" : ""}>${inheritedLabel(state.config.raid_guard?.enabled)}</option>
                      <option value="true"${group.settings.raid_guard_enabled === true ? " selected" : ""}>开启</option>
                      <option value="false"${group.settings.raid_guard_enabled === false ? " selected" : ""}>关闭</option>
                    </select>
                    <span class="field-hint">锁群阈值与超时可在下方逐群覆盖</span>
                  </div>
                  <div class="field">
                    <label class="field-label" for="group-${attr(group.id)}-raid-guard-pin-message">爆破防护活动自动置顶</label>
                    <select id="group-${attr(group.id)}-raid-guard-pin-message" data-group-id="${attr(group.id)}" data-group-key="raid_guard_pin_message" data-kind="nullable-boolean"${saving ? " disabled" : ""}>
                      <option value=""${group.settings.raid_guard_pin_message == null ? " selected" : ""}>${inheritedLabel(state.config.raid_guard?.pin_message)}</option>
                      <option value="true"${group.settings.raid_guard_pin_message === true ? " selected" : ""}>开启</option>
                      <option value="false"${group.settings.raid_guard_pin_message === false ? " selected" : ""}>关闭</option>
                    </select>
                    <span class="field-hint">触发防护时置顶通知，自动或手动结束防护时取消置顶</span>
                  </div>
                  ${groupExtra(group, "raid-guard", "锁群阈值与超时设置", `
                  ${RAID_GUARD_GROUP_INT_FIELDS.map(({ key, label, min, max }) => `
                  <div class="field">
                    <label class="field-label" for="group-${attr(group.id)}-${key.replaceAll("_", "-")}">${escapeHtml(label)}</label>
                    <input id="group-${attr(group.id)}-${key.replaceAll("_", "-")}" type="number" min="${min}" max="${max}" step="1" data-group-id="${attr(group.id)}" data-group-key="${key}" data-kind="nullable-int" value="${attr(group.settings[key] == null ? "" : group.settings[key])}" placeholder="${inheritedLabel(state.config.raid_guard?.[key.slice('raid_guard_'.length)])}"${saving ? " disabled" : ""}>
                  </div>`).join("")}
                  `)}
                </div>`,
            })}
            ${renderGroupSettingsSection(group, {
              key: "management",
              title: "呼叫与投票",
              description: "",
              content: `
                <div class="group-settings-grid">
                  <div class="field">
                    <label class="field-label" for="group-${attr(group.id)}-call-admin-enabled">呼叫管理员（@admin）</label>
                    <select id="group-${attr(group.id)}-call-admin-enabled" data-group-id="${attr(group.id)}" data-group-key="call_admin_enabled" data-kind="nullable-boolean"${saving ? " disabled" : ""}>
                      <option value=""${group.settings.call_admin_enabled == null ? " selected" : ""}>${inheritedLabel(state.config.call_admin?.enabled)}</option>
                      <option value="true"${group.settings.call_admin_enabled === true ? " selected" : ""}>开启</option>
                      <option value="false"${group.settings.call_admin_enabled === false ? " selected" : ""}>关闭</option>
                    </select>
                    <span class="field-hint">群成员发送 @admin 时 @ 下方勾选的管理员；可回复消息举报</span>
                  </div>
                  <div class="field">
                    <label class="field-label" for="group-${attr(group.id)}-call-admin-pin-message">呼叫管理员通知自动置顶</label>
                    <select id="group-${attr(group.id)}-call-admin-pin-message" data-group-id="${attr(group.id)}" data-group-key="call_admin_pin_message" data-kind="nullable-boolean"${saving ? " disabled" : ""}>
                      <option value=""${group.settings.call_admin_pin_message == null ? " selected" : ""}>${inheritedLabel(state.config.call_admin?.pin_message)}</option>
                      <option value="true"${group.settings.call_admin_pin_message === true ? " selected" : ""}>开启</option>
                      <option value="false"${group.settings.call_admin_pin_message === false ? " selected" : ""}>关闭</option>
                    </select>
                    <span class="field-hint">开启后置顶呼叫通知；管理员可标记已处理并取消置顶</span>
                  </div>
                  <div class="field call-admin-targets">
                    <span class="field-label">接收通知的管理员</span>
                    ${renderCallAdminTargets(group, saving)}
                  </div>
                  <h4>投票封禁</h4>
                  <div class="field">
                    <label class="field-label" for="group-${attr(group.id)}-vote-ban-enabled">允许成员发起投票</label>
                    <select id="group-${attr(group.id)}-vote-ban-enabled" data-group-id="${attr(group.id)}" data-group-key="vote_ban_enabled" data-kind="nullable-boolean"${saving ? " disabled" : ""}>
                      <option value=""${group.settings.vote_ban_enabled == null ? " selected" : ""}>${inheritedLabel(state.config.vote_ban?.enabled)}</option>
                      <option value="true"${group.settings.vote_ban_enabled === true ? " selected" : ""}>开启</option>
                      <option value="false"${group.settings.vote_ban_enabled === false ? " selected" : ""}>关闭</option>
                    </select>
                    <span class="field-hint">命令和 Bot 技能共享下方单用户额度；票数达标即封禁被回复用户</span>
                  </div>
                  <div class="field">
                    <label class="field-label" for="group-${attr(group.id)}-vote-ban-pin-message">民主投票活动自动置顶</label>
                    <select id="group-${attr(group.id)}-vote-ban-pin-message" data-group-id="${attr(group.id)}" data-group-key="vote_ban_pin_message" data-kind="nullable-boolean"${saving ? " disabled" : ""}>
                      <option value=""${group.settings.vote_ban_pin_message == null ? " selected" : ""}>${inheritedLabel(state.config.vote_ban?.pin_message)}</option>
                      <option value="true"${group.settings.vote_ban_pin_message === true ? " selected" : ""}>开启</option>
                      <option value="false"${group.settings.vote_ban_pin_message === false ? " selected" : ""}>关闭</option>
                    </select>
                    <span class="field-hint">投票完成、管理员中止或直接封禁、票数不足超时后取消置顶</span>
                  </div>
                  ${groupExtra(group, "vote-ban", "投票门槛与频率限制", `
                  ${VOTE_BAN_GROUP_INT_FIELDS.map(({ key, label, min, max }) => `
                  <div class="field">
                    <label class="field-label" for="group-${attr(group.id)}-${key.replaceAll("_", "-")}">${escapeHtml(label)}</label>
                    <input id="group-${attr(group.id)}-${key.replaceAll("_", "-")}" type="number" min="${min}" max="${max}" step="1" data-group-id="${attr(group.id)}" data-group-key="${key}" data-kind="nullable-int" value="${attr(group.settings[key] == null ? "" : group.settings[key])}" placeholder="${inheritedLabel(state.config.vote_ban?.[key === "vote_ban_threshold" ? "vote_threshold" : key.slice('vote_ban_'.length)])}"${saving ? " disabled" : ""}>
                  </div>`).join("")}
                  `)}
                </div>`,
            })}
            ${renderGroupSettingsSection(group, {
              key: "proactive-style",
              title: "主动发言与风格",
              description: "主动话题任务与群内说话风格学习",
              content: `
                <div class="group-settings-grid">
                  <div class="field">
                    <label class="field-label" for="group-${attr(group.id)}-proactive">主动发言</label>
                    <select id="group-${attr(group.id)}-proactive" data-group-id="${attr(group.id)}" data-group-key="proactive_enabled" data-kind="nullable-boolean"${saving ? " disabled" : ""}>
                      <option value=""${group.settings.proactive_enabled == null ? " selected" : ""}>${inheritedLabel(state.config.bot?.proactive_default_enabled)}</option>
                      <option value="true"${group.settings.proactive_enabled === true ? " selected" : ""}>开启</option>
                      <option value="false"${group.settings.proactive_enabled === false ? " selected" : ""}>关闭</option>
                    </select>
                  </div>
                  <div class="field proactive-brief">
                    <label class="field-label" for="group-${attr(group.id)}-brief">主动任务简述</label>
                    <textarea id="group-${attr(group.id)}-brief" data-group-id="${attr(group.id)}" data-group-key="proactive_task_brief" data-kind="string" maxlength="240" placeholder="留空使用默认主动话题策略"${saving ? " disabled" : ""}>${escapeHtml(group.settings.proactive_task_brief)}</textarea>
                  </div>
                  <h4>风格学习</h4>
                  <div class="field">
                    <label class="field-label" for="group-${attr(group.id)}-mimic-id">风格目标用户 ID</label>
                    <input id="group-${attr(group.id)}-mimic-id" type="number" min="0" step="1" data-group-id="${attr(group.id)}" data-group-key="mimic_target_user_id" data-kind="nonnegative-int" value="${attr(group.settings.mimic_target_user_id)}"${saving ? " disabled" : ""}>
                    <span class="field-hint">更换或清除 ID 会重置已有名称、画像、计数和样本</span>
                  </div>
                  <div class="field">
                    <label class="field-label" for="group-${attr(group.id)}-mimic-name">风格目标名称</label>
                    <input id="group-${attr(group.id)}-mimic-name" type="text" maxlength="80" data-group-id="${attr(group.id)}" data-group-key="mimic_target_user_name" data-kind="string" value="${attr(group.settings.mimic_target_user_name)}"${saving ? " disabled" : ""}>
                  </div>
                  <div class="field mimic-profile">
                    <label class="field-label" for="group-${attr(group.id)}-mimic-profile">说话风格画像</label>
                    <textarea id="group-${attr(group.id)}-mimic-profile" data-group-id="${attr(group.id)}" data-group-key="mimic_profile_text" data-kind="string" maxlength="1200" placeholder="可手动编辑，也会由采样自动更新"${saving ? " disabled" : ""}>${escapeHtml(group.settings.mimic_profile_text)}</textarea>
                    <span class="field-hint">已采样 ${escapeHtml(group.settings.mimic_sample_count)} 条，最近蒸馏点 ${escapeHtml(group.settings.mimic_distilled_at_count)} 条</span>
                  </div>
                </div>`,
            })}
            ${renderGroupSettingsSection(group, {
              key: "automation",
              title: "关键词回复与定时消息",
              description: "固定回复、消息计划与发送方式",
              itemLabel: resourceCategoryItemLabel(group.id, "automation"),
              additionalDirty: groupResourceDraftDirty(group.id, "automation"),
              dirtyLabel: "待保存",
              content: renderGroupResourcePanel(group, "automation"),
            })}
            ${renderGroupSettingsSection(group, {
              key: "rules-memory",
              title: "群规与永久记忆",
              description: "内容治理规则与长期上下文",
              itemLabel: resourceCategoryItemLabel(group.id, "rules-memory"),
              additionalDirty: groupResourceDraftDirty(group.id, "rules-memory"),
              dirtyLabel: "待保存",
              content: renderGroupResourcePanel(group, "rules-memory"),
            })}
            ${renderGroupSettingsSection(group, {
              key: "member-lists",
              title: "成员记录与名单",
              description: "警告、封禁、审核豁免与回复静默",
              itemLabel: resourceCategoryItemLabel(group.id, "member-lists"),
              content: renderGroupResourcePanel(group, "member-lists"),
            })}
          </div>
        </div>
      </article>`;
  }

  function resourceOperationKey(groupId, type, id) {
    return `${String(groupId)}:${String(type)}:${String(id)}`;
  }

  function resourceEditDraftKey(groupId, type, id) {
    if (type === "rules") return `rule:${groupId}:${id}`;
    if (type === "memories") return `memory:${groupId}:${id}`;
    return `entry:${groupId}:${type}:${id}`;
  }

  function resourceArray(groupId, type) {
    const resource = state.groupResources.get(String(groupId));
    const property = RESOURCE_TYPE_META[type]?.property;
    return resource && property && Array.isArray(resource[property]) ? resource[property] : [];
  }

  function upsertResourceRow(groupId, type, document) {
    if (!document) return;
    const list = resourceArray(groupId, type);
    const identity = document.id ?? document.user_id;
    const index = list.findIndex(item => String(item.id ?? item.user_id) === String(identity));
    if (index >= 0) list.splice(index, 1, document);
    else list.unshift(document);
  }

  function applyImmediateResourceCreate(groupId, type, result) {
    const responseKey = RESOURCE_TYPE_META[type]?.response;
    const document = responseKey ? result?.[responseKey] : null;
    upsertResourceRow(groupId, type, document);
    if (type === "bans" && document) {
      const warning = resourceArray(groupId, "warnings")
        .find(item => String(item.user_id) === String(document.user_id));
      if (warning) warning.is_banned = true;
    }
    bumpGroupResourceMutationEpoch(groupId);
  }

  function applyImmediateResourceDelete(groupId, type, id) {
    const list = resourceArray(groupId, type);
    const index = list.findIndex(item => String(item.id ?? item.user_id) === String(id));
    if (index >= 0) list.splice(index, 1);
    if (type === "bans") {
      const warningList = resourceArray(groupId, "warnings");
      const warningIndex = warningList.findIndex(item => String(item.user_id) === String(id));
      if (warningIndex >= 0) warningList.splice(warningIndex, 1);
    }
    bumpGroupResourceMutationEpoch(groupId);
  }

  function bumpGroupResourceMutationEpoch(groupId) {
    const key = String(groupId);
    state.groupResourceMutationEpochs.set(key, (state.groupResourceMutationEpochs.get(key) || 0) + 1);
  }

  function resourcePendingDelete(groupId, type, id) {
    return state.pendingResourceDeletes.has(resourceOperationKey(groupId, type, id));
  }

  function resourcePendingCreate(groupId, type, id) {
    return state.pendingResourceCreates.has(resourceOperationKey(groupId, type, id));
  }

  function resourceCategoryItemLabel(groupId, category) {
    const resource = state.groupResources.get(String(groupId));
    if (!resource) return "按需加载";
    if (resource.loading && !resource.loaded) return "正在加载";
    if (resource.error && !resource.loaded) return "加载失败";
    const total = Object.entries(RESOURCE_TYPE_META)
      .filter(([, meta]) => meta.category === category)
      .reduce((sum, [, meta]) => sum + (Array.isArray(resource[meta.property]) ? resource[meta.property].length : 0), 0);
    return `${total} 条`;
  }

  function resourceEntryState(groupId, type, id) {
    if (resourcePendingCreate(groupId, type, id)) return `<span class="badge info" data-resource-form-state>待新增</span>`;
    if (state.resourceFormDrafts.has(resourceEditDraftKey(groupId, type, id))) {
      return `<span class="badge warning" data-resource-form-state>已修改</span>`;
    }
    return `<span class="badge" data-resource-form-state hidden></span>`;
  }

  function resourceEditor(groupId, type, item, form) {
    const label = RESOURCE_TYPE_META[type].label;
    const draft = !item && state.resourceFormDrafts.has(`create:${groupId}:${type}`);
    return `
      <details class="resource-editor${item ? "" : " resource-new"}" name="editor-${attr(groupId)}-${type}">
        <summary>
          ${item ? "" : icon("plus")}
          <span class="resource-preview">
            <strong>${item ? label : `新建${label}`}</strong>
            ${item ? `<small></small>` : ""}
          </span>
          ${item ? resourceEntryState(groupId, type, item.id) : `<span class="badge warning" data-resource-form-state${draft ? "" : " hidden"}>已修改</span>`}
          ${icon("chevron-down", "resource-chevron")}
        </summary>
        ${form}
      </details>`;
  }

  function updateResourcePreview(form) {
    if (form.dataset.resourceForm) return;
    const preview = form.closest(".resource-editor")?.querySelector(".resource-preview");
    if (!preview) return;
    const fields = form.elements;
    const status = fields.enabled?.checked === false ? "已停用 · " : "";
    let title;
    let subtitle;
    if (fields.keyword) {
      title = fields.keyword.value || "未填写关键词";
      subtitle = `${fields.match_type.selectedOptions[0].text} · ${fields.reply_text.value}`;
    } else if (fields.schedule_type) {
      title = fields.schedule_type.value === "daily"
        ? `每天 ${fields.schedule_time.value}`
        : `每 ${fields.interval_minutes.value} 分钟`;
      subtitle = fields.text.value;
    } else if (fields.pattern) {
      title = fields.pattern.value || "未填写规则";
      subtitle = `${fields.rule_type.selectedOptions[0].text} · ${fields.action.selectedOptions[0].text}`;
    } else {
      title = fields.content.value || "未填写记忆";
      subtitle = "";
    }
    preview.querySelector("strong").textContent = title;
    preview.querySelector("small").textContent = status + subtitle;
  }

  function resourceTypes(category) {
    return Object.keys(RESOURCE_TYPE_META).filter(type => RESOURCE_TYPE_META[type].category === category);
  }

  function resourceTypeDirty(groupId, type) {
    const matches = operation => String(operation.groupId) === String(groupId) && operation.type === type;
    return [...state.resourceFormDrafts.keys()].some(key => resourceDraftGroupId(key) === String(groupId) && resourceDraftType(key) === type)
      || [...state.pendingResourceCreates.values()].some(matches)
      || [...state.pendingResourceDeletes.values()].some(matches);
  }

  function activeResourceType(groupId, category) {
    return state.resourceViews.get(groupSectionStateKey(groupId, category)) || resourceTypes(category)[0];
  }

  function selectResourceType(panel, type) {
    state.resourceViews.set(groupSectionStateKey(panel.dataset.groupResourcePanel, panel.dataset.resourceCategory), type);
    panel.querySelectorAll("[data-resource-tab]").forEach(tab => {
      tab.setAttribute("aria-pressed", String(tab.dataset.resourceTab === type));
    });
    panel.querySelectorAll("[data-resource-view]").forEach(view => {
      view.hidden = view.dataset.resourceView !== type;
    });
  }

  function revealResourceControl(control) {
    const view = control.closest("[data-resource-view]");
    if (!view) return;
    selectResourceType(view.closest("[data-group-resource-panel]"), view.dataset.resourceView);
    const editor = control.closest(".resource-editor");
    if (editor) editor.open = true;
    const extra = control.closest(".resource-buttons");
    if (extra) extra.open = true;
  }

  content.addEventListener("click", event => {
    const tab = event.target.closest("[data-resource-tab]");
    if (tab) selectResourceType(tab.closest("[data-group-resource-panel]"), tab.dataset.resourceTab);
    const cancel = event.target.closest("[data-cancel-resource]");
    if (cancel) {
      const form = cancel.form;
      const editor = form.closest(".resource-editor");
      form.reset();
      syncScheduledFormFields(form);
      captureResourceFormDraft(form);
      editor.open = false;
      editor.querySelector("summary").focus();
    }
  });

  function resourceCreateActions() {
    return `
      <div class="resource-create-actions">
        <button class="text-button" type="button" data-cancel-resource>取消新建</button>
        <button class="secondary-button resource-stage-button" type="submit">${icon("plus")}加入待保存列表</button>
      </div>`;
  }

  function resourceSection(groupId, type, description, body) {
    const { category, label } = RESOURCE_TYPE_META[type];
    const active = activeResourceType(groupId, category);
    return `
      <section data-resource-view="${type}" id="resource-${attr(groupId)}-${type}" aria-label="${label}"${active === type ? "" : " hidden"}>
        <p class="resource-description">${escapeHtml(description)}</p>
        ${body}
      </section>`;
  }

  function pendingDeletionRow(group, type, item, label) {
    return `
      <div class="resource-row pending-delete" data-pending-resource-delete="${attr(resourceOperationKey(group.id, type, item.id ?? item.user_id))}">
        <span>${escapeHtml(label)}<small>将在点击“保存全部”后删除</small></span>
        <button class="text-button" type="button" data-action="undo-delete-group-resource" data-group-id="${attr(group.id)}" data-resource-type="${attr(type)}" data-resource-id="${attr(item.id ?? item.user_id)}">${icon("undo-2")}撤销</button>
      </div>`;
  }

  function messageButtons(item) {
    const buttons = templateButtonsToText(item.buttons || []);
    return `
      <details class="resource-buttons"${buttons ? " open" : ""}>
        <summary>${icon("link-2")}内联按钮（可选）${icon("chevron-down")}</summary>
        <span class="field-hint">每行一个：按钮名 | url/copy/share/dismiss | 内容 | 行号 | primary/success/danger（可选）</span>
        <textarea name="buttons_text" maxlength="30000" rows="3" aria-label="内联按钮" title="按钮颜色：primary/success/danger（可选）" placeholder="官网 | url | https://example.com | 1 | primary">${escapeHtml(buttons)}</textarea>
        <span class="field-hint">相同行号的按钮并排显示；内容中的 | 写成 \\|。${templateButtonStyleLegend()}</span>
      </details>`;
  }

  function keywordFields(item = {}) {
    return `
      <label>匹配方式
        <select name="match_type">
          <option value="contains"${item.match_type === "contains" ? " selected" : ""}>包含</option>
          <option value="exact"${item.match_type === "exact" ? " selected" : ""}>完全匹配</option>
          <option value="regex"${item.match_type === "regex" ? " selected" : ""}>正则表达式</option>
        </select>
      </label>
      <label>关键词<input name="keyword" maxlength="255" value="${attr(item.keyword)}" placeholder="例如：群规" required></label>
      <label class="full">回复内容
        <textarea name="reply_text" maxlength="4000" rows="4" placeholder="输入回复，支持 Markdown 和换行" required>${escapeHtml(item.reply_text)}</textarea>
      </label>
      ${messageButtons(item)}`;
  }

  function scheduledFields(item = {}) {
    return `
      <label>定时方式
        <select name="schedule_type">
          <option value="daily"${item.schedule_type === "daily" ? " selected" : ""}>每天定时</option>
          <option value="interval"${item.schedule_type === "interval" ? " selected" : ""}>固定间隔</option>
        </select>
      </label>
      <label>发送时间（北京时间）
        <input name="schedule_time" type="time" value="${attr(item.schedule_time || "09:00")}" aria-label="发送时间">
      </label>
      <label>间隔分钟（5–10080）
        <input name="interval_minutes" type="number" min="5" max="10080" step="1" value="${attr(item.interval_minutes || 60)}" aria-label="间隔分钟" required>
      </label>
      <label class="full">消息内容
        <textarea name="text" maxlength="4000" rows="4" placeholder="输入消息，支持 Markdown 和换行" required>${escapeHtml(item.text)}</textarea>
      </label>
      ${messageButtons(item)}`;
  }

  function ruleFields(rule = {}) {
    return `
      <label>匹配方式
        <select name="rule_type">
          <option value="keyword"${rule.rule_type === "keyword" ? " selected" : ""}>关键词</option>
          <option value="regex"${rule.rule_type === "regex" ? " selected" : ""}>正则表达式</option>
          <option value="llm"${rule.rule_type === "llm" ? " selected" : ""}>语义</option>
        </select>
      </label>
      <label>命中动作
        <select name="action">
          <option value="warn"${rule.action === "warn" ? " selected" : ""}>警告</option>
          <option value="delete"${rule.action === "delete" ? " selected" : ""}>删除消息</option>
          <option value="ban"${rule.action === "ban" ? " selected" : ""}>封禁成员</option>
        </select>
      </label>
      <label class="full">规则内容
        <textarea name="pattern" maxlength="1000" rows="3" placeholder="输入关键词、正则表达式或规则描述" required>${escapeHtml(rule.pattern)}</textarea>
      </label>`;
  }

  function renderKeywordReplyRow(group, item) {
    if (resourcePendingDelete(group.id, "keyword-replies", item.id)) {
      return pendingDeletionRow(group, "keyword-replies", item, `关键词回复：${item.keyword}`);
    }
    const pendingCreate = resourcePendingCreate(group.id, "keyword-replies", item.id);
    return resourceEditor(group.id, "keyword-replies", item, `
      <form class="rule-resource-form entry-edit-form${pendingCreate ? " pending-create" : ""}" data-entry-edit-form="keyword-replies" data-group-id="${attr(group.id)}" data-entry-id="${attr(item.id)}">
        ${keywordFields(item)}
        <div class="resource-options">
          <label class="compact-check"><input name="pin_message" type="checkbox"${item.pin_message ? " checked" : ""}><span>置顶</span></label>
          <label class="compact-check"><input name="auto_delete" type="checkbox"${item.auto_delete ? " checked" : ""}><span>自动删除</span></label>
          <label class="compact-check"><input name="disable_link_preview" type="checkbox"${item.disable_link_preview !== false ? " checked" : ""}><span>关闭链接预览</span></label>
          <label class="compact-check"><input name="enabled" type="checkbox"${item.enabled !== false ? " checked" : ""}><span>启用</span></label>
        </div>
        <button class="mini-icon-button danger" type="button" data-action="delete-group-resource" data-group-id="${attr(group.id)}" data-resource-type="keyword-replies" data-resource-id="${attr(item.id)}" aria-label="${pendingCreate ? "移除待新增项" : "标记删除"}" title="${pendingCreate ? "移除待新增项" : "标记删除"}">${icon("trash-2")}${pendingCreate ? "移除草稿" : "标记删除"}</button>
      </form>`);
  }

  function renderScheduledMessageRow(group, item) {
    if (resourcePendingDelete(group.id, "scheduled-messages", item.id)) {
      return pendingDeletionRow(group, "scheduled-messages", item, `定时消息：${item.text}`);
    }
    const pendingCreate = resourcePendingCreate(group.id, "scheduled-messages", item.id);
    return resourceEditor(group.id, "scheduled-messages", item, `
      <form class="rule-resource-form entry-edit-form${pendingCreate ? " pending-create" : ""}" data-entry-edit-form="scheduled-messages" data-group-id="${attr(group.id)}" data-entry-id="${attr(item.id)}">
        ${scheduledFields(item)}
        <div class="resource-options">
          <label class="compact-check"><input name="pin_message" type="checkbox"${item.pin_message ? " checked" : ""}><span>置顶</span></label>
          <label class="compact-check"><input name="unpin_previous" type="checkbox"${item.unpin_previous ? " checked" : ""}><span>取消上次置顶</span></label>
          <label class="compact-check"><input name="auto_delete" type="checkbox"${item.auto_delete ? " checked" : ""}><span>自动删除</span></label>
          <label class="compact-check"><input name="disable_link_preview" type="checkbox"${item.disable_link_preview !== false ? " checked" : ""}><span>关闭链接预览</span></label>
          <label class="compact-check"><input name="enabled" type="checkbox"${item.enabled !== false ? " checked" : ""}><span>启用</span></label>
        </div>
        <button class="mini-icon-button danger" type="button" data-action="delete-group-resource" data-group-id="${attr(group.id)}" data-resource-type="scheduled-messages" data-resource-id="${attr(item.id)}" aria-label="${pendingCreate ? "移除待新增项" : "标记删除"}" title="${pendingCreate ? "移除待新增项" : "标记删除"}">${icon("trash-2")}${pendingCreate ? "移除草稿" : "标记删除"}</button>
      </form>`);
  }

  function renderRuleRow(group, rule) {
    if (resourcePendingDelete(group.id, "rules", rule.id)) {
      return pendingDeletionRow(group, "rules", rule, `群规：${rule.pattern}`);
    }
    const pendingCreate = resourcePendingCreate(group.id, "rules", rule.id);
    return resourceEditor(group.id, "rules", rule, `
      <form class="rule-resource-form${pendingCreate ? " pending-create" : ""}" data-rule-edit-form data-group-id="${attr(group.id)}" data-rule-id="${attr(rule.id)}">
        ${ruleFields(rule)}
        <div class="resource-options">
          <label class="compact-check"><input name="enabled" type="checkbox"${rule.enabled !== false ? " checked" : ""}><span>启用</span></label>
        </div>
        <button class="mini-icon-button danger" type="button" data-action="delete-group-resource" data-group-id="${attr(group.id)}" data-resource-type="rules" data-resource-id="${attr(rule.id)}" aria-label="${pendingCreate ? "移除待新增项" : "标记删除"}" title="${pendingCreate ? "移除待新增项" : "标记删除"}">${icon("trash-2")}${pendingCreate ? "移除草稿" : "标记删除"}</button>
      </form>`);
  }

  function renderMemoryRow(group, item) {
    if (resourcePendingDelete(group.id, "memories", item.id)) {
      return pendingDeletionRow(group, "memories", item, `永久记忆：${item.content}`);
    }
    const pendingCreate = resourcePendingCreate(group.id, "memories", item.id);
    return resourceEditor(group.id, "memories", item, `
      <form class="rule-resource-form memory-edit-form${pendingCreate ? " pending-create" : ""}" data-memory-edit-form data-group-id="${attr(group.id)}" data-memory-id="${attr(item.id)}">
        <label class="full">记忆内容<textarea name="content" maxlength="4000" rows="4" aria-label="永久记忆内容" required>${escapeHtml(item.content)}</textarea></label>
        <button class="mini-icon-button danger" type="button" data-action="delete-group-resource" data-group-id="${attr(group.id)}" data-resource-type="memories" data-resource-id="${attr(item.id)}" aria-label="${pendingCreate ? "移除待新增项" : "标记删除"}" title="${pendingCreate ? "移除待新增项" : "标记删除"}">${icon("trash-2")}${pendingCreate ? "移除草稿" : "标记删除"}</button>
      </form>`);
  }

  function resourcePanelShell(group, category, contentMarkup) {
    const resource = state.groupResources.get(String(group.id));
    const refreshing = Boolean(resource?.loading || resource?.refreshing);
    const active = activeResourceType(group.id, category);
    return `
      <div class="group-resource-panel" data-group-resource-panel="${attr(group.id)}" data-resource-category="${attr(category)}">
        <nav class="resource-tabs" aria-label="选择管理内容">
          ${resourceTypes(category).map(type => `
            <button type="button" data-resource-tab="${type}" aria-pressed="${type === active}" aria-controls="resource-${attr(group.id)}-${type}">
              ${RESOURCE_TYPE_META[type].label}
              <span>${resource?.loaded ? resourceArray(group.id, type).length : "—"}</span>
              <small${resourceTypeDirty(group.id, type) ? "" : " hidden"}>待保存</small>
            </button>`).join("")}
        </nav>
        <div class="resource-panel-toolbar">
          ${category === "member-lists" ? `<span class="badge warning">${icon("zap")}确认后立即生效</span>` : `<span class="field-hint">${icon("save")}点击「保存全部」后生效</span>`}
          <button class="text-button" type="button" data-action="load-group-resources" data-group-id="${attr(group.id)}"${refreshing ? " disabled" : ""}>${refreshing ? `<span class="spinner spinner-small"></span>` : icon(resource?.loaded ? "refresh-cw" : "download")}${resource?.loaded ? "刷新" : "加载"}</button>
        </div>
        ${resource?.loaded && resource.error ? `<div class="notice warning resource-refresh-notice">${icon("triangle-alert")}<span>${escapeHtml(resource.error)}；已保留其余已加载数据。</span></div>` : ""}
        ${contentMarkup}
      </div>`;
  }

  function renderGroupResourcePanel(group, category) {
    const resource = state.groupResources.get(String(group.id));
    if (!resource || (resource.loading && !resource.loaded)) {
      return resourcePanelShell(group, category, `<div class="loading-inline resource-loading"><span class="spinner spinner-small"></span><span>正在加载群管理数据</span></div>`);
    }
    if (resource.error && !resource.loaded) {
      return resourcePanelShell(group, category, `<div class="notice danger">${icon("circle-x")}<span>${escapeHtml(resource.error)}</span></div>`);
    }
    if (category === "automation") return resourcePanelShell(group, category, renderAutomationResources(group, resource));
    if (category === "rules-memory") return resourcePanelShell(group, category, renderRulesMemoryResources(group, resource));
    return resourcePanelShell(group, category, renderMemberListResources(group, resource));
  }

  function renderAutomationResources(group, resource) {
    const listKey = type => `group:${group.id}:${type}`;
    return `
      ${resourceSection(group.id, "keyword-replies", "匹配关键词后直接发送固定内容，不调用 AI。", `
        ${resourceEditor(group.id, "keyword-replies", null, `
          <form class="inline-resource-form template-resource-form resource-create-form" data-resource-form="keyword-replies" data-save-scope="deferred" data-group-id="${attr(group.id)}">
            ${keywordFields()}
            <div class="resource-options">
              <label class="compact-check"><input name="pin_message" type="checkbox"><span>置顶</span></label>
              <label class="compact-check"><input name="auto_delete" type="checkbox" checked><span>自动删除</span></label>
              <label class="compact-check"><input name="disable_link_preview" type="checkbox" checked><span>关闭链接预览</span></label>
            </div>
            ${resourceCreateActions()}
          </form>`)}
        <div class="resource-entry-list">${paginatedRows(resource.keyword_replies, listKey("keyword-replies"), item => renderKeywordReplyRow(group, item), "暂无关键词回复")}</div>
      `)}
      ${resourceSection(group.id, "scheduled-messages", "按北京时间定时发送，或每隔一段时间发送一次。", `
        ${resourceEditor(group.id, "scheduled-messages", null, `
          <form class="inline-resource-form template-resource-form resource-create-form" data-resource-form="scheduled-messages" data-save-scope="deferred" data-group-id="${attr(group.id)}">
            ${scheduledFields()}
            <div class="resource-options">
              <label class="compact-check"><input name="pin_message" type="checkbox"><span>置顶</span></label>
              <label class="compact-check"><input name="auto_delete" type="checkbox"><span>自动删除</span></label>
              <label class="compact-check"><input name="disable_link_preview" type="checkbox" checked><span>关闭链接预览</span></label>
            </div>
            ${resourceCreateActions()}
          </form>`)}
        <div class="resource-entry-list">${paginatedRows(resource.scheduled_messages, listKey("scheduled-messages"), item => renderScheduledMessageRow(group, item), "暂无定时消息")}</div>
      `)}`;
  }

  function renderRulesMemoryResources(group, resource) {
    const listKey = type => `group:${group.id}:${type}`;
    return `
      ${resourceSection(group.id, "rules", "匹配规则后自动警告、删除消息或封禁成员。", `
        ${resourceEditor(group.id, "rules", null, `
          <form class="inline-resource-form multiline-resource-form resource-create-form" data-resource-form="rules" data-save-scope="deferred" data-group-id="${attr(group.id)}">
            ${ruleFields()}
            ${resourceCreateActions()}
          </form>`)}
        <div class="resource-entry-list">${paginatedRows(resource.rules, listKey("rules"), rule => renderRuleRow(group, rule), "暂无群规")}</div>
      `)}
      ${resourceSection(group.id, "memories", "为 AI 补充群组背景，例如成员称呼、常用术语和群内约定。", `
        ${resourceEditor(group.id, "memories", null, `
          <form class="inline-resource-form multiline-resource-form resource-create-form" data-resource-form="memories" data-save-scope="deferred" data-group-id="${attr(group.id)}">
            <label class="full">记忆内容<textarea name="content" maxlength="4000" rows="4" placeholder="新增永久记忆" aria-label="永久记忆内容" required></textarea></label>
            ${resourceCreateActions()}
          </form>`)}
        <div class="resource-entry-list">${paginatedRows(resource.memories, listKey("memories"), item => renderMemoryRow(group, item), "暂无永久记忆")}</div>
      `)}`;
  }

  function renderMemberListResources(group, resource) {
    const userLabel = item => {
      const username = String(item.username || "").replace(/^@/, "");
      const name = String(item.display_name || (username ? `@${username}` : "未命名成员"));
      const detail = [item.user_id, username && name !== `@${username}` && name !== username ? `@${username}` : ""].filter(Boolean).join(" · ");
      return `<span class="resource-member"><strong>${escapeHtml(name)}</strong><small>${escapeHtml(detail)}</small></span>`;
    };
    const actionLabel = type => ({ warnings: "清零警告", bans: "立即解封", "moderation-exemptions": "取消豁免", "reply-mutes": "取消静默" })[type] || "移除";
    const itemRows = (items, type) => paginatedRows(items, `group:${group.id}:${type}`, item => `
      <div class="resource-row">
        ${userLabel(item)}
        ${type === "warnings" ? `<span class="badge warning">${escapeHtml(item.count)} 次${item.is_banned ? " · 已封禁" : ""}</span>` : ""}
        ${(type !== "warnings" || !item.is_banned) ? `<button class="text-button danger immediate-action" type="button" data-action="delete-group-resource" data-group-id="${attr(group.id)}" data-resource-type="${attr(type)}" data-resource-id="${attr(item.id ?? item.user_id)}">${actionLabel(type)}</button>` : ""}
      </div>`, "暂无记录");
    return `
      ${resourceSection(group.id, "warnings", "查看累计警告。已封禁成员需要先解封，才能清零警告。", itemRows(resource.warnings, "warnings"))}
      ${resourceSection(group.id, "bans", "封禁后该成员将被移出群组，解封后可重新加入。", `
        ${userIdForm(group.id, "bans", "用户 ID", "立即封禁")}
        ${itemRows(resource.bans, "bans")}
      `)}
      ${resourceSection(group.id, "moderation-exemptions", "名单中的成员不受本群 AI 审核限制。", `
        ${userIdForm(group.id, "moderation-exemptions", "用户 ID", "立即豁免")}
        ${itemRows(resource.exemptions, "moderation-exemptions")}
      `)}
      ${resourceSection(group.id, "reply-mutes", "Bot 不回复名单中的成员，不影响其他人。", `
        ${userIdForm(group.id, "reply-mutes", "用户 ID", "立即静默")}
        ${itemRows(resource.reply_mutes, "reply-mutes")}
      `)}`;
  }

  function userIdForm(groupId, type, placeholder, actionLabel) {
    return `<form class="inline-resource-form immediate-resource-form" data-resource-form="${type}" data-group-id="${attr(groupId)}">
      <input name="user_id" type="number" min="1" step="1" placeholder="${attr(placeholder)}" aria-label="${attr(placeholder)}" required>
      <button class="secondary-button danger-outline" type="submit">${icon("zap")} ${escapeHtml(actionLabel)}</button>
    </form>`;
  }

  function renderGroups() {
    const selected = currentGroup();
    if (selected && !state.groupsError) return renderGroupCard(selected);
    if (state.groupsError) {
      return `
        ${pageHead("群组设置", "逐群覆盖全局行为。", `<button class="secondary-button" type="button" data-action="reload-groups">${icon("refresh-cw")}重试</button>`)}
        <div class="error-state">${icon("circle-x")}<p>${escapeHtml(state.groupsError)}</p></div>`;
    }
    return `
      ${pageHead("群组设置", "选择群组，查看和调整该群的设置。", `<button class="secondary-button" type="button" data-action="reload-groups" aria-label="刷新群组" title="刷新群组"${state.groupSaving.size || state.reloadingGroups ? " disabled" : ""}>${state.reloadingGroups ? `<span class="spinner spinner-small"></span>刷新中` : `${icon("refresh-cw")}<span>刷新群组</span>`}</button>`)}
      ${!state.groups.length ? `<div class="empty-state">${icon("users")}<p>暂无可管理群组</p></div>` : `
      <div class="group-toolbar">
        <div class="search-wrap">${icon("search")}<input id="group-search" class="search-input" type="search" placeholder="搜索群名或群 ID" aria-label="搜索群名或群 ID" autocomplete="off" value="${attr(state.groupSearch)}"></div>
        <div class="group-filters">
          <label class="group-filter">${icon("list-filter")}
            <select id="group-filter" aria-label="按回复模式或保存状态筛选">
              ${Object.entries(GROUP_FILTERS).map(([mode, label]) => `<option value="${mode}"${mode === state.groupFilter ? " selected" : ""}>${label}</option>`).join("")}
            </select>
          </label>
          <span class="group-match-count" role="status"></span>
        </div>
      </div>
      <div class="group-list">
        <div class="group-list-head" aria-hidden="true"><span>群组 / ID</span><span>回复模式</span><span>入群验证</span><span>语音模式</span></div>
        ${state.groups.map(groupRow).join("")}
        <div class="empty-state" id="group-no-results" hidden>
          ${icon("search-x")}<p>没有匹配的群组</p>
          <button type="button" class="text-button" data-action="reset-group-filter">${icon("rotate-ccw")}清除筛选</button>
        </div>
      </div>`}`;
  }

  function accessRemoveLabel(type) {
    return ({
      "authorized-groups": "取消授权",
      admins: "移除管理员",
      "global-bans": "立即解封",
      "global-exemptions": "取消豁免",
    })[type] || "移除";
  }

  function accessRows(items, type, label, idKey = "user_id", emptyText) {
    return paginatedRows(items, `access:${type}`, item => {
      const resourceId = type === "admins"
        ? `${item.group_id}:${item.user_id}`
        : item[idKey];
      return `
      <div class="resource-row"><span>${escapeHtml(label(item))}</span>
      <button class="text-button danger immediate-action" type="button" data-action="delete-access" data-access-type="${type}" data-access-id="${attr(resourceId)}">${accessRemoveLabel(type)}</button></div>`;
    }, emptyText);
  }

  function filteredGlobalAccessItems(type) {
    const property = type === "global-bans" ? "global_bans" : "global_exemptions";
    const items = state.access?.[property] || [];
    const query = String(state.accessSearches[type] || "").trim().toLowerCase();
    if (!query) return items;
    return items.filter(item => {
      const searchable = type === "global-bans"
        ? `${item.user_id} ${item.reason || ""} ${item.source || ""}`
        : String(item.user_id);
      return searchable.toLowerCase().includes(query);
    });
  }

  function globalAccessRows(type) {
    const query = String(state.accessSearches[type] || "").trim();
    const items = filteredGlobalAccessItems(type);
    if (type === "global-bans") {
      return accessRows(
        items,
        type,
        item => `${item.user_id} · ${item.reason || "手动封禁"}`,
        "user_id",
        query ? "未找到匹配的全局封禁记录" : "暂无全局封禁记录",
      );
    }
    return accessRows(
      items,
      type,
      item => item.created_by
        ? `${item.user_id} · 操作人 ${item.created_by}`
        : `${item.user_id}`,
      "user_id",
      query ? "未找到匹配的全局豁免记录" : "暂无全局豁免记录",
    );
  }

  function globalAccessSearch(type, placeholder, ariaLabel) {
    const total = type === "global-bans"
      ? (state.access?.global_bans || []).length
      : (state.access?.global_exemptions || []).length;
    const matched = filteredGlobalAccessItems(type).length;
    return `
      <div class="access-list-toolbar">
        <div class="search-wrap">${icon("search")}<input class="search-input" type="search" data-access-search="${type}" placeholder="${attr(placeholder)}" aria-label="${attr(ariaLabel)}" autocomplete="off" value="${attr(state.accessSearches[type] || "")}"></div>
        <span class="badge info" data-access-search-count="${type}">${matched === total ? `${total} 条` : `${matched} / ${total} 条`}</span>
      </div>
      <div data-access-list="${type}">${globalAccessRows(type)}</div>`;
  }

  function refreshGlobalAccessList(type) {
    const list = content.querySelector(`[data-access-list="${CSS.escape(type)}"]`);
    if (list) list.innerHTML = globalAccessRows(type);
    const count = content.querySelector(`[data-access-search-count="${CSS.escape(type)}"]`);
    if (count) {
      const total = type === "global-bans"
        ? (state.access?.global_bans || []).length
        : (state.access?.global_exemptions || []).length;
      const matched = filteredGlobalAccessItems(type).length;
      count.textContent = matched === total ? `${total} 条` : `${matched} / ${total} 条`;
    }
    refreshIcons();
  }

  function renderAccess() {
    const access = state.access;
    if (!access) return `
      ${pageHead("权限与封禁", "管理授权群、群管理员和全局名单。")}
      <button class="secondary-button" type="button" data-action="load-access">${icon("refresh-cw")}加载数据</button>`;
    if (access.loading) return `<div class="loading-state"><span class="spinner"></span><p>正在加载权限数据</p></div>`;
    if (access.error) return `${pageHead("权限与封禁", "管理授权群、群管理员和全局名单。", `<button class="secondary-button" type="button" data-action="load-access">${icon("refresh-cw")}重试</button>`)}<div class="notice danger">${icon("circle-x")}<span>${escapeHtml(access.error)}</span></div>`;
    const authGroups = access.authorized_groups || [];
    const adminGroupId = authGroups.some(group => String(group.group_id) === String(state.accessAdminGroup))
      ? String(state.accessAdminGroup)
      : String(authGroups[0]?.group_id ?? "");
    const groupAdmins = access.admins.filter(admin => String(admin.group_id) === adminGroupId);
    return `
      ${pageHead("权限与封禁", "此页操作确认后立即生效，不需要再点「保存全部」。", `<button class="secondary-button" type="button" data-action="load-access">${icon("refresh-cw")}刷新</button>`)}
      <div class="resource-grid access-grid">
        <section class="settings-section">
         ${sectionHead("授权群组")}
         <form class="inline-resource-form" data-access-form="authorized-groups">
            <input name="group_id" type="number" step="1" placeholder="群 ID" aria-label="群 ID" required>
            <input name="title" maxlength="255" placeholder="群名称（可选）" aria-label="群名称（可选）">
            <button class="secondary-button" type="submit">${icon("shield-check")}立即授权</button>
          </form>
          ${accessRows(access.authorized_groups, "authorized-groups", item => `${item.title || "未命名群组"} · ${item.group_id}`, "group_id")}
        </section>
        <section class="settings-section">
         ${sectionHead("群管理员", "先选择群组，下方仅显示并管理该群的管理员。")}
         <form class="inline-resource-form" data-access-form="admins">
            <select name="group_id" data-access-admin-filter aria-label="选择授权群组" required>${authGroups.map(item => `<option value="${attr(item.group_id)}"${String(item.group_id) === adminGroupId ? " selected" : ""}>${escapeHtml(item.title || item.group_id)}</option>`).join("")}</select>
            <input name="user_id" type="number" step="1" placeholder="用户 ID" aria-label="管理员用户 ID" required>
            <button class="secondary-button" type="submit">${icon("user-check")}立即添加</button>
          </form>
          ${accessRows(groupAdmins, "admins", item => item.display_name ? `${item.display_name} · ${item.user_id}` : `${item.user_id}`, "user_id", "该群暂无管理员")}
        </section>
        <section class="settings-section">
         ${sectionHead("全局封禁")}
         <form class="inline-resource-form" data-access-form="global-bans">
            <input name="user_id" type="number" step="1" placeholder="用户 ID" aria-label="全局封禁用户 ID" required>
            <input name="reason" maxlength="1000" placeholder="封禁原因" aria-label="封禁原因">
            <button class="secondary-button danger-outline" type="submit">${icon("ban")}立即封禁</button>
          </form>
          ${globalAccessSearch("global-bans", "搜索用户 ID 或封禁原因", "搜索全局封禁")}
        </section>
        <section class="settings-section">
         ${sectionHead("全局资料筛查豁免", "解封后自动加入；取消后，该用户的昵称、用户名和简介将恢复筛查。")}
          ${globalAccessSearch("global-exemptions", "搜索用户 ID", "搜索全局资料筛查豁免")}
        </section>
      </div>`;
  }

  function resourceDraftFormKey(form) {
    const groupId = String(form.dataset.groupId || "");
    if (!groupId) return "";
    if (form.dataset.entryEditForm) {
      return `entry:${groupId}:${form.dataset.entryEditForm}:${form.dataset.entryId}`;
    }
    if (form.matches("[data-rule-edit-form]")) {
      return `rule:${groupId}:${form.dataset.ruleId}`;
    }
    if (form.matches("[data-memory-edit-form]")) {
      return `memory:${groupId}:${form.dataset.memoryId}`;
    }
    if (form.dataset.resourceForm) {
      return `create:${groupId}:${form.dataset.resourceForm}`;
    }
    return "";
  }

  function resourceFormSnapshot(form) {
    const snapshot = {};
    for (const control of form.elements) {
      if (!control.name) continue;
      snapshot[control.name] = control.type === "checkbox"
        ? { type: "checkbox", value: control.checked, disabled: control.disabled }
        : { type: control.type || control.tagName.toLowerCase(), value: control.value, disabled: control.disabled };
    }
    return snapshot;
  }

  function applyResourceFormSnapshot(form, snapshot) {
    for (const control of form.elements) {
      if (!control.name || !Object.hasOwn(snapshot || {}, control.name)) continue;
      const stored = snapshot[control.name];
      if (control.type === "checkbox") control.checked = Boolean(stored.value);
      else control.value = String(stored.value ?? "");
      if (stored.disabled != null) control.disabled = Boolean(stored.disabled);
    }
  }

  function syncScheduledFormFields(form) {
    const type = form.dataset.entryEditForm || form.dataset.resourceForm;
    if (type !== "scheduled-messages") return;
    const scheduleType = form.elements.schedule_type;
    const scheduleTime = form.elements.schedule_time;
    const intervalMinutes = form.elements.interval_minutes;
    if (!scheduleType || !scheduleTime || !intervalMinutes) return;
    const daily = scheduleType.value === "daily";
    scheduleTime.disabled = !daily;
    scheduleTime.required = daily;
    scheduleTime.parentElement.hidden = !daily;
    intervalMinutes.disabled = daily;
    intervalMinutes.required = !daily;
    intervalMinutes.parentElement.hidden = daily;
    scheduleTime.title = daily ? "每天定时必须填写发送时间" : "固定间隔模式不使用发送时间";
    intervalMinutes.title = daily ? "每天定时模式不使用间隔分钟" : "固定间隔必须填写分钟数";
  }

  function captureResourceFormDraft(form, updateUI = true) {
    const key = resourceDraftFormKey(form);
    if (!key) return;
    const current = resourceFormSnapshot(form);
    const baseline = state.resourceFormBaselines.get(key);
    if (baseline && sameValue(current, baseline)) state.resourceFormDrafts.delete(key);
    else if (baseline) state.resourceFormDrafts.set(key, current);
    else state.resourceFormBaselines.set(key, current);
    if (!updateUI) return;
    const type = form.dataset.entryEditForm
      || form.dataset.resourceForm
      || (form.matches("[data-rule-edit-form]") ? "rules" : "memories");
    const pendingCreate = state.pendingResourceCreates.has(resourceOperationKey(
      form.dataset.groupId,
      type,
      form.dataset.entryId || form.dataset.ruleId || form.dataset.memoryId,
    ));
    const marker = form.closest(".resource-editor")?.querySelector("[data-resource-form-state]");
    const dirty = state.resourceFormDrafts.has(key);
    if (marker) {
      marker.hidden = !pendingCreate && !dirty;
      marker.className = `badge ${pendingCreate ? "info" : "warning"}`;
      marker.textContent = pendingCreate ? "待新增" : "已修改";
    }
    updateResourcePreview(form);
    form.classList.toggle("is-dirty", pendingCreate || dirty);
    const markerTab = form.closest("[data-group-resource-panel]")?.querySelector(`[data-resource-tab="${type}"] small`);
    if (markerTab) markerTab.hidden = !resourceTypeDirty(form.dataset.groupId, type);
    updateRenderedGroupSectionDirty(
      form.closest("[data-group-settings-section]"),
      groupResourceDraftDirty(form.dataset.groupId, RESOURCE_TYPE_META[type]?.category),
      "待保存",
    );
    updateRenderedGroupDirty(form.dataset.groupId);
    updateChrome();
  }

  function captureResourceFormDrafts() {
    // A bulk snapshot precedes save or a full render. Don't rebuild the chrome for every row.
    content.querySelectorAll(RESOURCE_DRAFT_FORM_SELECTOR).forEach(form => captureResourceFormDraft(form, false));
  }

  function restoreResourceFormDrafts(scope = content) {
    scope.querySelectorAll(RESOURCE_DRAFT_FORM_SELECTOR).forEach(form => {
      const key = resourceDraftFormKey(form);
      if (!key) return;
      syncScheduledFormFields(form);
      state.resourceFormBaselines.set(key, resourceFormSnapshot(form));
      const draft = state.resourceFormDrafts.get(key);
      if (draft) {
        applyResourceFormSnapshot(form, draft);
        form.classList.add("is-dirty");
        if (form.elements.buttons_text?.value) form.querySelector(".resource-buttons").open = true;
      }
      syncScheduledFormFields(form);
      updateResourcePreview(form);
    });
  }

  function clearResourceFormDrafts({ clearOperations = true } = {}) {
    state.resourceFormDrafts.clear();
    state.resourceFormBaselines.clear();
    if (clearOperations) {
      for (const operation of state.pendingResourceCreates.values()) {
        const list = resourceArray(operation.groupId, operation.type);
        const index = list.findIndex(item => String(item.id) === String(operation.id));
        if (index >= 0) list.splice(index, 1);
      }
      state.pendingResourceCreates.clear();
      state.pendingResourceDeletes.clear();
    }
  }

  function discardGroupResourceDrafts(groupId) {
    const target = String(groupId);
    state.groupApiModelQuerySecretChanges.delete(target);
    for (const key of [...state.resourceFormDrafts.keys()]) {
      if (resourceDraftGroupId(key) === target) state.resourceFormDrafts.delete(key);
    }
    for (const key of [...state.resourceFormBaselines.keys()]) {
      if (resourceDraftGroupId(key) === target) state.resourceFormBaselines.delete(key);
    }
    for (const [key, operation] of [...state.pendingResourceCreates.entries()]) {
      if (String(operation.groupId) === target) {
        const list = resourceArray(operation.groupId, operation.type);
        const index = list.findIndex(item => String(item.id) === String(operation.id));
        if (index >= 0) list.splice(index, 1);
        state.pendingResourceCreates.delete(key);
      }
    }
    for (const [key, operation] of [...state.pendingResourceDeletes.entries()]) {
      if (String(operation.groupId) === target) state.pendingResourceDeletes.delete(key);
    }
  }

  function restoreGroupTemplateButtonValidity() {
    content.querySelectorAll("[data-template-buttons]").forEach(control => {
      const draft = state.groupTemplateButtonDrafts.get(String(control.dataset.groupId));
      control.setCustomValidity(draft?.error || "");
    });
  }

  function currentGroup() {
    return state.groups.find(group => state.groupCardOpen.get(String(group.id)));
  }

  function returnToGroupList() {
    const group = currentGroup();
    state.groupCardOpen.clear();
    renderContent();
    const row = document.getElementById(`group-${group?.id}-settings-toggle`);
    window.scrollTo(0, state.groupListScroll);
    if (row && !row.closest("[hidden]")) {
      row.focus({ preventScroll: true });
      row.scrollIntoView({ block: "nearest" });
    } else document.getElementById("group-search")?.focus({ preventScroll: true });
    animateEntry(content, -16, 0);
  }

  function groupCategories() {
    const workspace = content.querySelector(".group-workspace");
    if (!workspace) return;
    workspace.dataset.level = state.groupLevel = "categories";
    window.scrollTo(0, 0);
    animateEntry(workspace.querySelector(".group-quick-nav"), -12, 0);
    workspace.querySelector('[aria-current="page"]')?.focus({ preventScroll: true });
    updateGroupBackButton();
  }

  function groupBack() {
    if (settingsDialog.open) return settingsDialog.close();
    if (confirmDialog.open) return confirmDialog.close("cancel");
    if (app.classList.contains("sidebar-open")) return setMobileSidebarOpen(false);
    if (!themeMenu.hidden) return toggleThemes(false);
    if (!currentGroup() || state.activeTab !== "groups" || content.inert) return;
    if (groupNarrow.matches && state.groupLevel === "settings") groupCategories();
    else returnToGroupList();
  }

  function updateGroupBackButton() {
    if (!tg?.BackButton || !tg.isVersionAtLeast?.("6.1")) return;
    if (state.activeTab === "groups" && currentGroup()) tg.BackButton.show();
    else tg.BackButton.hide();
  }

  function openGroupSettings(groupId, sectionKey = "") {
    const parentList = content.querySelector(".group-list");
    if (parentList) state.groupListScroll = window.scrollY;
    else if (state.activeTab !== "groups") state.groupListScroll = 0;
    const key = sectionKey || activeGroupSection(groupId).key;
    revealGroupSection(groupId, key, !sectionKey && groupNarrow.matches);
  }

  function revealGroupSection(groupId, sectionKey, showCategories = false) {
    const groupKey = String(groupId);
    if (!state.groups.some(group => String(group.id) === groupKey)) return;
    const workspaceId = `group-${groupKey}-settings-body`;
    const sameGroup = Boolean(document.getElementById(workspaceId));
    state.groupCardOpen.clear();
    state.groupCardOpen.set(groupKey, true);
    for (const { key } of GROUP_SECTION_NAV) state.groupSectionOpen.delete(groupSectionStateKey(groupKey, key));
    state.groupSectionOpen.set(groupSectionStateKey(groupKey, sectionKey), true);
    state.groupLevel = showCategories ? "categories" : "settings";
    const entering = state.activeTab !== "groups";
    if (entering) switchTab("groups");
    else if (!sameGroup) renderContent();

    const body = document.getElementById(workspaceId);
    if (!body) return;
    body.hidden = false;
    const workspace = body.closest(".group-workspace");
    workspace.dataset.level = state.groupLevel;
    body.querySelectorAll("[data-group-settings-section]").forEach(panel => {
      panel.hidden = panel.dataset.groupSection !== sectionKey;
    });
    body.querySelectorAll("[data-action='jump-group-section']").forEach(button => {
      button.setAttribute("aria-current", button.dataset.groupSection === sectionKey ? "page" : "false");
    });
    window.scrollTo(0, 0);
    const section = body.querySelector("[data-group-settings-section]:not([hidden])");
    if (sameGroup) animateEntry(section, groupNarrow.matches ? 14 : 0, groupNarrow.matches ? 0 : 7);
    else if (!entering) animateEntry(workspace, 14, 0);
    const heading = showCategories ? workspace.querySelector("h2") : section?.querySelector("h3");
    heading?.focus({ preventScroll: true });
    loadVisibleGroupResources();
    updateGroupBackButton();
  }

  function loadVisibleGroupResources() {
    const workspace = content.querySelector(".group-workspace");
    if (!workspace || groupNarrow.matches && workspace.dataset.level !== "settings") return;
    const panel = workspace.querySelector("[data-group-settings-section]:not([hidden]) [data-group-resource-panel]");
    const groupId = workspace.dataset.groupId;
    if (panel && !state.groupResources.has(groupId)) loadGroupResources(groupId);
  }

  function revealGroupControl(control) {
    const section = control.closest("[data-group-settings-section]");
    if (!section) return;
    if (section.hidden || state.groupLevel === "categories") {
      revealGroupSection(section.dataset.groupId, section.dataset.groupSection);
    }
    revealResourceControl(control);
    const extra = control.closest("[data-group-extra]");
    if (extra) extra.open = true;
  }

  function captureGroupDisclosureStates() {
    content.querySelectorAll("[data-group-extra]").forEach(extra => {
      state.groupExtraOpen.set(extra.dataset.groupExtra, extra.open);
    });
  }

  function showGroupSwitcher(button) {
    const selected = currentGroup();
    button.setAttribute("aria-expanded", "true");
    showSettingsDialog("切换群组", `
      <input type="search" class="search-input" placeholder="搜索群名称或 ID" aria-label="搜索群名称或 ID">
      <div class="group-switch-list">
        ${state.groups.map(group => `
          <button type="button" class="finder-item" data-switch-id="${attr(group.id)}" aria-current="${group === selected}">
            ${groupIdentity(group)}${icon(group === selected ? "check" : "chevron-right")}
          </button>`).join("")}
        <p hidden>没有匹配的群组</p>
      </div>`);
    const input = dialogContent.querySelector("input");
    input.focus();
    input.oninput = () => {
      const term = input.value.trim().toLowerCase();
      const list = dialogContent.querySelector(".group-switch-list");
      list.querySelectorAll("button").forEach(row => {
        row.hidden = !row.querySelector(".group-title-block").textContent.toLowerCase().includes(term);
      });
      list.querySelector("p").hidden = Boolean(list.querySelector("button:not([hidden])"));
    };
    settingsDialog.addEventListener("close", () => button.setAttribute("aria-expanded", "false"), { once: true });
  }

  groupNarrow.addEventListener?.("change", () => {
    if (state.activeTab !== "groups" || !currentGroup()) return;
    if (!groupNarrow.matches) state.groupLevel = "settings";
    const workspace = content.querySelector(".group-workspace");
    if (workspace) workspace.dataset.level = state.groupLevel;
    loadVisibleGroupResources();
  });

  function clearGroupFilter() {
    state.groupSearch = "";
    state.groupFilter = "all";
    const search = document.getElementById("group-search");
    const filter = document.getElementById("group-filter");
    if (search) search.value = "";
    if (filter) filter.value = "all";
    applyGroupSearchFilter();
  }

  function applyGroupSearchFilter() {
    const counter = content.querySelector(".group-match-count");
    if (!counter) return;
    const query = state.groupSearch.trim().toLowerCase();
    let matches = 0;
    content.querySelectorAll("[data-group-card]").forEach(card => {
      const inFilter = state.groupFilter === "all" || (state.groupFilter === "dirty"
        ? Boolean(card.querySelector(".group-save-state"))
        : card.dataset.mode === state.groupFilter);
      card.hidden = !inFilter || !card.dataset.search.includes(query);
      if (!card.hidden) matches++;
    });
    counter.textContent = `${matches}${matches === state.groups.length ? "" : ` / ${state.groups.length}`} 个群组`;
    document.getElementById("group-no-results").hidden = matches > 0;
  }

  function captureContentScrollAnchor() {
    const stickyBottom = topbarActions.getBoundingClientRect().bottom;
    const candidates = [...content.querySelectorAll(
      "[data-group-settings-section], [data-resource-category], [data-group-card]",
    )].map(element => ({ element, rect: element.getBoundingClientRect() }))
      .filter(item => item.rect.bottom > stickyBottom + 8)
      .sort((left, right) => Math.abs(left.rect.top - stickyBottom) - Math.abs(right.rect.top - stickyBottom));
    const target = candidates[0];
    if (!target) return null;
    const element = target.element;
    let selector = "";
    if (element.matches("[data-group-settings-section]")) {
      selector = `[data-group-settings-section][data-group-id="${CSS.escape(element.dataset.groupId)}"][data-group-section="${CSS.escape(element.dataset.groupSection)}"]`;
    } else if (element.matches("[data-resource-category]")) {
      selector = `[data-group-resource-panel="${CSS.escape(element.dataset.groupResourcePanel)}"][data-resource-category="${CSS.escape(element.dataset.resourceCategory)}"]`;
    } else if (element.matches("[data-group-card]")) {
      selector = `[data-group-card][data-group-id="${CSS.escape(element.dataset.groupId)}"]`;
    }
    return selector ? { selector, top: target.rect.top } : null;
  }

  const globalForms = {
    models: renderModels, bot: renderBot, safety: renderSafety, media: renderMedia,
    integrations: renderIntegrations, logging: renderLogging,
  };
  const renderers = {
    ...globalForms, overview: renderOverview, prompts: renderPrompts, groups: renderGroups, access: renderAccess,
  };

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  function animateEntry(element, x = 0, y = 7) {
    if (!element?.animate || reduceMotion.matches) return;
    element.animate([
      { opacity: .45, transform: `translate(${x}px, ${y}px)` },
      { opacity: 1, transform: "translate(0, 0)" },
    ], { duration: 215, easing: "cubic-bezier(.2,.75,.25,1)" });
  }

  function selectSection(index) {
    const sections = content.querySelectorAll(".settings-section");
    if (!sections[index]) return;
    const changing = sections[index].hidden;
    state.activeSections.set(state.activeTab, index);
    sections.forEach((section, i) => { section.hidden = i !== index; });
    if (changing) animateEntry(sections[index]);
    const buttons = content.querySelectorAll("[data-subpage]");
    buttons.forEach((button, i) => button.setAttribute("aria-pressed", i === index ? "true" : "false"));
  }

  const expandedSettings = new Set();

  function setupSectionNavigation() {
    if (["overview", "groups", "models", "prompts", "logging"].includes(state.activeTab)) return;
    const sections = [...content.querySelectorAll(".settings-section")];
    if (sections.length < 2) return;
    const bar = document.createElement("nav");
    bar.className = "section-nav";
    bar.dataset.count = sections.length;
    bar.setAttribute("aria-label", "设置分区");
    bar.innerHTML = sections.map((section, i) => {
      const title = section.querySelector("h3").textContent;
      section.id = `section-${state.activeTab}-${i}`;
      return `<button type="button" data-subpage="${i}" aria-controls="${section.id}">${escapeHtml(title)}</button>`;
    }).join("");
    sections[0].parentElement.before(bar);
    for (const panel of content.querySelectorAll(".form-advanced")) {
      const key = panel.querySelector("[data-path]").dataset.path;
      panel.open = expandedSettings.has(key);
      panel.addEventListener("toggle", () => {
        if (panel.open) expandedSettings.add(key);
        else expandedSettings.delete(key);
      });
    }
    selectSection(state.activeSections.get(state.activeTab) || 0);
  }

  function showSettingsDialog(title, html) {
    document.getElementById("settings-dialog-title").textContent = title;
    dialogContent.innerHTML = html;
    refreshIcons();
    settingsDialog.showModal();
  }

  // Derive destinations and validation rules from the controls themselves.
  // Never index input values, secret changes, or the contents of prompts.
  function settingFields() {
    if (!state.session?.can_manage_global) return [];
    const fields = [];
    const template = document.createElement("template");
    for (const [tab, renderForm] of Object.entries(globalForms)) {
      template.innerHTML = renderForm();
      template.content.querySelectorAll(".settings-section").forEach((panel, section) => {
        const heading = panel.querySelector("h3").textContent;
        for (const input of panel.querySelectorAll("[data-path], [data-secret-input]")) {
          const path = input.dataset.path || input.dataset.secretInput;
          const row = input.closest(".model-row")?.querySelector(".model-name")?.textContent;
          const title = input.getAttribute("aria-label") || input.closest(".field")?.querySelector(".field-label")?.textContent || path;
          const changed = input.dataset.secretInput
            ? Boolean(state.secretChanges[path])
            : !sameValue(getPath(state.config, path), getPath(state.baseline, path));
          fields.push({ tab, section, path, title, context: row || heading, changed, invalid: !input.validity.valid });
        }
      });
    }
    return fields;
  }

  function visitSetting(item) {
    const { tab, section, groupId, path, prompt } = item;
    if (groupId != null) return openGroupSettings(groupId, section);
    if (tab === "groups") state.groupCardOpen.clear();
    if (prompt) state.promptKey = prompt;
    if (section != null) state.activeSections.set(tab, section);
    if (tab === "models" && path) openModelSetting(path);
    else switchTab(tab);
    if (item.bootstrap) return showBootstrap();
    if (!path) return;
    const key = CSS.escape(path);
    const control = content.querySelector(`[data-path="${key}"], [data-secret-input="${key}"]`);
    if (control && tab !== "models") {
      const advanced = control.closest(".form-advanced");
      if (advanced) advanced.open = true;
      control.focus({ preventScroll: true });
      (control.closest(".toggle-field, .field") || control).scrollIntoView({ block: "center" });
    }
    return control;
  }

  function settingDestinations(changesOnly) {
    const destinations = changesOnly ? [] : navItems().map(({ id, label }) => ({ tab: id, title: label }));
    if (state.session?.can_manage_global) {
      if (!changesOnly) {
        destinations.push({ tab: "overview", title: "启动参数", context: "数据库 · 配置加密主密钥 · 地址 · 重启项", bootstrap: true });
        ["授权群组", "群管理员", "全局封禁", "全局资料筛查豁免"].forEach((title, section) => {
          destinations.push({ tab: "access", title, section });
        });
      }
      for (const [prompt, title] of Object.entries(PROMPT_META)) {
        if (!changesOnly || promptDirty(prompt)) destinations.push({ tab: "prompts", prompt, title });
      }
      const fields = settingFields();
      destinations.push(...fields.filter(field => !changesOnly || field.changed));
      const autoDelete = ["auto_delete_categories", "auto_delete_category_mode", "auto_delete_category_seconds"];
      if (!changesOnly || autoDelete.some(key => !sameValue(state.baseline.bot[key], state.config.bot[key]))) {
        destinations.push({ tab: "bot", title: "消息清理", context: "各类别自动删除", section: 1 });
      }
      // Removed providers and fallbacks no longer have controls.
      if (changesOnly && !sameValue(state.config.models, state.baseline.models)
          && !destinations.some(item => item.tab === "models")) {
        destinations.push({ tab: "models", title: "供应商或回退顺序" });
      }
    }
    for (const group of state.groups) {
      if (changesOnly && !groupDirty(group) && !groupResourceDraftDirty(group.id)) continue;
      const title = group.title || "未命名群组";
      if (!changesOnly) destinations.push({ tab: "groups", title, context: String(group.id), groupId: group.id });
      for (const { key, label, hint } of GROUP_SECTION_NAV) {
        if (changesOnly && !groupSectionDirty(group, groupSectionSettingKeys(key)) && !groupResourceDraftDirty(group.id, key)) continue;
        destinations.push({ tab: "groups", title: label, context: title, keywords: hint, groupId: group.id, section: key });
      }
    }
    return destinations;
  }

  function openFinder(changesOnly = false) {
    if (settingsDialog.open || confirmDialog.open || searchButton.disabled) return;
    const items = settingDestinations(changesOnly);
    showSettingsDialog(changesOnly ? "待保存的更改" : "搜索设置和群组", `
      ${changesOnly ? `<p class="dialog-description">选择一项返回编辑。点击「保存全部」提交所有更改。</p>`
        : `<input class="search-input" id="finder-input" type="search" aria-label="搜索设置和群组" placeholder="输入功能名称、配置项、群名或群 ID" autocomplete="off">`}
      <div id="finder-results"></div>`);
    const input = dialogContent.querySelector("input");
    const list = document.getElementById("finder-results");
    const pages = new Map(navItems().map(item => [item.id, item]));
    const refresh = () => {
      const query = (input?.value || "").trim().toLowerCase();
      const words = query.split(/\s+/);
      const results = items.filter(item => {
        if (!query) return changesOnly || !item.path && item.section == null && !item.prompt;
        const text = [item.title, item.context, item.keywords, item.path, item.prompt, item.groupId, pages.get(item.tab).label].join(" ").toLowerCase();
        return words.every(word => text.includes(word));
      });
      if (query) results.sort((a, b) => Number(b.title.toLowerCase().includes(query)) - Number(a.title.toLowerCase().includes(query)));
      const fragment = document.createDocumentFragment();
      const visible = changesOnly ? results : results.slice(0, 80);
      for (const item of visible) {
        const page = pages.get(item.tab);
        const button = document.createElement("button");
        button.className = "finder-item";
        button.type = "button";
        const location = [page.label === item.title ? "" : page.label, item.context].filter(Boolean).join(" / ");
        button.innerHTML = `${icon(page.icon)}<span>${escapeHtml(item.title)}<small>${escapeHtml(location)}</small></span>${icon("chevron-right")}`;
        button.onclick = () => { settingsDialog.close(); visitSetting(item); };
        fragment.appendChild(button);
      }
      list.replaceChildren(fragment);
      if (results.length > visible.length) list.insertAdjacentHTML("beforeend", '<p class="field-hint">仅显示前 80 条，请输入更具体的关键词。</p>');
      if (!results.length) list.innerHTML = '<p class="empty-state empty-state-compact">没有匹配结果</p>';
      list.scrollTop = 0;
      refreshIcons();
    };
    refresh();
    input?.addEventListener("input", refresh);
    input?.focus();
  }

  dialogContent.addEventListener("keydown", event => {
    if (event.isComposing) return;
    if (event.key === "Enter" && event.target.id === "finder-input") {
      event.preventDefault();
      dialogContent.querySelector(".finder-item")?.click();
    }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      const target = event.target;
      const next = event.key === "ArrowDown"
        ? (target.id === "finder-input" ? dialogContent.querySelector(".finder-item") : target.nextElementSibling)
        : (target.previousElementSibling || dialogContent.querySelector("input"));
      if (next) { event.preventDefault(); next.focus(); }
    }
  });
  dialogContent.addEventListener("click", event => {
    const group = event.target.closest("[data-switch-id]");
    if (group) {
      settingsDialog.close();
      const section = groupNarrow.matches && state.groupLevel === "categories" ? "" : activeGroupSection(currentGroup().id).key;
      openGroupSettings(group.dataset.switchId, section);
      return;
    }
    const button = event.target.closest("[data-chart-group]");
    if (button) {
      settingsDialog.close();
      openGroupSettings(button.dataset.chartGroup);
    }
  });
  settingsDialog.addEventListener("close", async () => {
    // Keep the existing layout while the native dialog fades out.
    await Promise.allSettled((settingsDialog.getAnimations?.() || []).map(animation => animation.finished));
    if (!settingsDialog.open) dialogContent.replaceChildren();
  });
  document.getElementById("dialog-close").onclick = () => settingsDialog.close();
  searchButton.addEventListener("click", () => openFinder());
  saveState.addEventListener("click", () => openFinder(true));
  document.addEventListener("keydown", event => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k" && !searchButton.disabled) {
      event.preventDefault();
      openFinder();
    }
  });

  function renderContent({ resetScroll = false } = {}) {
    if (!state.config) return;
    captureGroupDisclosureStates();
    captureResourceFormDrafts();
    const renderer = renderers[state.activeTab] || renderGroups;
    // Replacing innerHTML collapses the document height and lets the browser
    // clamp the scroll position; restore it so partial refreshes (saving a
    // group, loading resources) do not jump the page back to the top.
    const scrollX = window.scrollX;
    const scrollY = window.scrollY;
    const scrollAnchor = resetScroll ? null : captureContentScrollAnchor();
    const previousHeight = content.offsetHeight;
    if (previousHeight > 0) content.style.minHeight = `${previousHeight}px`;
    const switchingPage = content.dataset.page !== state.activeTab;
    content.dataset.page = state.activeTab;
    content.innerHTML = renderer();
    setupSectionNavigation();
    restoreResourceFormDrafts();
    restoreGroupTemplateButtonValidity();
    applyGroupSearchFilter();
    loadVisibleGroupResources();
    updateGroupBackButton();
    refreshIcons();
    if (resetScroll) {
      window.scrollTo({ top: 0, left: 0, behavior: "auto" });
    } else {
      window.scrollTo(scrollX, scrollY);
      const nextAnchor = scrollAnchor ? content.querySelector(scrollAnchor.selector) : null;
      if (nextAnchor) {
        const delta = nextAnchor.getBoundingClientRect().top - scrollAnchor.top;
        if (Math.abs(delta) > 0.5) window.scrollBy({ top: delta, left: 0, behavior: "auto" });
      }
    }
    if (switchingPage) animateEntry(content);
    window.requestAnimationFrame(() => { content.style.minHeight = ""; });
  }

  function render() {
    updateChrome();
    renderContent();
    app.setAttribute("aria-busy", "false");
  }

  function renderFatal(title, message) {
    state.loading = false;
    app.setAttribute("aria-busy", "false");
    syncWorkspaceInteractionLock();
    content.innerHTML = `
      <div class="error-state">
        ${icon("shield-x")}
        <h2>${escapeHtml(title)}</h2>
        <p>${escapeHtml(message)}</p>
        <button class="secondary-button retry-button" type="button" data-action="retry-load">${icon("refresh-cw")}重试</button>
      </div>`;
    saveButton.disabled = true;
    reloadButton.disabled = false;
    refreshIcons();
  }

  function applySettingsDocument(document) {
    state.document = document;
    state.config = clone(document.config);
    if (state.config?.bot?.auto_delete_seconds == null && state.config?.bot?.auto_delete_minutes != null) {
      state.config.bot.auto_delete_seconds = Number(state.config.bot.auto_delete_minutes || 0) * 60;
    }
    if (state.config?.bot) delete state.config.bot.auto_delete_minutes;
    if (state.config?.bot && (typeof state.config.bot.auto_delete_category_seconds !== "object" || state.config.bot.auto_delete_category_seconds == null)) {
      state.config.bot.auto_delete_category_seconds = {};
    }
    if (state.config?.bot && state.config.bot.disable_link_preview == null) {
      state.config.bot.disable_link_preview = true;
    }
    if (state.config?.verification) {
      state.config.verification.provider ||= "turnstile";
      state.config.verification.hcaptcha_site_key ||= "";
      state.config.verification.hcaptcha_secret_key ||= "";
    }
    state.baseline = clone(state.config);
    state.configuredSecrets = new Set(document.configured_secrets || []);
    state.secretChanges = {};
  }

  function applyGroupsDocument(document) {
    const groups = Array.isArray(document?.groups) ? document.groups : [];
    state.permissionFields = Array.isArray(document?.permission_fields) && document.permission_fields.length
      ? document.permission_fields.map(item => ({ key: String(item.key), label: String(item.label || item.key) }))
      : PERMISSION_FIELD_FALLBACK;
    state.groups = groups.map(group => ({
      id: group.id,
      title: String(group.title || ""),
      revision: String(group.revision || ""),
      settings: normalizeGroupSettings(group.settings),
    }));
    state.groupBaselines = new Map(state.groups.map(group => [String(group.id), clone(group.settings)]));
    for (const group of state.groups) {
      const draft = state.groupTemplateButtonDrafts.get(String(group.id));
      if (Array.isArray(draft?.buttons)) {
        group.settings.welcome_buttons = clone(draft.buttons);
      }
    }
    state.groupsError = "";
  }

  async function loadAll({ keepTab = true } = {}) {
    captureGroupDisclosureStates();
    captureResourceFormDrafts();
    state.groupResources.clear();
    state.groupResourceLoads.clear();
    state.groupPermissionLoads.clear();
    state.groupTelegramAdmins.clear();
    state.access = null;
    state.accessLoadToken = null;
    state.loading = true;
    updateChrome();
    if (!tg?.initData) {
      renderFatal("无法验证管理员身份", "请从 Telegram 中的管理员 Mini App 入口打开此页面。");
      return;
    }
    if (!keepTab) state.activeTab = "overview";
    content.innerHTML = `<div class="loading-state"><span class="spinner"></span><p>正在加载设置</p></div>`;
    try {
      const sessionResult = await apiFetch("/api/v1/session");
      state.session = sessionResult.session;
      if (!state.session?.can_manage_global) state.activeTab = "groups";
      const requests = [apiFetch("/api/v1/groups")];
      if (state.session?.can_manage_global) requests.unshift(apiFetch("/api/v1/settings"));
      const results = await Promise.allSettled(requests);
      const settingsResult = state.session?.can_manage_global ? results[0] : null;
      const groupsResult = state.session?.can_manage_global ? results[1] : results[0];
      if (settingsResult?.status === "rejected") throw settingsResult.reason;
      if (settingsResult?.status === "fulfilled") applySettingsDocument(settingsResult.value);
      else {
        state.document = { revision: 0, bootstrap: {}, restart_required_paths: [] };
        state.config = {};
        state.baseline = {};
      }
      if (groupsResult.status === "fulfilled") {
        applyGroupsDocument(groupsResult.value);
      } else {
        state.groups = [];
        state.groupBaselines = new Map();
        state.groupsError = groupsResult.reason?.message || "群组列表加载失败";
      }
      state.loading = false;
      render();
      if (state.activeTab === "access") loadAccess();
    } catch (error) {
      const auth = error instanceof ApiError && (error.status === 401 || error.status === 403);
      renderFatal(auth ? "没有管理权限" : "设置加载失败", error.message || "无法连接到 Mini App 服务");
    }
  }

  async function reloadGroups() {
    if (state.loading || state.saving || state.reloadingGroups) return;
    state.reloadingGroups = true;
    content.setAttribute("aria-busy", "true");
    updateChrome();
    try {
      const document = await apiFetch("/api/v1/groups");
      applyGroupsDocument(document);
    } catch (error) {
      state.groupsError = error.message || "群组列表加载失败";
      showToast(state.groupsError, "error");
    } finally {
      state.reloadingGroups = false;
      content.setAttribute("aria-busy", "false");
      if (state.activeTab === "groups") renderContent();
      updateChrome();
    }
  }

  async function loadCallAdminTargets(groupId) {
    const key = String(groupId);
    const requestToken = Symbol("telegram-admins");
    state.groupTelegramAdmins.set(key, { loading: true, requestToken });
    renderContent();
    try {
      const result = await apiFetch(`/api/v1/groups/${encodeURIComponent(groupId)}/telegram-admins`);
      if (state.groupTelegramAdmins.get(key)?.requestToken !== requestToken) return;
      state.groupTelegramAdmins.set(key, { items: result.admins || [] });
    } catch (error) {
      if (state.groupTelegramAdmins.get(key)?.requestToken !== requestToken) return;
      state.groupTelegramAdmins.set(key, { error: error.message || "管理员列表加载失败" });
    }
    if (state.activeTab === "groups" && String(currentGroup()?.id) === key) renderContent();
  }

  async function loadGroupPermissions(groupId) {
    const key = String(groupId);
    const group = state.groups.find(item => String(item.id) === key);
    if (!group || state.groupSaving.has(key) || state.groupPermissionLoads.has(key)) return;
    const requestToken = Symbol("group-permissions");
    const initialValue = clone(group.settings.default_permissions);
    state.groupPermissionLoads.set(key, requestToken);
    renderContent();
    updateChrome();
    try {
      const result = await apiFetch(`/api/v1/groups/${encodeURIComponent(groupId)}/default-permissions`);
      const currentGroup = state.groups.find(item => String(item.id) === key);
      if (
        state.groupPermissionLoads.get(key) !== requestToken
        || currentGroup !== group
        || !sameValue(currentGroup.settings.default_permissions, initialValue)
      ) return;
      if (Array.isArray(result.permission_fields) && result.permission_fields.length) {
        state.permissionFields = result.permission_fields;
      }
      currentGroup.settings.default_permissions = normalizeDefaultPermissions(result.default_permissions);
      showToast(
        result.repaired
          ? "旧权限配置已兼容修复，请检查后保存"
          : result.configured
            ? "已加载保存的群权限"
            : "已读取 Telegram 当前群权限，请检查后保存",
        result.repaired ? "warning" : "success",
        result.repaired ? 6000 : 3600,
      );
    } catch (error) {
      showToast(error.message || "读取群默认权限失败", "error", 6000);
    } finally {
      if (state.groupPermissionLoads.get(key) === requestToken) {
        state.groupPermissionLoads.delete(key);
        if (state.activeTab === "groups" && currentGroup() === group) renderContent();
        updateChrome();
      }
    }
  }

  // Replace only this group's panels: a background fetch must not steal focus
  // from a different setting, or re-render another tab after the user leaves.
  function refreshGroupResources(groupId) {
    const group = state.groups.find(item => String(item.id) === String(groupId));
    if (!group || state.activeTab !== "groups") return;
    content.querySelectorAll(`[data-group-resource-panel="${CSS.escape(String(groupId))}"]`).forEach(panel => {
      const category = panel.dataset.resourceCategory;
      const section = panel.closest("[data-group-settings-section]");
      const body = section.querySelector(".group-settings-section-body");
      section.querySelector(".group-section-count").textContent = resourceCategoryItemLabel(groupId, category);
      body.innerHTML = renderGroupResourcePanel(group, category);
      restoreResourceFormDrafts(body);
    });
    refreshIcons();
  }


  async function loadGroupResources(groupId) {
    const key = String(groupId);
    const previous = state.groupResources.get(key);
    const requestToken = Symbol("group-resources");
    const mutationEpoch = state.groupResourceMutationEpochs.get(key) || 0;
    state.groupResourceLoads.set(key, requestToken);
    state.groupResources.set(key, previous?.loaded
      ? { ...previous, refreshing: true, error: "" }
      : { loading: true, loaded: false, refreshing: false, error: "" });
    refreshGroupResources(groupId);
    const base = `/api/v1/groups/${encodeURIComponent(groupId)}`;
    const definitions = [
      ["rules", "rules", `${base}/rules`],
      ["memories", "memories", `${base}/memories`],
      ["warnings", "warnings", `${base}/warnings`],
      ["bans", "bans", `${base}/bans`],
      ["exemptions", "exemptions", `${base}/moderation-exemptions`],
      ["reply_mutes", "reply_mutes", `${base}/reply-mutes`],
      ["keyword_replies", "keyword_replies", `${base}/keyword-replies`],
      ["scheduled_messages", "scheduled_messages", `${base}/scheduled-messages`],
    ];
    const results = await Promise.allSettled(definitions.map(([, , url]) => apiFetch(url)));
    if (state.groupResourceLoads.get(key) !== requestToken) return;
    const current = state.groupResources.get(key) || {};
    const staleAfterMutation = (state.groupResourceMutationEpochs.get(key) || 0) !== mutationEpoch;
    const next = {
      ...current,
      loaded: true,
      loading: false,
      refreshing: false,
      error: "",
    };
    const errors = [];
    definitions.forEach(([property, responseKey], index) => {
      const result = results[index];
      const deferredType = Object.keys(RESOURCE_TYPE_META).find(type => RESOURCE_TYPE_META[type].property === property);
      const preserveDrafts = deferredType
        && ["automation", "rules-memory"].includes(RESOURCE_TYPE_META[deferredType].category)
        && groupResourceDraftDirty(groupId, RESOURCE_TYPE_META[deferredType].category);
      if (result.status === "fulfilled" && !preserveDrafts && !staleAfterMutation) next[property] = result.value?.[responseKey] || [];
      else {
        if (!Array.isArray(next[property])) next[property] = [];
        if (result.status === "rejected") errors.push(result.reason?.message || `${RESOURCE_TYPE_META[deferredType]?.label || property}加载失败`);
      }
    });
    if (errors.length) next.error = [...new Set(errors)].join("；");
    state.groupResources.set(key, next);
    refreshGroupResources(groupId);
  }

  async function loadAccess() {
    const requestToken = Symbol("access");
    state.accessLoadToken = requestToken;
    state.access = { loading: true };
    renderContent();
    try {
      const groupsResult = await apiFetch("/api/v1/authorized-groups");
      const authorizedGroups = groupsResult.authorized_groups || [];
      const loadGlobalRegistry = async (endpoint, responseKey) => {
        const all = [];
        let offset = 0;
        while (true) {
          if (state.accessLoadToken !== requestToken) return all;
          const result = await apiFetch(`/api/v1/${endpoint}?limit=500&offset=${offset}`);
          if (state.accessLoadToken !== requestToken) return all;
          all.push(...(result[responseKey] || []));
          if (result.next_offset == null || Number(result.next_offset) <= offset) break;
          offset = Number(result.next_offset);
        }
        return all;
      };
      const [adminResults, bansResult, exemptionsResult] = await Promise.all([
        Promise.all(authorizedGroups.map(async group => {
          const result = await apiFetch(`/api/v1/groups/${encodeURIComponent(group.group_id)}/admins`);
          return (result.admins || []).map(admin => ({ ...admin, group_id: group.group_id }));
        })),
        loadGlobalRegistry("global-bans", "global_bans"),
        loadGlobalRegistry("global-exemptions", "global_exemptions"),
      ]);
      if (state.accessLoadToken !== requestToken) return;
      state.access = {
        authorized_groups: authorizedGroups,
        admins: adminResults.flat(),
        global_bans: bansResult,
        global_exemptions: exemptionsResult,
      };
    } catch (error) {
      if (state.accessLoadToken !== requestToken) return;
      state.access = { error: error.message || "权限数据加载失败", authorized_groups: [], admins: [], global_bans: [], global_exemptions: [] };
    }
    if (state.accessLoadToken === requestToken && state.activeTab === "access") renderContent();
  }

  function stripSecrets(config) {
    const payload = clone(config);
    payload.verification.turnstile_secret_key = "";
    payload.verification.hcaptcha_secret_key = "";
    payload.tts.app_key = "";
    payload.tts.access_key = "";
    // Older settings documents may still contain the retired global Sub2API block.
    if (payload.sub2api) payload.sub2api.api_key = "";
    payload.movie_info.tmdb_read_access_token = "";
    payload.movie_info.imdb_api_key = "";
    payload.movie_info.imdb_aws_access_key_id = "";
    payload.movie_info.imdb_aws_secret_access_key = "";
    payload.movie_info.imdb_aws_session_token = "";
    for (const provider of payload.models.providers) provider.api_key = "";
    return payload;
  }

  function validateConfig() {
    if (missingRulesPlaceholder()) {
      state.promptKey = "moderation";
      switchTab("prompts");
      content.querySelector("[data-prompt-input]")?.focus();
      return "审核提示词需要保留 {rules_json} 占位符";
    }
    const providers = state.config.models.providers;
    if (!providers.length) return "至少需要一个模型供应商";
    const names = providers.map(provider => String(provider.name || "").trim().toLowerCase());
    if (names.some(name => !/^[a-z0-9_-]{1,64}$/.test(name))) return "供应商配置名称格式不正确";
    if (new Set(names).size !== names.length) return "供应商配置名称不能重复";
    providers.forEach((provider, index) => { provider.name = names[index]; });
    const known = new Set(names);
    if (!known.has(state.config.models.main.provider)) return "主模型必须选择有效供应商";
    for (const roleName of Object.keys(ROLE_META)) {
      const role = state.config.models[roleName];
      if ((roleName === "main" || ROLE_META[roleName].embed) && !role.model.trim()) {
        openModelSetting(`models.${roleName}.model`);
        return `${ROLE_META[roleName].label}名称不能为空`;
      }
      if (role.provider && !known.has(role.provider)) return `${ROLE_META[roleName].label}引用了不存在的供应商`;
      for (const [index, item] of [role, ...(role.fallbacks || [])].entries()) {
        if (index > 0 && !known.has(item.provider)) return `${ROLE_META[roleName].label}的回退供应商不存在`;
        if (typeof item.request_params === "string") {
          openModelSetting(`models.${roleName}${index ? `.fallbacks.${index - 1}` : ""}.request_params`);
          return `${ROLE_META[roleName].label}的请求参数必须是有效的 JSON 对象`;
        }
      }
    }
    const pendingTurnstileSecret = state.secretChanges["verification.turnstile_secret_key"];
    if (
      pendingTurnstileSecret?.action === "replace"
      && String(pendingTurnstileSecret.value || "").trim()
        === String(state.config.verification.turnstile_site_key || "").trim()
    ) {
      visitSetting({ tab: "safety", section: 1, path: "verification.turnstile_secret_key" });
      return "Turnstile Secret Key 不能与 Site Key 相同";
    }
    const pendingHcaptchaSecret = state.secretChanges["verification.hcaptcha_secret_key"];
    if (
      pendingHcaptchaSecret?.action === "replace"
      && String(pendingHcaptchaSecret.value || "").trim()
        === String(state.config.verification.hcaptcha_site_key || "").trim()
    ) {
      visitSetting({ tab: "safety", section: 1, path: "verification.hcaptcha_secret_key" });
      return "hCaptcha Secret Key 不能与 Site Key 相同";
    }
    const invalidCategory = AUTO_DELETE_CATEGORY_META.find(({ key }) => {
      const seconds = state.config.bot.auto_delete_category_seconds[key];
      return seconds != null && (!Number.isInteger(seconds) || seconds < 0 || seconds > 604800);
    });
    if (invalidCategory) {
      visitSetting({ tab: "bot", section: 1 });
      const input = content.querySelector(`[data-auto-delete-seconds="${invalidCategory.key}"]`);
      input.focus();
      input.reportValidity();
      return `${invalidCategory.label}的清理时间需为 0 到 604800 之间的整数`;
    }
    const invalid = settingFields().find(item => item.invalid && item.changed);
    if (invalid) {
      const control = visitSetting(invalid);
      control?.reportValidity();
      return `请检查「${invalid.title}」的取值`;
    }
    const nullPath = findNullNumber(state.config);
    if (nullPath) return `${nullPath} 需要填写有效数字`;
    const replacingSecret = Object.values(state.secretChanges).some(change => change.action === "replace");
    if (replacingSecret && !state.document.bootstrap?.master_key_configured) return "需要先在部署环境配置 CONFIG_MASTER_KEY，才能保存密钥";
    return "";
  }

  function findNullNumber(value, path = "") {
    if (value === null) return path;
    if (!value || typeof value !== "object") return "";
    for (const [key, child] of Object.entries(value)) {
      const childPath = path ? `${path}.${key}` : key;
      // null is a valid JSON value inside provider-specific request objects;
      // only configuration fields represented by numeric inputs use null as
      // the browser's "missing number" sentinel.
      if (childPath.endsWith(".request_params")) continue;
      const found = findNullNumber(child, childPath);
      if (found) return found;
    }
    return "";
  }

  function applySecretResults() {
    const next = new Set(state.configuredSecrets);
    for (const [path, change] of Object.entries(state.secretChanges)) {
      if (change.action === "clear") next.delete(path);
      if (change.action === "replace") next.add(path);
    }
    const allowedProviderSecrets = new Set(state.config.models.providers.map(provider => `providers.${provider.name}.api_key`));
    for (const path of [...next]) {
      if (path.startsWith("providers.") && !allowedProviderSecrets.has(path)) next.delete(path);
    }
    state.configuredSecrets = next;
  }

  async function validateGroupForSave(group) {
    const groupId = String(group.id);
    const templateDraft = state.groupTemplateButtonDrafts.get(groupId);
    if (templateDraft?.error) {
      state.groupSectionOpen.set(groupSectionStateKey(groupId, "onboarding"), true);
      revealGroupSection(groupId, "onboarding");
      window.requestAnimationFrame(() => {
        const control = content.querySelector(`[data-template-buttons][data-group-id="${CSS.escape(groupId)}"]`);
        if (control) revealGroupControl(control);
        control?.focus({ preventScroll: true });
        control?.reportValidity();
        control?.scrollIntoView({ block: "center", behavior: reduceMotion.matches ? "auto" : "smooth" });
      });
      showToast(`欢迎语按钮格式无效：${templateDraft.error}`, "error", 6500);
      return false;
    }
    // Collapsed groups may not have a mounted editor after a tab change.
    // Validate against the same HTML constraints without opening valid groups.
    const bodyId = `group-${groupId}-settings-body`;
    let body = document.getElementById(bodyId);
    const mounted = body?.dataset.groupBodyRendered === "true";
    if (!mounted) {
      const template = document.createElement("template");
      template.innerHTML = renderGroupCard(group);
      body = template.content;
    }
    const selector = "[data-group-key], [data-template-buttons], [data-permission-control], [data-group-api-model-query-secret-input]";
    const controls = [...body.querySelectorAll(selector)];
    let invalid = controls.find(control => !control.checkValidity());
    if (invalid && !mounted) {
      revealGroupSection(groupId, invalid.closest("[data-group-settings-section]").dataset.groupSection);
      invalid = document.getElementById(bodyId)?.querySelectorAll(selector)[controls.indexOf(invalid)];
      if (!invalid) return false;
    }
    if (invalid) {
      revealGroupControl(invalid);
      window.requestAnimationFrame(() => {
        invalid.focus({ preventScroll: true });
        invalid.reportValidity();
        invalid.scrollIntoView({ block: "center", behavior: "auto" });
      });
      showToast("请修正群组设置中标记的字段", "error", 5000);
      return false;
    }
    const apiModelQuerySecretChange = groupApiModelQuerySecretChange(groupId);
    if (group.settings.api_model_query_enabled && apiModelQuerySecretChange?.action === "clear") {
      revealGroupSection(groupId, "model-api");
      showToast(`${group.title || group.id}：清除模型 API Key 时必须同时关闭模型 API`, "error", 6000);
      return false;
    }
    if (group.settings.api_model_query_enabled && !String(group.settings.api_model_query_base_url || "").trim()) {
      revealGroupSection(groupId, "model-api");
      showToast(`${group.title || group.id}：开启模型 API 前请填写 Base URL`, "error", 6000);
      return false;
    }
    if (group.settings.api_model_query_enabled && !groupApiModelQuerySecretConfigured(group)) {
      revealGroupSection(groupId, "model-api");
      showToast(`${group.title || group.id}：开启模型 API 前请配置 API Key`, "error", 6000);
      return false;
    }
    const permissionConfig = group.settings.default_permissions;
    if (permissionConfig) {
      const emptyDays = permissionConfig.windows.find(window => !Array.isArray(window.days) || !window.days.length);
      if (emptyDays) {
        revealGroupSection(group.id, "permissions");
        focusPermissionWindow(permissionConfig.windows.indexOf(emptyDays), "[data-permission-window-day]");
        showToast(`权限时段「${emptyDays.name || emptyDays.id}」至少选择一个星期`, "error", 6000);
        return false;
      }
      const emptyOverrides = permissionConfig.windows.find(window => !Object.keys(window.overrides || {}).length);
      if (emptyOverrides) {
        revealGroupSection(group.id, "permissions");
        focusPermissionWindow(permissionConfig.windows.indexOf(emptyOverrides), "[data-permission-window-override]");
        showToast(`权限时段「${emptyOverrides.name || emptyOverrides.id}」至少覆盖一项权限`, "error", 6000);
        return false;
      }
    }
    const baseline = state.groupBaselines.get(String(group.id)) || {};
    if (!sameValue(group.settings.mimic_target_user_id, baseline.mimic_target_user_id)) {
      const hasExistingStyle = Boolean(
        baseline.mimic_target_user_id
        || baseline.mimic_target_user_name
        || baseline.mimic_profile_text
        || baseline.mimic_sample_count
        || baseline.mimic_distilled_at_count,
      );
      if (hasExistingStyle && !await askConfirmation(
        "更换风格目标",
        `${group.title || group.id}：更换或清除目标用户 ID 会重置已有名称、画像、采样计数和样本。`,
      )) return false;
    }
    return true;
  }

  function snapshotField(snapshot, name, fallback = "") {
    return Object.hasOwn(snapshot || {}, name) ? snapshot[name].value : fallback;
  }

  function valuesFromResourceSnapshot(type, snapshot, { includeEnabled = false } = {}) {
    if (type === "keyword-replies") {
      const values = {
        keyword: String(snapshotField(snapshot, "keyword")).trim(),
        match_type: String(snapshotField(snapshot, "match_type", "contains")),
        reply_text: String(snapshotField(snapshot, "reply_text")).trim(),
        buttons: parseTemplateButtonsText(snapshotField(snapshot, "buttons_text")),
        pin_message: Boolean(snapshotField(snapshot, "pin_message", false)),
        auto_delete: Boolean(snapshotField(snapshot, "auto_delete", true)),
        disable_link_preview: Boolean(snapshotField(snapshot, "disable_link_preview", true)),
      };
      if (includeEnabled) values.enabled = Boolean(snapshotField(snapshot, "enabled", true));
      if (!values.keyword) throw new Error("关键词不能为空");
      if (!values.reply_text) throw new Error("关键词回复内容不能为空");
      return values;
    }
    if (type === "scheduled-messages") {
      const scheduleType = String(snapshotField(snapshot, "schedule_type", "daily"));
      const scheduleTime = String(snapshotField(snapshot, "schedule_time", "09:00"));
      const intervalMinutes = Number(snapshotField(snapshot, "interval_minutes", 60));
      const values = {
        text: String(snapshotField(snapshot, "text")).trim(),
        buttons: parseTemplateButtonsText(snapshotField(snapshot, "buttons_text")),
        schedule_type: scheduleType,
        schedule_time: scheduleTime,
        interval_minutes: intervalMinutes,
        pin_message: Boolean(snapshotField(snapshot, "pin_message", false)),
        unpin_previous: Boolean(snapshotField(snapshot, "unpin_previous", false)),
        auto_delete: Boolean(snapshotField(snapshot, "auto_delete", false)),
        disable_link_preview: Boolean(snapshotField(snapshot, "disable_link_preview", true)),
      };
      if (includeEnabled) values.enabled = Boolean(snapshotField(snapshot, "enabled", true));
      if (!values.text) throw new Error("定时消息内容不能为空");
      if (scheduleType === "daily" && !/^([01]\d|2[0-3]):[0-5]\d$/.test(scheduleTime)) throw new Error("定时消息发送时间格式无效");
      if (scheduleType === "interval" && (!Number.isInteger(intervalMinutes) || intervalMinutes < 5 || intervalMinutes > 10080)) throw new Error("定时消息间隔需为 5-10080 分钟");
      return values;
    }
    if (type === "rules") {
      const values = {
        rule_type: String(snapshotField(snapshot, "rule_type", "keyword")),
        pattern: String(snapshotField(snapshot, "pattern")).trim(),
        action: String(snapshotField(snapshot, "action", "warn")),
      };
      if (includeEnabled) values.enabled = Boolean(snapshotField(snapshot, "enabled", true));
      if (!values.pattern) throw new Error("群规内容不能为空");
      return values;
    }
    const contentValue = String(snapshotField(snapshot, "content")).trim();
    if (!contentValue) throw new Error("永久记忆不能为空");
    return { content: contentValue };
  }

  function parseResourceDraftDescriptor(key) {
    const parts = String(key).split(":");
    if (parts[0] === "entry") return { kind: "update", groupId: parts[1], type: parts[2], id: parts.slice(3).join(":") };
    if (parts[0] === "rule") return { kind: "update", groupId: parts[1], type: "rules", id: parts.slice(2).join(":") };
    if (parts[0] === "memory") return { kind: "update", groupId: parts[1], type: "memories", id: parts.slice(2).join(":") };
    if (parts[0] === "create") return { kind: "create", groupId: parts[1], type: parts.slice(2).join(":"), id: "" };
    return null;
  }

  function readResourceDraft(key, snapshot) {
    const { groupId, type, id, kind } = parseResourceDraftDescriptor(key);
    try {
      return valuesFromResourceSnapshot(type, snapshot, { includeEnabled: kind === "update" });
    } catch (error) {
      // The draft may be on another tab or another page of a resource list.
      const index = resourceArray(groupId, type).findIndex(item => String(item.id) === id);
      if (index >= 0) {
        state.listPages.set(`group:${groupId}:${type}`, Math.floor(index / LIST_PAGE_SIZE) + 1);
        if (state.activeTab === "groups") renderContent();
      }
      revealGroupSection(groupId, RESOURCE_TYPE_META[type].category);
      const form = [...content.querySelectorAll(RESOURCE_DRAFT_FORM_SELECTOR)].find(row => resourceDraftFormKey(row) === key);
      if (form) {
        const control = form.querySelector(":invalid")
          || [...form.querySelectorAll("[required]")].find(input => !input.value.trim())
          || form.elements.buttons_text || form.elements[0];
        revealGroupControl(control);
        control.focus({ preventScroll: true });
        control.scrollIntoView({ block: "center" });
      }
      throw error;
    }
  }

  function collectDeferredResourceOperations() {
    captureResourceFormDrafts();
    const operations = [...state.pendingResourceDeletes.values()].map(operation => ({ ...operation, kind: "delete" }));
    const stagedEditKeys = new Set();
    for (const [operationKey, operation] of state.pendingResourceCreates.entries()) {
      const editKey = resourceEditDraftKey(operation.groupId, operation.type, operation.id);
      stagedEditKeys.add(editKey);
      const snapshot = state.resourceFormDrafts.get(editKey);
      const values = snapshot
        ? readResourceDraft(editKey, snapshot)
        : clone(operation.values);
      operations.push({ ...operation, operationKey, editKey, kind: "create", values });
    }
    for (const [key, snapshot] of state.resourceFormDrafts.entries()) {
      if (stagedEditKeys.has(key)) continue;
      const descriptor = parseResourceDraftDescriptor(key);
      if (!descriptor || !["keyword-replies", "scheduled-messages", "rules", "memories"].includes(descriptor.type)) continue;
      if (descriptor.kind === "update" && state.pendingResourceDeletes.has(resourceOperationKey(descriptor.groupId, descriptor.type, descriptor.id))) continue;
      operations.push({
        ...descriptor,
        sourceKey: key,
        values: readResourceDraft(key, snapshot),
      });
    }
    const order = { delete: 0, update: 1, create: 2 };
    return operations.sort((left, right) => order[left.kind] - order[right.kind]);
  }

  async function persistConfigChanges() {
    const requiresRestart = restartChanges().length > 0;
    const result = await apiFetch("/api/v1/settings", {
      method: "PUT",
      body: JSON.stringify({
        revision: state.document.revision,
        config: stripSecrets(state.config),
        secret_changes: clone(state.secretChanges),
      }),
    });
    const savedDocument = result?.document || result;
    if (savedDocument?.config) {
      applySecretResults();
      applySettingsDocument({
        ...state.document,
        ...savedDocument,
        configured_secrets: savedDocument.configured_secrets || [...state.configuredSecrets],
        bootstrap: savedDocument.bootstrap || state.document.bootstrap,
        restart_required_paths: savedDocument.restart_required_paths || state.document.restart_required_paths,
      });
    } else {
      applySecretResults();
      state.document.revision = result?.revision ?? (Number(state.document.revision) + 1);
      state.baseline = clone(state.config);
      state.secretChanges = {};
    }
    return requiresRestart;
  }

  async function persistGroupChanges(group) {
    const baseline = state.groupBaselines.get(String(group.id)) || {};
    const apiModelQuerySecretChange = groupApiModelQuerySecretChange(group.id);
    const changedSettings = Object.fromEntries(
      Object.entries(group.settings).filter(
        ([key, value]) => GROUP_EDITABLE_KEYS.has(key) && !sameValue(value, baseline[key]),
      ),
    );
    const result = await apiFetch(`/api/v1/groups/${encodeURIComponent(group.id)}/settings`, {
      method: "PUT",
      body: JSON.stringify({
        revision: group.revision,
        settings: clone(changedSettings),
        ...(apiModelQuerySecretChange
          ? { api_model_query_secret_change: clone(apiModelQuerySecretChange) }
          : {}),
      }),
    });
    const returnedSettings = result?.settings || result?.group?.settings;
    if (returnedSettings) group.settings = normalizeGroupSettings(returnedSettings);
    else if (apiModelQuerySecretChange) {
      group.settings.api_model_query_api_key_configured = apiModelQuerySecretChange.action === "replace";
    }
    if (result?.group?.revision) group.revision = String(result.group.revision);
    state.groupTemplateButtonDrafts.delete(String(group.id));
    state.groupApiModelQuerySecretChanges.delete(String(group.id));
    state.groupBaselines.set(String(group.id), clone(group.settings));
    return result?.permission_apply;
  }

  function applySavedResourceOperation(operation, result) {
    const meta = RESOURCE_TYPE_META[operation.type];
    const list = resourceArray(operation.groupId, operation.type);
    if (operation.kind === "delete") {
      const index = list.findIndex(item => String(item.id) === String(operation.id));
      if (index >= 0) list.splice(index, 1);
      state.pendingResourceDeletes.delete(resourceOperationKey(operation.groupId, operation.type, operation.id));
      const editKey = resourceEditDraftKey(operation.groupId, operation.type, operation.id);
      state.resourceFormDrafts.delete(editKey);
      state.resourceFormBaselines.delete(editKey);
      bumpGroupResourceMutationEpoch(operation.groupId);
      return;
    }
    const document = result?.[meta.response];
    if (!document) throw new Error(`${meta.label}保存响应缺少数据`);
    if (operation.kind === "update") {
      const item = list.find(row => String(row.id) === String(operation.id));
      if (item) Object.assign(item, document);
      state.resourceFormDrafts.delete(operation.sourceKey);
      state.resourceFormBaselines.delete(operation.sourceKey);
      bumpGroupResourceMutationEpoch(operation.groupId);
      return;
    }
    if (operation.operationKey) {
      const temporaryIndex = list.findIndex(item => String(item.id) === String(operation.id));
      if (temporaryIndex >= 0) list.splice(temporaryIndex, 1);
      upsertResourceRow(operation.groupId, operation.type, document);
      state.pendingResourceCreates.delete(operation.operationKey);
      state.resourceFormDrafts.delete(operation.editKey);
      state.resourceFormBaselines.delete(operation.editKey);
    } else {
      upsertResourceRow(operation.groupId, operation.type, document);
      state.resourceFormDrafts.delete(operation.sourceKey);
      state.resourceFormBaselines.delete(operation.sourceKey);
    }
    bumpGroupResourceMutationEpoch(operation.groupId);
  }

  async function persistResourceOperation(operation) {
    const base = `/api/v1/groups/${encodeURIComponent(operation.groupId)}/${operation.type}`;
    if (operation.kind === "delete") {
      const result = await apiFetch(`${base}/${encodeURIComponent(operation.id)}`, { method: "DELETE" });
      applySavedResourceOperation(operation, result);
      return;
    }
    const url = operation.kind === "update" ? `${base}/${encodeURIComponent(operation.id)}` : base;
    const result = await apiFetch(url, {
      method: operation.kind === "update" ? "PATCH" : "POST",
      body: JSON.stringify(clone(operation.values)),
    });
    applySavedResourceOperation(operation, result);
  }

  async function saveAllChanges() {
    if (
      state.loading
      || state.saving
      || state.reloadingGroups
      || state.accessMutating
      || state.immediateMutations > 0
      || state.groupPermissionLoads.size > 0
      || !hasUnsavedChanges()
    ) return;
    captureResourceFormDrafts();
    const invalidResourceForm = [...content.querySelectorAll(RESOURCE_DRAFT_FORM_SELECTOR)].find(form => (
      state.resourceFormDrafts.has(resourceDraftFormKey(form)) && !form.checkValidity()
    ));
    if (invalidResourceForm) {
      const invalidControl = [...invalidResourceForm.elements].find(control => !control.checkValidity());
      if (invalidControl) revealGroupControl(invalidControl);
      window.requestAnimationFrame(() => {
        invalidControl?.focus({ preventScroll: true });
        invalidResourceForm.reportValidity();
        invalidControl?.scrollIntoView({ block: "center", behavior: reduceMotion.matches ? "auto" : "smooth" });
      });
      showToast("请先补全标记的群管理草稿", "error", 5000);
      return;
    }
    let resourceOperations;
    try {
      resourceOperations = collectDeferredResourceOperations();
    } catch (error) {
      showToast(error.message || "请修正群管理草稿", "error", 6000);
      return;
    }
    const configNeedsSave = state.session?.can_manage_global && configDirty();
    if (configNeedsSave) {
      const validationError = validateConfig();
      if (validationError) {
        showToast(validationError, "error", 5000);
        return;
      }
    }
    const groupsToSave = state.groups.filter(groupDirty);
    for (const group of groupsToSave) {
      if (!await validateGroupForSave(group)) return;
    }

    const failures = [];
    const warnings = [];
    let successCount = 0;
    let restartSaved = false;
    state.saving = true;
    groupsToSave.forEach(group => state.groupSaving.add(String(group.id)));
    app.classList.add("is-saving");
    content.setAttribute("aria-busy", "true");
    updateChrome();
    try {
      if (configNeedsSave) {
        try {
          restartSaved = await persistConfigChanges();
          successCount += 1;
        } catch (error) {
          failures.push(error instanceof ApiError && error.status === 409
            ? "全局配置已被其他会话更新"
            : error.message || "全局配置保存失败");
        }
      }
      for (const group of groupsToSave) {
        try {
          const permissionApply = await persistGroupChanges(group);
          successCount += 1;
          if (permissionApply && !permissionApply.applied && !permissionApply.removed) {
            warnings.push(`${group.title || group.id} 已保存，但 Telegram 权限下发失败，后台会自动重试${permissionApply.last_error ? `：${permissionApply.last_error}` : ""}`);
          }
        } catch (error) {
          failures.push(error instanceof ApiError && error.status === 409
            ? `${group.title || group.id} 的群设置已发生变化`
            : `${group.title || group.id}：${error.message || "群设置保存失败"}`);
        }
      }
      for (const operation of resourceOperations) {
        try {
          await persistResourceOperation(operation);
          successCount += 1;
        } catch (error) {
          failures.push(`${RESOURCE_TYPE_META[operation.type]?.label || operation.type}：${error.message || "保存失败"}`);
        }
      }
    } finally {
      state.saving = false;
      state.groupSaving.clear();
      app.classList.remove("is-saving");
      content.setAttribute("aria-busy", "false");
      render();
    }

    if (warnings.length) showToast(warnings.join("；"), "warning", 8000);
    if (failures.length) {
      const prefix = successCount ? `已保存 ${successCount} 项，` : "";
      showToast(`${prefix}${failures.length} 项失败并已保留草稿：${failures.join("；")}`, "error", 9000);
    } else if (successCount) {
      showToast(restartSaved
        ? "已保存全部更改，重启项将在 Bot 重启后生效"
        : "已保存全部更改", restartSaved ? "warning" : "success", 4200);
    }
  }

  function providerReferences(name) {
    const references = [];
    for (const [roleName, meta] of Object.entries(ROLE_META)) {
      const role = state.config.models[roleName];
      if (role.provider === name) references.push(meta.label);
      if ((role.fallbacks || []).some(item => item.provider === name)) references.push(`${meta.label}回退链`);
    }
    return [...new Set(references)];
  }

  function renameProvider(index, oldName, rawName) {
    const provider = state.config.models.providers[index];
    if (!provider) return;
    const newName = String(rawName || "").trim().toLowerCase();
    if (oldName === rawName) return;
    if (!/^[a-z0-9_-]{1,64}$/.test(newName)) {
      provider.name = oldName;
      showToast("供应商名称只能包含字母、数字、下划线和连字符", "error");
      renderContent();
      updateChrome();
      return;
    }
    if (state.config.models.providers.some((item, itemIndex) => itemIndex !== index && item.name === newName)) {
      provider.name = oldName;
      showToast("供应商名称不能重复", "error");
      renderContent();
      updateChrome();
      return;
    }
    provider.name = newName;
    if (oldName && oldName !== newName) {
      for (const roleName of Object.keys(ROLE_META)) {
        const role = state.config.models[roleName];
        if (role.provider === oldName) role.provider = newName;
        for (const fallback of role.fallbacks || []) {
          if (fallback.provider === oldName) fallback.provider = newName;
        }
      }
      const oldSecretPath = `providers.${oldName}.api_key`;
      const newSecretPath = `providers.${newName}.api_key`;
      const pending = state.secretChanges[oldSecretPath];
      delete state.secretChanges[oldSecretPath];
      if (pending?.action === "replace") state.secretChanges[newSecretPath] = pending;
      if (state.configuredSecrets.has(oldSecretPath)) {
        showToast("供应商已重命名；请重新填写其 API Key", "warning", 5500);
      }
    }
    // Keep the next control focused when tabbing out of a renamed provider.
    const row = content.querySelector(`[data-model-row="models.providers.${index}"]`);
    row.querySelector(".model-name").textContent = newName;
    const nameInput = row.querySelector("[data-provider-index]");
    nameInput.value = newName;
    nameInput.dataset.providerOldName = newName;
    const path = `providers.${newName}.api_key`;
    row.querySelector(".model-status").innerHTML = providerKeyStatus(path);
    row.querySelector(".secret-control").closest(".field").outerHTML = secretField(path, "API Key");
    for (const select of content.querySelectorAll('select[data-path$=".provider"]')) {
      const roleName = select.dataset.path.split(".")[1];
      select.innerHTML = providerOptions(getPath(state.config, select.dataset.path),
        !select.required, ROLE_META[roleName].parent);
    }
    refreshRoleInfo();
    updateChrome();
  }

  function refreshRoleInfo() {
    for (const roleName of Object.keys(ROLE_META)) {
      const summary = content.querySelector(`[data-model-row="models.${roleName}"] .model-info`);
      if (summary) summary.textContent = roleInfo(roleName);
    }
  }

  function readControlValue(target) {
    const kind = target.dataset.kind || "string";
    if (kind === "boolean") return target.checked;
    if (kind === "number") return target.value === "" ? null : Number(target.value);
    if (kind === "nonnegative-int") return target.value === "" ? 0 : Number(target.value);
    if (kind === "array") return target.value.split(",").map(value => value.trim()).filter(Boolean);
    if (kind === "nullable-boolean") {
      if (target.value === "") return null;
      return target.value === "true";
    }
    if (kind === "nullable-string") return target.value === "" ? null : target.value;
    if (kind === "nullable-int") return target.value === "" ? null : Number(target.value);
    if (kind === "lower-string") return target.value.trim().toLowerCase();
    if (kind === "json-object") return parseJsonObjectValue(target.value);
    return target.value;
  }

  function updatePathControl(target) {
    try {
      setPath(state.config, target.dataset.path, readControlValue(target));
      target.setCustomValidity("");
    } catch (error) {
      // Invalid parameter drafts follow their model across tab changes and
      // fallback reordering. validateConfig rejects them before persistence.
      if (target.dataset.kind === "json-object") setPath(state.config, target.dataset.path, target.value);
      target.setCustomValidity(error.message || "JSON 参数格式无效");
    }
    if (target.dataset.kind === "json-object") {
      target.setAttribute("aria-invalid", String(!target.validity.valid));
      target.nextElementSibling.textContent = target.validationMessage || PARAMS_HINT;
    }
    if (target.dataset.path.startsWith("models.providers.")) {
      const row = target.closest(".model-row");
      row.querySelector(".model-info").textContent = providerInfo(getPath(state.config, row.dataset.modelRow));
    } else if (/^models\.[^.]+\.(model|provider)$/.test(target.dataset.path)) {
      refreshRoleInfo();
    }
    updateChrome();
  }

  function updateRenderedGroupDirty(groupId) {
    const group = state.groups.find(item => String(item.id) === String(groupId));
    const card = content.querySelector(`[data-group-card] [data-group-id="${CSS.escape(String(groupId))}"]`)?.closest("[data-group-card]");
    if (!group || !card) return;
    const dirty = groupDirty(group) || groupResourceDraftDirty(group.id);
    const headerActions = card.querySelector(".group-marker");
    let marker = headerActions?.querySelector(".group-save-state");
    if (dirty && !marker && headerActions) {
      marker = document.createElement("span");
      marker.className = "group-save-state";
      marker.textContent = "待保存";
      marker.setAttribute("role", "status");
      headerActions.prepend(marker);
    } else if (!dirty && marker) {
      marker.remove();
    }
  }

  function updateGroupCardState(target, group) {
    const card = target.closest("[data-group-card]");
    if (!card) return;
    updateRenderedGroupDirty(group.id);
    const section = target.closest("[data-group-settings-section]");
    if (section) {
      const settingKeys = String(section.dataset.groupSettingKeys || "").split(",").filter(Boolean);
      const sectionDirty = groupSectionDirty(group, settingKeys);
      updateRenderedGroupSectionDirty(section, sectionDirty);
    }
    updateChrome();
  }

  function focusPermissionWindow(index, selector) {
    const card = content.querySelectorAll(".permission-window-card")[index];
    if (!card) return;
    card.open = true;
    const input = card.querySelector(selector);
    input?.focus({ preventScroll: true });
    input?.scrollIntoView({ block: "center" });
  }

  function handlePermissionControl(target) {
    if (!target.matches("[data-permission-control]")) return false;
    const group = state.groups.find(item => String(item.id) === String(target.dataset.groupId));
    const config = group?.settings?.default_permissions;
    if (!group || !config || state.groupSaving.has(String(group.id))) return true;
    if (target.dataset.permissionConfig) {
      config[target.dataset.permissionConfig] = target.type === "checkbox" ? target.checked : target.value;
    } else if (target.dataset.permissionBase) {
      config.base[target.dataset.permissionBase] = target.checked;
    } else {
      const index = Number(target.dataset.windowIndex);
      const window = config.windows[index];
      if (!window) return true;
      if (target.dataset.permissionWindowField) {
        const key = target.dataset.permissionWindowField;
        window[key] = target.dataset.windowKind === "boolean"
          ? target.checked
          : target.dataset.windowKind === "number"
            ? Number(target.value)
            : target.value;
        const head = target.closest(".permission-window-card").querySelector("summary");
        head.querySelector("strong").textContent = window.name || `时段 ${index + 1}`;
        head.querySelector("span").textContent = `${window.start} – ${window.end}${window.enabled ? "" : " · 已停用"}`;
      } else if (target.dataset.permissionWindowDay != null) {
        const day = Number(target.dataset.permissionWindowDay);
        const days = new Set(window.days || []);
        if (target.checked) days.add(day);
        else days.delete(day);
        window.days = [...days].sort((a, b) => a - b);
      } else if (target.dataset.permissionWindowOverride) {
        const key = target.dataset.permissionWindowOverride;
        if (target.value === "") delete window.overrides[key];
        else window.overrides[key] = target.value === "true";
      }
    }
    updateGroupCardState(target, group);
    return true;
  }

  // This control also has data-group-key. Keep input and blur/change on the
  // typed path so the generic group handler never replaces the array with text.
  function handleGroupTemplateButtonsControl(target) {
    if (!target.matches("[data-template-buttons]")) return false;
    const group = state.groups.find(item => String(item.id) === String(target.dataset.groupId));
    if (!group || state.groupSaving.has(String(group.id))) return true;
    try {
      const buttons = parseTemplateButtonsText(target.value);
      group.settings[target.dataset.groupKey] = buttons;
      state.groupTemplateButtonDrafts.set(String(group.id), {
        raw: target.value,
        error: "",
        buttons: clone(buttons),
      });
      target.setCustomValidity("");
    } catch (error) {
      const message = error.message || "内联按钮格式无效";
      state.groupTemplateButtonDrafts.set(String(group.id), {
        raw: target.value,
        error: message,
        buttons: clone(group.settings[target.dataset.groupKey]),
      });
      target.setCustomValidity(message);
    }
    updateGroupCardState(target, group);
    return true;
  }

  content.addEventListener("input", event => {
    const target = event.target;
    if (target.id === "overview-search") {
      document.getElementById("overview-rows").innerHTML = overviewGroupRows(target.value);
      refreshIcons();
      return;
    }
    const resourceForm = target.closest(RESOURCE_DRAFT_FORM_SELECTOR);
    if (resourceForm) {
      syncScheduledFormFields(resourceForm);
      captureResourceFormDraft(resourceForm);
    }
    if (handlePermissionControl(target)) return;
    if (handleGroupTemplateButtonsControl(target)) return;
    if (target.matches("[data-auto-delete-seconds]")) {
      const category = target.dataset.autoDeleteSeconds;
      const overrides = { ...(state.config.bot.auto_delete_category_seconds || {}) };
      const seconds = Number(target.value);
      if (seconds) overrides[category] = seconds;
      else delete overrides[category];
      state.config.bot.auto_delete_category_seconds = overrides;
      updateChrome();
      return;
    }
    if (target.matches("[data-path]")) {
      updatePathControl(target);
      if (state.activeTab === "overview") {
        const wire = content.querySelector(".dashboard-wire");
        if (wire) {
          wire.outerHTML = dashboardWire(state.groups, state.config);
          refreshIcons();
        }
      }
      return;
    }
    if (target.matches("[data-secret-input]")) {
      const path = target.dataset.secretInput;
      const value = target.value;
      if (value) state.secretChanges[path] = { action: "replace", value };
      else delete state.secretChanges[path];
      const modelStatus = target.closest(".model-row")?.querySelector(".model-status");
      if (modelStatus) modelStatus.innerHTML = providerKeyStatus(path);
      const badge = target.closest(".secret-control")?.querySelector(".badge");
      if (badge) {
        badge.className = `badge ${value ? "warning" : state.configuredSecrets.has(path) ? "success" : ""}`.trim();
        badge.textContent = value ? "等待替换" : state.configuredSecrets.has(path) ? "已配置" : "未配置";
      }
      updateChrome();
      return;
    }
    if (target.matches("[data-group-api-model-query-secret-input]")) {
      const group = state.groups.find(item => String(item.id) === String(target.dataset.groupId));
      if (!group || state.groupSaving.has(String(group.id))) return;
      const value = target.value.trim();
      if (value) state.groupApiModelQuerySecretChanges.set(String(group.id), { action: "replace", value });
      else state.groupApiModelQuerySecretChanges.delete(String(group.id));
      const badge = target.closest(".secret-control")?.querySelector(".badge");
      if (badge) {
        badge.className = `badge ${value ? "warning" : group.settings.api_model_query_api_key_configured ? "success" : ""}`.trim();
        badge.textContent = value ? "等待替换" : group.settings.api_model_query_api_key_configured ? "已配置" : "未配置";
      }
      updateGroupCardState(target, group);
      return;
    }
    if (target.matches("[data-prompt-input]")) {
      const key = target.dataset.promptInput;
      state.config.prompts[key] = target.value;
      const dirty = promptDirty(key);
      document.getElementById("prompt-meta").textContent = promptMeta(target.value);
      content.querySelector(".prompt-button.active .prompt-dot").hidden = !dirty;
      content.querySelector("[data-prompt-select] option:checked").textContent = promptOptionText(key);
      content.querySelector('[data-action="restore-prompt"]').disabled = !dirty;
      content.querySelector('[data-action="clear-prompt"]').disabled = !target.value;
      content.querySelector(".prompt-rules")?.classList.toggle("missing", Boolean(missingRulesPlaceholder()));
      updateChrome();
      return;
    }
    if (target.matches("[data-group-key]")) {
      const group = state.groups.find(item => String(item.id) === String(target.dataset.groupId));
      if (!group || state.groupSaving.has(String(group.id))) return;
      group.settings[target.dataset.groupKey] = readControlValue(target);
      updateGroupCardState(target, group);
      return;
    }
    if (target.id === "group-search") {
      state.groupSearch = target.value;
      applyGroupSearchFilter();
      return;
    }
    if (target.matches("[data-access-search]")) {
      const type = target.dataset.accessSearch;
      state.accessSearches[type] = target.value;
      state.listPages.set(`access:${type}`, 1);
      refreshGlobalAccessList(type);
    }
  });

  content.addEventListener("change", event => {
    const target = event.target;
    if (target.matches("[data-reply-mode]")) {
      const group = currentGroup();
      if (!group || String(group.id) !== target.dataset.groupId) return;
      group.settings.mute_all_replies = target.value === "paused";
      // Pausing temporarily must not erase the saved @-only preference.
      if (!group.settings.mute_all_replies) group.settings.at_reply_mode = target.value === "mention";
      updateGroupCardState(target, group);
      return;
    }
    if (target.matches("[data-prompt-select]")) {
      state.promptKey = target.value;
      renderContent();
      animateEntry(content.querySelector(".prompt-editor"));
      content.querySelector("[data-prompt-select]").focus({ preventScroll: true });
      return;
    }
    if (target.id === "group-filter") {
      state.groupFilter = target.value;
      applyGroupSearchFilter();
      return;
    }
    const resourceForm = target.closest(RESOURCE_DRAFT_FORM_SELECTOR);
    if (resourceForm) {
      syncScheduledFormFields(resourceForm);
      captureResourceFormDraft(resourceForm);
    }
    if (handlePermissionControl(target)) return;
    if (handleGroupTemplateButtonsControl(target)) return;
    if (target.matches("[data-call-admin-target]")) {
      const group = state.groups.find(item => String(item.id) === String(target.dataset.groupId));
      if (!group || state.groupSaving.has(String(group.id))) return;
      const boxes = [...content.querySelectorAll(`[data-call-admin-target][data-group-id="${CSS.escape(String(group.id))}"]`)];
      const checked = boxes.filter(box => box.checked).map(box => Number(box.dataset.callAdminTarget));
      // All checked = "mention everyone" (stored as empty so future admins
      // are included automatically).
      group.settings.call_admin_targets = checked.length === boxes.length
        ? []
        : checked.sort((a, b) => a - b);
      updateGroupCardState(target, group);
      return;
    }
    if (target.matches("[data-access-admin-filter]")) {
      state.accessAdminGroup = target.value;
      state.listPages.set("access:admins", 1);
      renderContent();
      return;
    }
    if (target.matches("[data-auto-delete-category]")) {
      const selected = [...content.querySelectorAll("[data-auto-delete-category]:checked")]
        .map(control => control.dataset.autoDeleteCategory);
      state.config.bot.auto_delete_categories = selected;
      const category = target.dataset.autoDeleteCategory;
      const modeSelect = content.querySelector(
        `[data-auto-delete-mode="${CSS.escape(category)}"]`,
      );
      if (modeSelect) modeSelect.disabled = !target.checked;
      const secondsInput = content.querySelector(
        `[data-auto-delete-seconds="${CSS.escape(category)}"]`,
      );
      if (secondsInput) {
        secondsInput.disabled = !target.checked || (modeSelect && modeSelect.value === "button");
      }
      updateChrome();
      return;
    }
    if (target.matches("[data-auto-delete-mode]")) {
      const category = target.dataset.autoDeleteMode;
      const modes = { ...(state.config.bot.auto_delete_category_mode || {}) };
      if (target.value === "button") modes[category] = "button";
      else delete modes[category];
      state.config.bot.auto_delete_category_mode = modes;
      const secondsInput = content.querySelector(
        `[data-auto-delete-seconds="${CSS.escape(category)}"]`,
      );
      if (secondsInput) secondsInput.disabled = target.value === "button" || target.disabled;
      updateChrome();
      return;
    }
    if (target.matches("[data-path]")) {
      updatePathControl(target);
    }
    if (target.matches("[data-group-key]")) {
      const group = state.groups.find(item => String(item.id) === String(target.dataset.groupId));
      if (!group || state.groupSaving.has(String(group.id))) return;
      group.settings[target.dataset.groupKey] = readControlValue(target);
      updateGroupCardState(target, group);
    }
  });

  content.addEventListener("focusout", event => {
    const target = event.target;
    if (target.matches("[data-provider-index]")) {
      renameProvider(Number(target.dataset.providerIndex), target.dataset.providerOldName, target.value);
    }
  });

  content.addEventListener("click", async event => {
    // Only animate user-driven disclosures. Error links need the final
    // geometry immediately so the browser can scroll to the invalid input.
    const disclosure = event.target.closest("summary")?.parentElement;
    if (disclosure?.matches("details") && !reduceMotion.matches) {
      disclosure.classList.add("user-disclosure");
      window.setTimeout(() => disclosure.classList.remove("user-disclosure"), 280);
    }
    const shortcut = event.target.closest("button");
    if (shortcut?.matches(".dashboard-wire")) {
      showSettingsDialog(shortcut.querySelector("span").textContent, shortcut.querySelector("template").innerHTML);
      return;
    }
    if (shortcut?.id === "show-key-list") {
      const keys = [...state.configuredSecrets].map(key => `<li>${escapeHtml(key)}</li>`);
      showSettingsDialog("已配置密钥", `<p class="dialog-description">仅显示保存过的配置项名称，不展示密钥内容。</p>
        <ul class="key-list">${keys.join("") || "<li>暂无已配置密钥</li>"}</ul>`);
      return;
    }
    if (shortcut?.id === "bootstrap-button") return showBootstrap();
    if (shortcut?.id === "find-group") {
      const search = document.getElementById("overview-search");
      search.hidden = !search.hidden;
      shortcut.setAttribute("aria-expanded", String(!search.hidden));
      if (search.hidden) {
        search.value = "";
        search.dispatchEvent(new Event("input", { bubbles: true }));
      } else search.focus();
      return;
    }
    if (shortcut?.dataset.openGroup) return openGroupSettings(shortcut.dataset.openGroup);
    if (shortcut?.dataset.openModel) return openModelSetting(shortcut.dataset.openModel);
    if (shortcut?.dataset.subpage) return selectSection(Number(shortcut.dataset.subpage));
    const button = event.target.closest("[data-action]");
    if (!button) return;
    const action = button.dataset.action;
    if (action === "retry-load") {
      loadAll();
      return;
    }
    if (action === "reset-group-filter") {
      clearGroupFilter();
      document.getElementById("group-search")?.focus();
      return;
    }
    if (action === "toggle-group-card") return openGroupSettings(button.dataset.groupId);
    if (action === "group-list") return returnToGroupList();
    if (action === "group-categories") return groupCategories();
    if (action === "switch-group") return showGroupSwitcher(button);
    if (action === "jump-group-section") {
      revealGroupSection(button.dataset.groupId, button.dataset.groupSection);
      return;
    }
    if (action === "list-page") {
      state.listPages.set(button.dataset.listKey, Number(button.dataset.page) || 1);
      renderContent();
      return;
    }
    if (action === "add-provider") {
      const existing = new Set(state.config.models.providers.map(item => item.name));
      let suffix = state.config.models.providers.length + 1;
      let name = `provider${suffix}`;
      while (existing.has(name)) name = `provider${++suffix}`;
      state.config.models.providers.push({
        name,
        provider: "openai",
        api_key: "",
        api_base: "",
        stream: false,
        chat_endpoint: "auto",
      });
      renderContent();
      updateChrome();
      focusModelSetting(`models.providers.${state.config.models.providers.length - 1}.name`);
      content.querySelector("[data-provider-index]:focus")?.select();
      return;
    }
    if (action === "remove-provider") {
      const index = Number(button.dataset.index);
      const provider = state.config.models.providers[index];
      if (!provider) return;
      if (state.config.models.providers.length <= 1) {
        showToast("至少需要保留一个模型供应商", "error");
        return;
      }
      const references = providerReferences(provider.name);
      if (references.length) {
        showToast(`请先移除以下引用：${references.join("、")}`, "warning", 6000);
        return;
      }
      if (!await askConfirmation("删除供应商", `确认删除 ${provider.name}？对应的已保存密钥也会在保存配置时清除。`)) return;
      state.config.models.providers.splice(index, 1);
      state.openModelRows.delete(`models.providers.${index}`);
      delete state.secretChanges[`providers.${provider.name}.api_key`];
      renderContent();
      updateChrome();
      return;
    }
    if (action === "add-fallback") {
      const role = state.config.models[button.dataset.role];
      const provider = state.config.models.providers[0]?.name || "";
      role.fallbacks.push({ provider, model: "", request_params: {} });
      renderContent();
      updateChrome();
      focusModelSetting(`models.${button.dataset.role}.fallbacks.${role.fallbacks.length - 1}.provider`);
      return;
    }
    if (action === "move-fallback") {
      const fallbacks = state.config.models[button.dataset.role].fallbacks;
      const index = Number(button.dataset.index);
      const next = index + Number(button.dataset.step);
      if (!fallbacks[next]) return;
      [fallbacks[index], fallbacks[next]] = [fallbacks[next], fallbacks[index]];
      renderContent();
      updateChrome();
      focusModelSetting(`models.${button.dataset.role}.fallbacks.${next}.provider`);
      return;
    }
    if (action === "remove-fallback") {
      state.config.models[button.dataset.role].fallbacks.splice(Number(button.dataset.index), 1);
      renderContent();
      updateChrome();
      return;
    }
    if (action === "secret-clear") {
      const path = button.dataset.secretPath;
      state.secretChanges[path] = { action: "clear" };
      renderContent();
      updateChrome();
      return;
    }
    if (action === "secret-undo") {
      delete state.secretChanges[button.dataset.secretPath];
      renderContent();
      updateChrome();
      return;
    }
    if (action === "group-api-model-query-secret-clear") {
      state.groupApiModelQuerySecretChanges.set(String(button.dataset.groupId), { action: "clear" });
      renderContent();
      updateChrome();
      return;
    }
    if (action === "group-api-model-query-secret-undo") {
      state.groupApiModelQuerySecretChanges.delete(String(button.dataset.groupId));
      renderContent();
      updateChrome();
      return;
    }
    if (action === "select-prompt") {
      state.promptKey = button.dataset.promptKey;
      renderContent();
      animateEntry(content.querySelector(".prompt-editor"));
      content.querySelector(".prompt-button.active").focus({ preventScroll: true });
      return;
    }
    if (action === "insert-rules") {
      const editor = content.querySelector("[data-prompt-input]");
      editor.setRangeText("{rules_json}", editor.selectionStart, editor.selectionEnd, "end");
      editor.dispatchEvent(new Event("input", { bubbles: true }));
      editor.focus();
      return;
    }
    if (action === "restore-prompt") {
      const key = state.promptKey;
      if (!await askConfirmation("撤回修改", `恢复「${PROMPT_META[key]}」上次保存的内容？其他提示词不受影响。`)) return;
      state.config.prompts[key] = state.baseline.prompts[key];
      renderContent();
      updateChrome();
      return;
    }
    if (action === "clear-prompt") {
      const key = state.promptKey;
      if (!await askConfirmation("使用内置提示词", `清空「${PROMPT_META[key]}」的内容？保存后将使用内置提示词。`)) return;
      state.config.prompts[key] = "";
      renderContent();
      updateChrome();
      return;
    }
    if (action === "load-call-admin-targets") {
      loadCallAdminTargets(button.dataset.groupId);
      return;
    }
    if (action === "load-group-permissions") {
      loadGroupPermissions(button.dataset.groupId);
      return;
    }
    if (action === "add-permission-window") {
      const group = state.groups.find(item => String(item.id) === String(button.dataset.groupId));
      const config = group?.settings?.default_permissions;
      if (!group || !config || state.groupSaving.has(String(group.id))) return;
      const ids = new Set(config.windows.map(window => window.id));
      let id = `window_${Date.now().toString(36)}`;
      while (ids.has(id)) id += "x";
      const firstField = state.permissionFields.find(field => field.key === "can_send_photos")?.key
        || state.permissionFields[0]?.key;
      config.windows.push({
        id,
        name: "夜间模式",
        enabled: true,
        start: "23:00",
        end: "07:00",
        days: [0, 1, 2, 3, 4, 5, 6],
        priority: 0,
        overrides: firstField ? { [firstField]: false } : {},
      });
      renderContent();
      focusPermissionWindow(config.windows.length - 1, '[data-permission-window-field="name"]');
      updateChrome();
      return;
    }
    if (action === "remove-permission-window") {
      const group = state.groups.find(item => String(item.id) === String(button.dataset.groupId));
      const config = group?.settings?.default_permissions;
      if (!group || !config || state.groupSaving.has(String(group.id))) return;
      config.windows.splice(Number(button.dataset.windowIndex), 1);
      renderContent();
      updateChrome();
      return;
    }
    if (action === "trigger-patrol") {
      const groupId = button.dataset.groupId;
      if (!await askConfirmation(
        "手动触发巡检",
        "将立即分批检查该群所有已知成员的名字和简介；违规者会被禁言并要求真人质询。确认开始？",
      )) return;
      button.disabled = true;
      try {
        await apiFetch(`/api/v1/groups/${encodeURIComponent(groupId)}/patrol`, { method: "POST" });
        showToast("巡检已开始，将在后台分批执行");
      } catch (error) {
        showToast(error.message || "巡检启动失败", "error", 6000);
      } finally {
        button.disabled = false;
      }
      return;
    }
    if (action === "load-group-resources") {
      captureResourceFormDrafts();
      const preservingDrafts = groupResourceDraftDirty(button.dataset.groupId);
      await loadGroupResources(button.dataset.groupId);
      if (preservingDrafts) showToast("数据已刷新；有待保存草稿的分类保留本地内容", "success", 4800);
      return;
    }
    if (action === "load-access") {
      loadAccess();
      return;
    }
    if (action === "delete-access") {
      const type = button.dataset.accessType;
      const id = button.dataset.accessId;
      captureResourceFormDrafts();
      if (type === "authorized-groups") {
        const targetGroup = state.groups.find(group => String(group.id) === String(id));
        if ((targetGroup && groupDirty(targetGroup)) || groupResourceDraftDirty(id)) {
          showToast("该群仍有待保存更改，请先“保存全部”或重新加载并丢弃草稿，再取消授权", "warning", 7000);
          return;
        }
      }
      let url = `/api/v1/${type}/${encodeURIComponent(id)}`;
      if (type === "admins") {
        const [groupId, userId] = String(id).split(":", 2);
        url = `/api/v1/groups/${encodeURIComponent(groupId)}/admins/${encodeURIComponent(userId)}`;
      }
      const accessDeleteMessage = type === "global-bans"
        ? "立即解除该用户的全局封禁？"
        : type === "global-exemptions"
          ? "立即取消该用户的全局资料筛查豁免？"
          : type === "admins"
            ? "立即移除该群管理员？"
            : "立即取消该群组授权？";
      if (!await askConfirmation("确认即时操作", `${accessDeleteMessage} 此操作不会等待“保存全部”。`)) return;
      button.disabled = true;
      beginImmediateMutation();
      const locksWorkspace = type === "authorized-groups";
      if (locksWorkspace) {
        state.accessMutating = true;
        updateChrome();
      }
      try {
        await apiFetch(url, { method: "DELETE" });
        if (type === "authorized-groups") {
          const groupKey = String(id);
          const groupIndex = state.groups.findIndex(group => String(group.id) === groupKey);
          if (groupIndex >= 0) state.groups.splice(groupIndex, 1);
          state.groupBaselines.delete(groupKey);
          state.groupTemplateButtonDrafts.delete(groupKey);
          state.groupApiModelQuerySecretChanges.delete(groupKey);
          state.groupResources.delete(groupKey);
          state.groupResourceLoads.delete(groupKey);
          state.groupPermissionLoads.delete(groupKey);
          state.groupTelegramAdmins.delete(groupKey);
          state.groupCardOpen.delete(groupKey);
          for (const key of [...state.groupSectionOpen.keys()]) {
            if (key.startsWith(`${groupKey}:`)) state.groupSectionOpen.delete(key);
          }
        }
        await loadAccess();
        if (type === "authorized-groups" && !anyGroupDirty() && !anyResourceFormDirty()) {
          await reloadGroups();
        }
        showToast(type === "authorized-groups" && (anyGroupDirty() || anyResourceFormDirty())
          ? "授权已更新；为保留未保存草稿，群组列表暂未刷新"
          : "操作已完成");
      } catch (error) {
        showToast(error.message || "操作失败", "error");
      } finally {
        button.disabled = false;
        if (locksWorkspace) {
          state.accessMutating = false;
          updateChrome();
        }
        endImmediateMutation();
      }
      return;
    }
    if (action === "delete-group-resource") {
      const groupId = button.dataset.groupId;
      const type = button.dataset.resourceType;
      const id = button.dataset.resourceId;
      if (["keyword-replies", "scheduled-messages", "rules", "memories"].includes(type)) {
        queueDeferredResourceDelete(groupId, type, id);
        return;
      }
      const actionText = type === "warnings"
        ? "清零此用户的警告记录"
        : type === "bans"
          ? "立即解除此用户的群内封禁"
          : type === "moderation-exemptions"
            ? "立即取消此用户的审核豁免"
            : "立即取消此用户的回复静默";
      if (!await askConfirmation("确认即时操作", `${actionText}？此操作会立即生效。`)) return;
      button.disabled = true;
      beginImmediateMutation();
      try {
        await apiFetch(`/api/v1/groups/${encodeURIComponent(groupId)}/${type}/${encodeURIComponent(id)}`, { method: "DELETE" });
        applyImmediateResourceDelete(groupId, type, id);
        renderContent();
        showToast("操作已完成");
      } catch (error) {
        showToast(error.message || "删除失败", "error");
      } finally {
        button.disabled = false;
        endImmediateMutation();
      }
      return;
    }
    if (action === "undo-delete-group-resource") {
      undoDeferredResourceDelete(button.dataset.groupId, button.dataset.resourceType, button.dataset.resourceId);
      return;
    }
    if (action === "reload-groups") {
      if (state.loading || state.saving || state.reloadingGroups || state.accessMutating || state.immediateMutations > 0 || state.groupSaving.size) return;
      captureResourceFormDrafts();
      if ((anyGroupDirty() || anyResourceFormDirty()) && !await askConfirmation(
        "刷新群组",
        "刷新会丢弃所有未保存的群组设置和群管理表单草稿。",
      )) return;
      state.groupTemplateButtonDrafts.clear();
      state.groupApiModelQuerySecretChanges.clear();
      clearResourceFormDrafts();
      await reloadGroups();
    }
  });

  const ENTRY_FORM_FIELDS = {
    "keyword-replies": {
      strings: ["keyword", "match_type", "reply_text"],
      booleans: ["pin_message", "auto_delete", "disable_link_preview", "enabled"],
      numbers: [],
    },
    "scheduled-messages": {
      strings: ["text", "schedule_type", "schedule_time"],
      booleans: ["pin_message", "unpin_previous", "auto_delete", "disable_link_preview", "enabled"],
      numbers: ["interval_minutes"],
    },
  };

  function readEntryFormValues(form, type, { includeEnabled }) {
    const spec = ENTRY_FORM_FIELDS[type];
    const values = {};
    for (const name of spec.strings) {
      const control = form.elements[name];
      if (!control || control.disabled) continue;
      values[name] = control.value;
    }
    for (const name of spec.numbers) {
      const control = form.elements[name];
      if (control && !control.disabled) values[name] = Number(control.value);
    }
    for (const name of spec.booleans) {
      if (name === "enabled" && !includeEnabled) continue;
      const control = form.elements[name];
      if (control) values[name] = control.checked;
    }
    const buttonsControl = form.elements.buttons_text;
    if (buttonsControl) values.buttons = parseTemplateButtonsText(buttonsControl.value);
    return values;
  }

  function readDeferredResourceFormValues(form, type, { includeEnabled = false } = {}) {
    if (ENTRY_FORM_FIELDS[type]) return readEntryFormValues(form, type, { includeEnabled });
    if (type === "rules") {
      return {
        rule_type: form.elements.rule_type.value,
        pattern: form.elements.pattern.value,
        action: form.elements.action.value,
        ...(includeEnabled ? { enabled: form.elements.enabled?.checked !== false } : {}),
      };
    }
    if (type === "memories") return { content: form.elements.content.value };
    throw new Error("不支持的草稿类型");
  }

  function deferredResourceDraftItem(type, id, values) {
    if (type === "keyword-replies") return {
      id,
      keyword: values.keyword,
      match_type: values.match_type || "contains",
      reply_text: values.reply_text,
      buttons: clone(values.buttons || []),
      pin_message: Boolean(values.pin_message),
      auto_delete: values.auto_delete !== false,
      disable_link_preview: values.disable_link_preview !== false,
      enabled: values.enabled !== false,
    };
    if (type === "scheduled-messages") return {
      id,
      text: values.text,
      buttons: clone(values.buttons || []),
      schedule_type: values.schedule_type || "daily",
      schedule_time: values.schedule_time || "09:00",
      interval_minutes: Number(values.interval_minutes || 60),
      pin_message: Boolean(values.pin_message),
      unpin_previous: Boolean(values.unpin_previous),
      auto_delete: Boolean(values.auto_delete),
      disable_link_preview: values.disable_link_preview !== false,
      enabled: values.enabled !== false,
    };
    if (type === "rules") return {
      id,
      rule_type: values.rule_type || "keyword",
      pattern: values.pattern,
      action: values.action || "warn",
      enabled: values.enabled !== false,
    };
    return { id, content: values.content || "" };
  }

  function stageDeferredResource(form) {
    const type = form.dataset.resourceForm;
    const meta = RESOURCE_TYPE_META[type];
    if (!meta || !["automation", "rules-memory"].includes(meta.category)) return false;
    syncScheduledFormFields(form);
    captureResourceFormDraft(form);
    if (!form.reportValidity()) return true;
    let values;
    try {
      values = readDeferredResourceFormValues(form, type);
    } catch (error) {
      showToast(error.message || "草稿格式无效", "error", 6000);
      return true;
    }
    const id = `draft-${Date.now().toString(36)}-${++state.resourceDraftSequence}`;
    const operation = { groupId: String(form.dataset.groupId), type, id, values: clone(values) };
    const operationKey = resourceOperationKey(operation.groupId, type, id);
    state.pendingResourceCreates.set(operationKey, operation);
    const list = resourceArray(operation.groupId, type);
    list.unshift(deferredResourceDraftItem(type, id, values));
    const createKey = resourceDraftFormKey(form);
    state.resourceFormDrafts.delete(createKey);
    state.resourceFormBaselines.delete(createKey);
    state.listPages.set(`group:${operation.groupId}:${type}`, 1);
    renderContent();
    updateChrome();
    showToast(`${meta.label}已加入待保存列表`, "success", 2600);
    return true;
  }

  function removePendingResourceCreate(groupId, type, id) {
    const operationKey = resourceOperationKey(groupId, type, id);
    if (!state.pendingResourceCreates.has(operationKey)) return false;
    state.pendingResourceCreates.delete(operationKey);
    state.pendingResourceDeletes.delete(operationKey);
    const list = resourceArray(groupId, type);
    const index = list.findIndex(item => String(item.id) === String(id));
    if (index >= 0) list.splice(index, 1);
    const editKey = resourceEditDraftKey(groupId, type, id);
    state.resourceFormDrafts.delete(editKey);
    state.resourceFormBaselines.delete(editKey);
    renderContent();
    updateChrome();
    return true;
  }

  function queueDeferredResourceDelete(groupId, type, id) {
    if (removePendingResourceCreate(groupId, type, id)) {
      showToast("已移除待新增草稿", "success", 2400);
      return;
    }
    const key = resourceOperationKey(groupId, type, id);
    state.pendingResourceDeletes.set(key, { groupId: String(groupId), type, id: String(id) });
    renderContent();
    updateChrome();
    showToast("已标记删除，点击“保存全部”后生效", "warning", 3600);
  }

  function undoDeferredResourceDelete(groupId, type, id) {
    state.pendingResourceDeletes.delete(resourceOperationKey(groupId, type, id));
    renderContent();
    updateChrome();
  }

  function setRequestFormPending(form, pending) {
    if (pending) form.dataset.requestPending = "true";
    else delete form.dataset.requestPending;
    form.setAttribute("aria-busy", String(pending));
    const submitButton = form.querySelector('[type="submit"]');
    if (submitButton) submitButton.disabled = pending;
  }

  function beginImmediateMutation() {
    state.immediateMutations += 1;
    updateChrome();
  }

  function endImmediateMutation() {
    state.immediateMutations = Math.max(0, state.immediateMutations - 1);
    updateChrome();
  }

  content.addEventListener("submit", async event => {
    const entryEditForm = event.target.closest("[data-entry-edit-form]");
    if (entryEditForm) {
      event.preventDefault();
      syncScheduledFormFields(entryEditForm);
      captureResourceFormDraft(entryEditForm);
      if (!entryEditForm.reportValidity()) return;
      try {
        readEntryFormValues(entryEditForm, entryEditForm.dataset.entryEditForm, { includeEnabled: true });
      } catch (error) {
        showToast(error.message || "内联按钮格式无效", "error", 6000);
        return;
      }
      showToast("修改已记录，点击“保存全部”后生效", "success", 2600);
      return;
    }
    const ruleEditForm = event.target.closest("[data-rule-edit-form]");
    if (ruleEditForm) {
      event.preventDefault();
      captureResourceFormDraft(ruleEditForm);
      if (!ruleEditForm.reportValidity()) return;
      showToast("群规修改已记录，点击“保存全部”后生效", "success", 2600);
      return;
    }
    const memoryEditForm = event.target.closest("[data-memory-edit-form]");
    if (memoryEditForm) {
      event.preventDefault();
      captureResourceFormDraft(memoryEditForm);
      if (!memoryEditForm.reportValidity()) return;
      showToast("记忆修改已记录，点击“保存全部”后生效", "success", 2600);
      return;
    }
    const accessForm = event.target.closest("[data-access-form]");
    if (accessForm) {
      event.preventDefault();
      if (accessForm.dataset.requestPending === "true") return;
      if (!accessForm.reportValidity()) return;
      const type = accessForm.dataset.accessForm;
      const values = Object.fromEntries(new FormData(accessForm).entries());
      for (const key of ["group_id", "user_id"]) if (values[key] != null) values[key] = Number(values[key]);
      let url = `/api/v1/${type}`;
      if (type === "admins") {
        url = `/api/v1/groups/${encodeURIComponent(values.group_id)}/admins`;
        delete values.group_id;
      }
      const accessMessage = type === "authorized-groups"
        ? `立即授权群组 ${values.group_id}？`
        : type === "admins"
          ? `立即添加管理员 ${values.user_id}？`
          : `立即全局封禁用户 ${values.user_id}？`;
      if (!await askConfirmation("确认即时操作", `${accessMessage} 此操作不会等待“保存全部”。`)) return;
      setRequestFormPending(accessForm, true);
      beginImmediateMutation();
      try {
        await apiFetch(url, { method: "POST", body: JSON.stringify(values) });
        await loadAccess();
        if (type === "authorized-groups" && !anyGroupDirty() && !anyResourceFormDirty()) {
          await reloadGroups();
        }
        showToast(type === "authorized-groups" && (anyGroupDirty() || anyResourceFormDirty())
          ? "授权已更新；为保留未保存草稿，群组列表暂未刷新"
          : "操作已完成");
      } catch (error) {
        showToast(error.message || "操作失败", "error");
      } finally {
        setRequestFormPending(accessForm, false);
        endImmediateMutation();
      }
      return;
    }
    const form = event.target.closest("[data-resource-form]");
    if (!form) return;
    event.preventDefault();
    if (form.dataset.requestPending === "true") return;
    if (form.dataset.saveScope === "deferred") {
      stageDeferredResource(form);
      return;
    }
    syncScheduledFormFields(form);
    if (!form.reportValidity()) return;
    const groupId = form.dataset.groupId;
    const type = form.dataset.resourceForm;
    let values;
    try {
      values = ENTRY_FORM_FIELDS[type]
        ? readEntryFormValues(form, type, { includeEnabled: false })
        : Object.fromEntries(new FormData(form).entries());
    } catch (error) {
      showToast(error.message || "内联按钮格式无效", "error", 6000);
      return;
    }
    if (values.user_id != null) values.user_id = Number(values.user_id);
    if (["bans", "moderation-exemptions", "reply-mutes"].includes(type)) {
      const message = type === "bans"
        ? `立即封禁用户 ${values.user_id}？`
        : type === "moderation-exemptions"
          ? `立即将用户 ${values.user_id} 加入审核豁免？`
          : `立即将用户 ${values.user_id} 加入回复静默名单？`;
      if (!await askConfirmation("确认即时操作", `${message} 此操作不会等待“保存全部”。`)) return;
    }
    setRequestFormPending(form, true);
    beginImmediateMutation();
    try {
      const result = await apiFetch(`/api/v1/groups/${encodeURIComponent(groupId)}/${type}`, {
        method: "POST",
        body: JSON.stringify(values),
      });
      applyImmediateResourceCreate(groupId, type, result);
      form.reset();
      renderContent();
      showToast("操作已完成");
    } catch (error) {
      showToast(error.message || "新增失败", "error");
    } finally {
      setRequestFormPending(form, false);
      endImmediateMutation();
    }
  });

  function switchTab(tab) {
    if (state.loading || state.saving || state.reloadingGroups || state.accessMutating || state.immediateMutations > 0) return;
    if (!navItems().some(item => item.id === tab)) return;
    const fromMobileDrawer = app.classList.contains("sidebar-open");
    state.activeTab = tab;
    setMobileSidebarOpen(false);
    updateChrome();
    renderContent({ resetScroll: true });
    if (tab === "access" && !state.access) loadAccess();
    if (fromMobileDrawer) window.requestAnimationFrame(() => content.focus({ preventScroll: true }));
  }

  document.addEventListener("click", event => {
    const nav = event.target.closest("[data-nav]");
    if (nav) {
      if (nav.dataset.nav === "groups") state.groupCardOpen.clear();
      if (nav.dataset.section) state.activeSections.set(nav.dataset.nav, Number(nav.dataset.section));
      switchTab(nav.dataset.nav);
    }
  });

  function setMobileSidebarOpen(open) {
    const nextOpen = Boolean(open && mobileSidebarMedia.matches);
    sidebar.classList.toggle("mobile-open", nextOpen);
    app.classList.toggle("sidebar-open", nextOpen);
    sidebarToggle.setAttribute("aria-expanded", String(nextOpen));
    sidebarToggle.setAttribute("aria-label", nextOpen ? "关闭导航" : "打开导航");
    sidebarToggle.title = nextOpen ? "关闭导航" : "打开导航";
    syncWorkspaceInteractionLock();
    if (nextOpen) {
      window.requestAnimationFrame(() => {
        (sidebar.querySelector(".nav-button.active") || sidebar.querySelector(".nav-button"))?.focus();
      });
    }
  }

  sidebarToggle.addEventListener("click", () => {
    setMobileSidebarOpen(!sidebar.classList.contains("mobile-open"));
  });

  sidebarClose.addEventListener("click", () => {
    setMobileSidebarOpen(false);
    sidebarToggle.focus();
  });

  const handleMobileSidebarMediaChange = event => {
    if (!event.matches && app.classList.contains("sidebar-open")) setMobileSidebarOpen(false);
  };
  if (mobileSidebarMedia.addEventListener) mobileSidebarMedia.addEventListener("change", handleMobileSidebarMediaChange);
  else mobileSidebarMedia.addListener?.(handleMobileSidebarMediaChange);

  app.addEventListener("click", event => {
    if (event.target === app && app.classList.contains("sidebar-open")) {
      setMobileSidebarOpen(false);
      sidebarToggle.focus();
    }
  });

  document.addEventListener("keydown", event => {
    if (!app.classList.contains("sidebar-open")) return;
    if (event.key === "Escape") {
      setMobileSidebarOpen(false);
      sidebarToggle.focus();
      return;
    }
    if (event.key === "Tab") {
      const focusable = [...sidebar.querySelectorAll("button:not([disabled])")];
      if (!focusable.length) return;
      const current = focusable.indexOf(document.activeElement);
      const next = event.shiftKey
        ? (current <= 0 ? focusable.length - 1 : current - 1)
        : (current < 0 || current === focusable.length - 1 ? 0 : current + 1);
      event.preventDefault();
      focusable[next].focus();
    }
  });

  saveButton.addEventListener("click", saveAllChanges);

  reloadButton.addEventListener("click", async () => {
    if (state.loading || state.saving || state.reloadingGroups || state.accessMutating || state.immediateMutations > 0 || state.groupSaving.size) return;
    captureResourceFormDrafts();
    if ((configDirty() || anyGroupDirty() || anyResourceFormDirty()) && !await askConfirmation(
      "重新加载",
      "重新加载会丢弃所有未保存的配置、群组设置和群管理表单草稿。",
    )) return;
    state.groupTemplateButtonDrafts.clear();
    state.groupApiModelQuerySecretChanges.clear();
    clearResourceFormDrafts();
    loadAll();
  });

  window.addEventListener("beforeunload", event => {
    captureResourceFormDrafts();
    if (!configDirty() && !anyGroupDirty() && !anyResourceFormDirty()) return;
    event.preventDefault();
    event.returnValue = "";
  });

  if (tg?.isVersionAtLeast?.("6.1")) tg.BackButton?.onClick(groupBack);
  document.addEventListener("keydown", event => {
    if (event.key !== "Escape" || event.defaultPrevented || settingsDialog.open || confirmDialog.open ||
        event.target.matches("input, textarea, select") || event.target.closest(".sidebar, .topbar")) return;
    groupBack();
  });
  applyTheme();
  telegramInit();
  updateNavigation();
  refreshIcons();
  loadAll({ keepTab: false });
})();
