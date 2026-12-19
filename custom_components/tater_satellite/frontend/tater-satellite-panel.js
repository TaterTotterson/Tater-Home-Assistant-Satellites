const studioModuleUrl = new URL("./dashboard-studio.js", import.meta.url);
studioModuleUrl.search = new URL(import.meta.url).search;
const { DashboardStudio, studioStyles } = await import(studioModuleUrl.href);

const API = "tater/satellite/v1";
const ACCENT = "#e87b40";
const TATER_HOSTED_USB_FLASHER_URL = "https://taterassistant.com/usb-flasher/";
const PANEL_ASSET_VERSION = new URL(import.meta.url).searchParams.get("v") || "dev";
const BRAND_LOGO_URL = new URL("./tater-logo.png", import.meta.url);
BRAND_LOGO_URL.search = new URL(import.meta.url).search;
const PANEL_ELEMENT_NAME = `tater-satellite-panel-${
  PANEL_ASSET_VERSION.toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "") || "dev"
}`;
const VOICE_DEFAULT_SETTING_KEYS = new Set([
  "wake_sound_enabled",
  "wake_sound",
  "wake_sound_url",
  "wake_sound_asset_id",
  "muted",
  "tts_preferred_format",
  "continued_chat",
  "barge_in_enabled",
  "aec_enabled",
  "aec_strength_percent",
  "aec_delay_ms",
  "logging_level",
]);
const BLUETOOTH_SETTING_KEYS = new Set(["ble_continuous_scan"]);
const TRAINER_SETTING_KEYS = new Set([
  "capture_wake_audio",
  "capture_close_misses",
  "close_miss_threshold",
  "trainer_app_url",
]);
const WAKE_VERIFIER_SETTING_KEYS = new Set([
  "wake_verifier_threshold",
  "wake_verifier_window_ms",
  "wake_verifier_timeout_ms",
]);
const WORKSPACE_PAGES = [
  { id: "assistant", label: "Assistant", icon: "robot-outline", group: "Tater assistant", description: "Choose who owns each voice turn: Home Assistant Assist or the complete Tater pipeline." },
  { id: "models", label: "Models & speech", icon: "creation-outline", group: "Tater assistant", description: "Connect Tater's language, speech-to-text, and text-to-speech providers." },
  { id: "home-control", label: "Home tools", icon: "home-automation", group: "Tater assistant", description: "Review Mini-Tater’s built-in home and web tools." },
  { id: "hydra", label: "Hydra", icon: "chart-timeline-variant-shimmer", group: "Tater assistant", description: "Tune conversation memory and inspect every built-in tool decision." },
  { id: "satellites", label: "Satellites", icon: "access-point", group: "Your home", description: "Voice around your home, connected directly to Home Assistant." },
  { id: "awareness", label: "Awareness", icon: "camera-iris", group: "Your home", description: "Turn camera events into a picture and a useful description, wherever you want to see them." },
  { id: "doorbell", label: "Doorbell", icon: "doorbell-video", group: "Your home", description: "Welcome visitors with a camera-aware greeting and show the door on your screens." },
  { id: "vision", label: "Vision", icon: "eye-outline", group: "Your home", description: "One shared image-understanding model for Awareness, Doorbell, and Mini-Tater." },
  { id: "audio", label: "Tater Audio", icon: "waveform", group: "Your home", description: "Stereo pairs, room playback, and push-to-talk intercom." },
  { id: "bluetooth", label: "Bluetooth", icon: "bluetooth", group: "Your home", description: "Discover and connect Bluetooth devices through a satellite." },
  { id: "dashboard-studio", label: "Dashboard Studio", icon: "view-dashboard-edit-outline", group: "Your home", description: "Design and refine your Home Assistant dashboards with your own AI model." },
  { id: "defaults", label: "Voice defaults", icon: "microphone", group: "Voice & wake", description: "One shared wake profile, with clear defaults for every satellite." },
  { id: "verifier", label: "Wake Verifier", icon: "text-recognition", group: "Voice & wake", description: "Manage on-device and STT wake verification across your satellites." },
  { id: "arbitration", label: "Wake arbitration", icon: "access-point-check", group: "Voice & wake", description: "Choose one satellite to handle a wake when several hear you." },
  { id: "trainer", label: "Wake Word Trainer", icon: "school-outline", group: "Voice & wake", description: "Link your trainer and publish wake words to your satellites." },
  { id: "firmware", label: "Firmware & recovery", icon: "package-variant-closed-check", group: "Maintenance", description: "Update wirelessly or prepare a board-specific USB installer." },
];
const TATER_ONLY_PAGE_IDS = new Set(["models", "home-control", "hydra"]);
const VISION_SETTING_KEYS = new Set(["vision_provider", "vision_base_url", "vision_model", "vision_api_key", "vision_api_key_set"]);
const DEVICE_SETTING_GROUPS = [
  { id: "voice", label: "Voice", sections: ["audio"] },
  { id: "wake", label: "Wake", sections: ["wake", "wake_sound", "feedback", "verifier"] },
  { id: "audio", label: "Audio", sections: ["tts_playback", "audio_output", "output_chain"] },
  { id: "display", label: "Display & lights", sections: ["display", "led"] },
  { id: "quiet", label: "Quiet hours", sections: ["dnd"] },
  { id: "diagnostics", label: "Diagnostics", sections: ["diagnostics"] },
];
const SHARED_SETTING_GROUPS = [
  { id: "conversation", label: "Conversation", sections: ["audio"] },
  { id: "sound", label: "Wake sound", sections: ["wake_sound"] },
  { id: "diagnostics", label: "Diagnostics", sections: ["diagnostics"] },
];
const PICKER_SETTING_KEYS = new Set(["wake_word", "oww_wake_word", "wake_word_catalog_url", "oww_wake_word_catalog_url", "wake_sound"]);

function pickSettings(values, allowedKeys) {
  return Object.fromEntries(
    Object.entries(values || {}).filter(([key]) => allowedKeys.has(key)),
  );
}

const escapeHtml = (value) =>
  String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");

const clone = (value) => JSON.parse(JSON.stringify(value ?? {}));

function webSource(value) {
  if (!value || typeof value.url !== "string" || value.url.length > 2048 || /[\s\u0000-\u001f\u007f\\]/u.test(value.url)) return null;
  try {
    const url = new URL(value.url);
    if (!["https:", "http:"].includes(url.protocol) || !url.hostname || url.username || url.password) return null;
    return { url: url.href, title: String(value.title || url.hostname).slice(0, 200) };
  } catch {
    return null;
  }
}

const isWakeWordCatalogUrl = (value) => {
  try {
    const url = new URL(String(value || ""));
    return (
      url.protocol === "https:" &&
      url.hostname.toLowerCase() === "raw.githubusercontent.com" &&
      /^\/TaterTotterson\/Tater-Wake-Words\/main\/microWakeWordsV[0-9]+\/[^/]+\.json$/i.test(
        url.pathname,
      )
    );
  } catch (_error) {
    return false;
  }
};

const browserUsbCapability = () => {
  if (typeof window === "undefined" || !window.isSecureContext) {
    return {
      available: false,
      message: "Browser USB needs a secure Home Assistant page opened over HTTPS or localhost.",
    };
  }
  const serial = typeof navigator === "undefined" ? null : navigator.serial;
  if (!serial || typeof serial.requestPort !== "function") {
    return {
      available: false,
      message: "This browser session does not expose Web Serial. Open Home Assistant in Chrome or Edge and try again.",
    };
  }
  return {
    available: true,
    message: "Browser USB is ready. The browser will ask you to choose the connected ESP satellite.",
  };
};

const formatApiError = (error) => {
  const seen = new Set();
  const extract = (value) => {
    if (typeof value === "string") return value.trim();
    if (!value || typeof value !== "object" || seen.has(value)) return "";
    seen.add(value);
    for (const key of ["message", "detail", "error", "body", "statusText"]) {
      const message = extract(value[key]);
      if (message) return message;
    }
    try {
      const serialized = JSON.stringify(value);
      if (serialized && serialized !== "{}") return serialized;
    } catch (_error) {
      // Fall through to the generic request error.
    }
    return "";
  };
  return extract(error) || "The request failed. Check the satellite diagnostics and try again.";
};

const formatAge = (timestamp) => {
  const seconds = Math.max(0, Math.round(Date.now() / 1000 - Number(timestamp || 0)));
  if (!timestamp) return "Never";
  if (seconds < 10) return "Just now";
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.round(seconds / 60)}m ago`;
  return `${Math.round(seconds / 3600)}h ago`;
};

const formatBytes = (value) => {
  const bytes = Number(value || 0);
  if (!bytes) return "—";
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${bytes} B`;
};

const formatDateTime = (value) => {
  if (!value) return "Never";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? String(value) : parsed.toLocaleString();
};

const fileToBase64 = async (file) => {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = "";
  const step = 0x8000;
  for (let offset = 0; offset < bytes.length; offset += step) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + step));
  }
  return btoa(binary);
};

class TaterSatellitePanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._data = null;
    this._error = "";
    this._notice = "";
    this._tab = "satellites";
    this._selectedDeviceId = "";
    this._taterDraft = null;
    this._visionDraft = null;
    this._awarenessDraft = null;
    this._awarenessSection = "monitors";
    this._doorbellDraft = null;
    this._doorbellSection = "doorbells";
    this._hydraSection = "ledger";
    this._testMessage = "";
    this._testImages = [];
    this._testConversationId = "tater-panel-test";
    this._studio = new DashboardStudio(this);
    this._globalDraft = null;
    this._arbitrationDraft = null;
    this._wakeDraft = null;
    this._wakeModelPreview = null;
    this._deviceDraft = null;
    this._deviceOriginal = null;
    this._pipelineDraft = "";
    this._dirty = false;
    this._loading = false;
    this._activeLoad = null;
    this._startupAttempts = 0;
    this._haReady = false;
    this._haConnection = null;
    this._onHaReady = connection => {
      if (connection !== this._haConnection || this._haReady || !this.hassReady()) return;
      this._haReady = true;
      this.invalidateLoads();
      this._startupAttempts = 0;
      this.load(Boolean(this._data));
      if (this._tab === "dashboard-studio" && this._data && !this._studio.busy) this._studio.load();
    };
    this._onHaDisconnected = connection => {
      if (connection !== this._haConnection) return;
      this._haReady = false;
      this.invalidateLoads();
      if (!this._data) this.render();
    };
    this._recovery = null;
    this._recoveryBoard = "";
    this._recoveryFlashKind = "factory";
    this._wakeWordCatalog = null;
    this._wakeWordCatalogLastAttempt = 0;
    this._wakeWordCatalogRequest = null;
    this._pollTimer = null;
    this._backgroundRenderPending = false;
    this._renderRevision = 0;
    this._deviceSection = "overview";
    this._voiceSection = "wake";
    this._firmwareSection = "updates";
    this._deviceQuery = "";
    this._roomFilter = "";
    this._dialog = "";
    this._confirmation = null;
    this._picker = null;
    this._pickerQuery = "";
    this._dialogFocus = null;
    this._dirtyScopes = new Set();
    this._deviceDrafts = new Map();
    this._identityDrafts = new Map();
    this._stereoDraft = {};
    this.addEventListener?.("keydown", (event) => this.handleDialogKeydown(event));
  }

  set hass(value) {
    const wasReady = this._haReady;
    this._hass = value;
    const connectionChanged = this.bindHaConnection(value?.connection);
    this._haReady = this.hassReady();
    const darkMode = value?.themes?.darkMode;
    this.style?.setProperty("color-scheme", typeof darkMode === "boolean" ? darkMode ? "dark" : "light" : "light dark");
    if (!this._haReady) {
      if (wasReady) this.invalidateLoads();
      if (!this._data) this.render();
      return;
    }
    if ((connectionChanged || !wasReady || (!this._data && this._startupAttempts === 0)) && !this._loading) this.load(Boolean(this._data));
    if (this._tab === "dashboard-studio") {
      this._studio.updateHass(value);
      if (!wasReady && this._data && !this._studio.catalog && !this._studio.busy) this._studio.load();
    }
  }

  set panel(value) {
    this._panel = value;
  }

  hassReady() {
    return typeof this._hass?.callApi === "function" && this._hass?.connection?.connected !== false;
  }

  bindHaConnection(connection) {
    connection = connection || null;
    if (connection === this._haConnection) return false;
    this._haConnection?.removeEventListener?.("ready", this._onHaReady);
    this._haConnection?.removeEventListener?.("disconnected", this._onHaDisconnected);
    this._haConnection = connection;
    connection?.addEventListener?.("ready", this._onHaReady);
    connection?.addEventListener?.("disconnected", this._onHaDisconnected);
    this.invalidateLoads();
    return true;
  }

  invalidateLoads() {
    // Only invalidate reads. A save or command must never be replayed on reconnect.
    if (this._activeLoad) {
      this._activeLoad = null;
      this._loading = false;
    }
    this._wakeWordCatalogRequest = null;
  }

  connectedCallback() {
    // HA can assign these while the Studio import still delays element definition.
    // Replay early own properties through the setters after the browser upgrades us.
    for (const property of ["panel", "hass"]) {
      if (!Object.prototype.hasOwnProperty.call(this, property)) continue;
      const value = this[property];
      delete this[property];
      this[property] = value;
    }
    this.bindHaConnection(this._hass?.connection);
    this._haReady = this.hassReady();
    if (this._haReady && !this._data) this.load();
    else this.render();
    if (!this._pollTimer) {
      this._pollTimer = window.setInterval(() => {
        if (document.hidden) return;
        if (!this._data) {
          if (this._startupAttempts < 3) this.load(true);
          return;
        }
        if (this.hasActiveInput() || this._tab === "dashboard-studio") return;
        if (this._backgroundRenderPending) {
          this._backgroundRenderPending = false;
          this.render();
          return;
        }
        this.load(true);
      }, 5000);
    }
  }

  disconnectedCallback() {
    if (this._pollTimer) window.clearInterval(this._pollTimer);
    this._pollTimer = null;
    this.bindHaConnection(null);
    this._haReady = false;
    if (this._recovery?.blobUrl) URL.revokeObjectURL(this._recovery.blobUrl);
  }

  async api(method, path, body, { timeoutMs = 0, timeoutMessage = "Home Assistant did not respond in time. Refresh the workspace and try again." } = {}) {
    if (!this.hassReady()) throw new Error("Connecting to Home Assistant. Please try again once it reconnects.");
    const request = this._hass.callApi(method, `${API}/${path}`, body);
    if (!timeoutMs) return request;
    let timer;
    try {
      return await Promise.race([request, new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error(timeoutMessage)), timeoutMs);
      })]);
    } finally { clearTimeout(timer); }
  }

  hasActiveInput() {
    const active = this.shadowRoot?.activeElement;
    return Boolean(
      active?.matches('input, select, textarea, [contenteditable="true"]'),
    );
  }

  settingScope(scope, key = "") {
    if (scope === "device") return `device:${this._selectedDeviceId}`;
    if (scope === "identity") return `identity:${this._selectedDeviceId}`;
    if (scope === "global") {
      if (BLUETOOTH_SETTING_KEYS.has(key)) return "bluetooth";
      if (TRAINER_SETTING_KEYS.has(key)) return "trainer";
      if (WAKE_VERIFIER_SETTING_KEYS.has(key)) return "verifier";
    }
    return scope;
  }

  markDirty(scope, key = "") {
    this._dirtyScopes.add(this.settingScope(scope, key));
    this._dirty = true;
    this.shadowRoot?.querySelectorAll("[data-draft-status]").forEach((node) => {
      node.textContent = this.isScopeDirty(node.dataset.draftStatus) ? "Unsaved changes" : "Settings synchronized";
    });
  }

  isScopeDirty(scope) {
    return this._dirtyScopes.has(this.settingScope(scope));
  }

  clearDirty(...scopes) {
    scopes.forEach((scope) => {
      const key = this.settingScope(scope);
      this._dirtyScopes.delete(key);
      if (key.startsWith("device:")) this._deviceDrafts.delete(key.slice(7));
      if (key.startsWith("identity:")) this._identityDrafts.delete(key.slice(9));
    });
    this._dirty = this._dirtyScopes.size > 0;
  }

  rememberDeviceDraft() {
    if (!this._selectedDeviceId || !this.isScopeDirty("device")) return;
    this._deviceDrafts.set(this._selectedDeviceId, {
      draft: clone(this._deviceDraft), original: clone(this._deviceOriginal),
      pipeline: this._pipelineDraft,
    });
  }

  syncDrafts(data) {
    if (!this._arbitrationDraft || !this.isScopeDirty("arbitration")) {
      this._arbitrationDraft = clone(data.wake_arbitration?.settings || {});
    }
    const fresh = this.prepareSettingsDraft(data.global_settings);
    if (!this._globalDraft) this._globalDraft = fresh;
    else Object.entries(fresh).forEach(([key, value]) => {
      if (!this._dirtyScopes.has(this.settingScope("global", key))) this._globalDraft[key] = value;
    });
    if (!this._wakeDraft || !this.isScopeDirty("wake")) {
      this._wakeDraft = this.prepareSettingsDraft(data.shared_wake_settings || data.wake_family_settings?.echo || data.wake_family_settings?.mww || {});
    }
    if (!this._taterDraft || !this.isScopeDirty("tater")) {
      this._taterDraft = clone(data.tater_assistant?.settings || {});
    }
    if (!this._visionDraft || !this.isScopeDirty("vision")) {
      this._visionDraft = pickSettings(data.tater_assistant?.settings || {}, VISION_SETTING_KEYS);
    }
    if (!this.isTaterModeSelected() && TATER_ONLY_PAGE_IDS.has(this._tab)) this._tab = "assistant";
    if (this._selectedDeviceId && !this.isScopeDirty("device")) this.prepareDeviceDraft(this._selectedDeviceId, false);
  }

  isTaterModeSelected() {
    return String(this._taterDraft?.assistant_mode || "home_assistant") === "tater";
  }

  visibleWorkspacePages() {
    return WORKSPACE_PAGES.filter((page) => this.isTaterModeSelected() || !TATER_ONLY_PAGE_IDS.has(page.id));
  }

  navigate(tab) {
    if (!this.visibleWorkspacePages().some((page) => page.id === tab)) return;
    this.rememberDeviceDraft();
    this._tab = tab;
    this._selectedDeviceId = "";
    this._dialog = "";
    this.render({ preserveView: false });
    this.scrollIntoView?.({ block: "start" });
    this.shadowRoot.querySelector(".workspace-main")?.scrollTo?.({ top: 0, left: 0 });
    if (tab === "dashboard-studio" && !this._studio.catalog) this._studio.load();
  }

  captureViewState() {
    const root = this.shadowRoot;
    if (!root?.querySelectorAll) return null;
    const scrollSelector = ".workspace-main, .assistant-test-thread, .studio-thread, .studio-preview-scroll, .entity-list, .workspace-dialog, .workspace-dialog-backdrop, pre";
    const internalScroll = [...root.querySelectorAll(scrollSelector)].map((node, index) => ({
      index,
      top: Number(node.scrollTop || 0),
      left: Number(node.scrollLeft || 0),
    })).filter((row) => row.top || row.left);
    const openDetails = [...root.querySelectorAll("details")]
      .map((node, index) => node.open ? index : -1)
      .filter((index) => index >= 0);
    const externalScroll = [];
    const seen = new Set();
    const remember = (node) => {
      if (!node || seen.has(node) || typeof node.scrollTop !== "number") return;
      seen.add(node);
      const top = Number(node.scrollTop || 0);
      const left = Number(node.scrollLeft || 0);
      if (top || left) externalScroll.push({ node, top, left });
    };
    let current = this;
    while (current && !seen.has(current)) {
      remember(current);
      if (current.parentNode) {
        current = current.parentNode;
      } else if (current.host) {
        current = current.host;
      } else {
        const currentRoot = current.getRootNode?.();
        current = currentRoot?.host || null;
      }
    }
    remember(this.ownerDocument?.scrollingElement || globalThis.document?.scrollingElement);
    return { scrollSelector, internalScroll, openDetails, externalScroll };
  }

  restoreViewState(state) {
    if (!state || !this.shadowRoot?.querySelectorAll) return;
    const internalNodes = [...this.shadowRoot.querySelectorAll(state.scrollSelector)];
    state.internalScroll.forEach(({ index, top, left }) => {
      const node = internalNodes[index];
      if (!node) return;
      node.scrollTop = top;
      node.scrollLeft = left;
    });
    const details = [...this.shadowRoot.querySelectorAll("details")];
    state.openDetails.forEach((index) => {
      if (details[index]) details[index].open = true;
    });
    state.externalScroll.forEach(({ node, top, left }) => {
      if (!node?.isConnected && node !== this.ownerDocument?.scrollingElement) return;
      node.scrollTop = top;
      node.scrollLeft = left;
    });
  }

  confirmAction(title, message, label, action) {
    this._dialogFocus = this.shadowRoot.activeElement;
    this._confirmation = { title, message, label, action };
    this.render();
  }

  closeDialog() {
    const focus = this._dialogFocus;
    const action = focus?.dataset?.action;
    const setting = focus?.dataset?.pickSetting;
    this._dialog = "";
    this._confirmation = null;
    this._picker = null;
    this.render();
    const candidates = this.shadowRoot.querySelectorAll("button");
    [...candidates].find((button) => setting ? button.dataset.pickSetting === setting : action && button.dataset.action === action)?.focus();
  }

  handleDialogKeydown(event) {
    const dialog = this.shadowRoot.querySelector(".workspace-dialog");
    if (!dialog) return;
    if (event.key === "Escape") { event.preventDefault(); this.closeDialog(); return; }
    if (event.key !== "Tab") return;
    const controls = [...dialog.querySelectorAll("button, input, select, textarea, a[href], summary")].filter((node) => !node.disabled && node.getClientRects().length);
    const first = controls[0], last = controls.at(-1), active = this.shadowRoot.activeElement;
    if (event.shiftKey && (active === first || !dialog.contains(active))) { event.preventDefault(); last?.focus(); }
    else if (!event.shiftKey && (active === last || !dialog.contains(active))) { event.preventDefault(); first?.focus(); }
  }

  async load(background = false) {
    if (this._loading || !this.hassReady()) return;
    if (!background) this._startupAttempts = 0;
    if (!this._data) this._startupAttempts++;
    const request = {};
    this._activeLoad = request;
    this._loading = true;
    try {
      if (!background) this.render();
      const data = await this.api("GET", "manage", undefined, { timeoutMs: 15000 });
      if (this._activeLoad !== request) return;
      this._data = data;
      this._error = "";
      this.syncDrafts(data);
      this._startupAttempts = 0;
      if (this._tab === "dashboard-studio" && !this._studio.catalog && !this._studio.busy) this._studio.load();
    } catch (error) {
      if (this._activeLoad === request) this._error = formatApiError(error);
    } finally {
      if (this._activeLoad === request) {
        this._activeLoad = null;
        this._loading = false;
        this.renderLoadResult(background);
        // Settings are usable immediately. Remote catalog discovery is optional.
        if (this._data) this.loadWakeWordCatalog();
      }
    }
  }

  renderLoadResult(background = true) {
    if (!background || !this.hasActiveInput()) {
      this._backgroundRenderPending = false;
      this.render();
    } else {
      this._backgroundRenderPending = true;
    }
  }

  async loadWakeWordCatalog() {
    if (this._wakeWordCatalogRequest || !this.hassReady()) return;
    const options = this._wakeWordCatalog?.options;
    const unavailable = !Array.isArray(options) || options.length === 0;
    if (this._wakeWordCatalog && (!unavailable || Date.now() - this._wakeWordCatalogLastAttempt < 30_000)) return;
    const request = {};
    this._wakeWordCatalogRequest = request;
    this._wakeWordCatalogLastAttempt = Date.now();
    try {
      const catalog = await this.api("GET", "wake-word/catalog", undefined, { timeoutMs: 5000 });
      if (this._wakeWordCatalogRequest === request) this._wakeWordCatalog = catalog;
    } catch (error) {
      if (this._wakeWordCatalogRequest === request) this._wakeWordCatalog = { options: [], warning: formatApiError(error) };
    } finally {
      if (this._wakeWordCatalogRequest === request) {
        this._wakeWordCatalogRequest = null;
        if (this._data) this.renderLoadResult();
      }
    }
  }

  async run(action, successMessage = "", savedScopes = []) {
    const savedKeys = savedScopes.map((scope) => this.settingScope(scope));
    this._error = "";
    this._notice = "";
    this._loading = true;
    this.render();
    try {
      await action();
      this._notice = successMessage;
      this.clearDirty(...savedKeys);
      this._loading = false;
      await this.load(true);
    } catch (error) {
      this._error = formatApiError(error);
      this._loading = false;
      this.render();
    }
  }

  render({ preserveView = true } = {}) {
    if (!this.shadowRoot) return;
    const viewState = preserveView ? this.captureViewState() : null;
    const renderRevision = ++this._renderRevision;
    if (this._dialog === "picker" && !(this._data?.settings_schema || []).some((section) => section.fields?.some((field) => field.key === this._picker?.key))) {
      this._dialog = "";
      this._picker = null;
    }
    this.shadowRoot.innerHTML = `
      <style>${this.styles()}${this.workspaceStyles()}${studioStyles}</style>
      <div class="bridge-workspace">
        <header class="workspace-topbar"><img class="workspace-brand" src="${escapeHtml(BRAND_LOGO_URL.href)}" alt="Tater" width="64" height="30"><span class="muted">/</span><span>Home Assistant bridge</span>
          <span class="workspace-connection">${this.renderIcon("home-assistant")} Home Assistant</span>
        </header>
        <div class="workspace-shell">
          ${this.renderNavigation()}
          <main class="workspace-main" ${this._dialog || this._confirmation ? "inert" : ""}>
            ${this.renderHeader()}
            ${this._error ? `<div class="banner error" role="alert">${escapeHtml(this._error)}</div>` : ""}
            ${this._notice ? `<div class="banner success" role="status">${escapeHtml(this._notice)}</div>` : ""}
            ${!this._data ? this.renderLoading() : this.renderBody()}
          </main>
        </div>
      </div>
      ${this.renderDialog()}
    `;
    this.bindEvents();
    if (this._tab === "dashboard-studio") this._studio.mountPreview();
    this.applyDeviceFilter();
    this.shadowRoot.querySelector("[data-dialog-initial]")?.focus();
    this.restoreViewState(viewState);
    window.requestAnimationFrame?.(() => {
      if (this._renderRevision === renderRevision) this.restoreViewState(viewState);
    });
  }

  renderIcon(name) {
    return `<ha-icon icon="mdi:${escapeHtml(name)}" aria-hidden="true"></ha-icon>`;
  }

  renderNavigation() {
    const pages = this.visibleWorkspacePages();
    return `<aside class="workspace-sidebar" ${this._dialog || this._confirmation ? "inert" : ""}>
      <nav aria-label="Bridge sections">${["Tater assistant", "Your home", "Voice & wake", "Maintenance"].map((group) => `
        <div class="workspace-nav-group"><span class="workspace-eyebrow">${group}</span>
          ${pages.filter((page) => page.group === group).map((page) => `
            <button type="button" class="workspace-nav-item" data-tab="${page.id}" ${this._tab === page.id ? 'aria-current="page"' : ""}>
              ${this.renderIcon(page.icon)}<span>${page.label}</span>${this.pageHasDraft(page.id) ? '<span class="draft-dot" aria-label="Unsaved changes"></span>' : ""}
            </button>`).join("")}
        </div>`).join("")}</nav>
      <div class="workspace-sidebar-footer"><strong>${this.renderIcon("home-assistant")} Home Assistant</strong><span>Native Assist satellites</span><span>Local connection</span></div>
    </aside>`;
  }

  pageHasDraft(tab) {
    if (["assistant", "models", "home-control", "hydra"].includes(tab)) return this.isScopeDirty("tater");
    if (tab === "satellites") return [...this._dirtyScopes].some((scope) => scope.startsWith("device:") || scope.startsWith("identity:"));
    if (tab === "defaults") return this.isScopeDirty("wake") || this.isScopeDirty("global");
    return this.isScopeDirty(tab === "audio" ? "stereo" : tab);
  }

  renderDraftFooter(scope, buttons) {
    return `<footer class="sticky-actions workspace-save-bar"><div><strong data-draft-status="${scope}">${this.isScopeDirty(scope) ? "Unsaved changes" : "Settings synchronized"}</strong><span>${scope === "device" ? "Applies to this satellite." : scope === "doorbell" ? "Applies to this doorbell." : scope === "bluetooth" ? "Applies to satellites using the global Bluetooth setting." : "Applies to the shared profile."}</span></div><div class="row-actions">${buttons}</div></footer>`;
  }

  renderDialog() {
    if (!this._dialog && !this._confirmation) return "";
    let title = "", content = "";
    if (this._confirmation) {
      title = this._confirmation.title;
      content = `<p class="muted">${escapeHtml(this._confirmation.message)}</p><div class="row-actions dialog-actions"><button type="button" data-action="close-dialog">Cancel</button><button type="button" class="primary" data-action="confirm-dialog">${escapeHtml(this._confirmation.label)}</button></div>`;
    } else if (["server", "pairing"].includes(this._dialog)) {
      const pairing = this._data?.pairing || {};
      title = this._dialog === "pairing" ? "Add a satellite" : "Server & pairing";
      content = `<p class="muted">Use this Home Assistant address in the satellite’s setup page. The firmware adds the connection path automatically.</p>
        <div class="workspace-server">${escapeHtml(this._data?.server_address || "Unavailable")}</div>
        <div class="row-actions"><button type="button" data-copy-trainer-url="${escapeHtml(this._data?.server_address || "")}">Copy address</button></div>
        ${this._loading ? '<p class="muted" role="status">Generating pairing code…</p>' : pairing.active ? `
          <span class="workspace-eyebrow">Pairing code</span><div class="pair-code" aria-label="Pairing code">${escapeHtml(pairing.code)}</div>
          <button type="button" data-copy-pairing-code="${escapeHtml(pairing.code)}">Copy code</button>
          <ol class="trainer-steps"><li>Put the satellite into setup mode.</li><li>Enter the Home Assistant address and this pairing code.</li><li>Save and let the satellite reconnect.</li></ol>
        ` : '<button type="button" class="primary" data-action="pair">Generate pairing code</button>'}
        <details><summary>Connection details</summary><div class="workspace-server">${escapeHtml(this._data?.websocket_path || "/api/tater/satellite/v1/ws")}</div></details>`;
    } else if (this._dialog === "stereo") {
      title = "Create stereo pair";
      content = this.renderStereoPairEditor();
    } else if (this._dialog === "groups") {
      title = "Multi-room playback";
      content = `<ol class="trainer-steps"><li>Choose a Home Assistant media player as the group leader.</li><li>Use Join media players to add satellites or saved stereo pairs.</li><li>Use Unjoin media player to return a player to independent playback.</li></ol><p class="muted">Saved pairs retain left/right routing. Standalone satellites play mono in the group. Music Assistant can also discover compatible devices as Sendspin players.</p>`;
    } else if (this._dialog === "picker") {
      const field = (this._data?.settings_schema || []).flatMap((section) => section.fields || []).find((row) => row.key === this._picker?.key);
      if (!field) return "";
      const scope = this._picker.scope;
      const values = { wake: this._wakeDraft, global: this._globalDraft, device: this._deviceDraft }[scope] || {};
      title = `Choose ${field.label.toLowerCase()}`;
      content = `<p class="muted">Choose an option, then save settings to apply it.</p><input type="search" data-picker-search data-dialog-initial aria-label="Find ${escapeHtml(field.label.toLowerCase())}" placeholder="Find an option" value="${escapeHtml(this._pickerQuery)}">${this.renderField(field, values, scope, true)}<p class="muted" data-picker-empty hidden>No matching options. Try another search or refresh the bridge.</p>`;
    }
    return `<div class="workspace-dialog-backdrop" data-dialog-backdrop><section class="workspace-dialog" role="dialog" aria-modal="true" aria-label="${escapeHtml(title)}"><header><h2>${escapeHtml(title)}</h2><button type="button" data-action="close-dialog" ${this._dialog === "picker" && !this._confirmation ? "" : "data-dialog-initial"} aria-label="Close dialog">${this.renderIcon("close")}</button></header>${this._error ? `<div class="banner error" role="alert">${escapeHtml(this._error)}</div>` : ""}${content}</section></div>`;
  }

  workspaceStyles() {
    return `
      :host {
        color-scheme: light dark;
        --workspace-bg: light-dark(#f5f3ef, #111213);
        --workspace-nav: light-dark(#eeece7, #171819);
        --workspace-panel: light-dark(#ffffff, #1b1c1e);
        --workspace-field: light-dark(#f7f6f3, #222426);
        --workspace-text: light-dark(#292622, #f1eee8);
        --workspace-muted: light-dark(#6d665d, #b0a79c);
        --workspace-line: light-dark(#ddd8d0, #343536);
        --workspace-action: light-dark(#b94b1a, #e87b40);
        --workspace-action-text: light-dark(#ffffff, #211207);
        --workspace-good: light-dark(#277348, #82c9a0);
        --tater-accent: light-dark(#ae4316, #ee8954);
        --tater-accent-soft: light-dark(#f5e7de, #34271f);
        --primary-text-color: var(--workspace-text);
        --secondary-text-color: var(--workspace-muted);
        --primary-background-color: var(--workspace-bg);
        --secondary-background-color: var(--workspace-field);
        --card-background-color: var(--workspace-panel);
        --divider-color: var(--workspace-line);
        --input-fill-color: var(--workspace-field);
        --error-color: light-dark(#ae3434, #f0a09b);
        background: var(--workspace-bg); color: var(--workspace-text);
        font: 400 14px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      }
      [hidden] { display: none !important; }
      ha-icon { --mdc-icon-size: 18px; width: 18px; height: 18px; flex: none; vertical-align: middle; }
      button, input, select, textarea, .field, .card { min-width: 0; }
      :is(h1, h2, h3, p) { margin: 0; overflow-wrap: anywhere; }
      :is(h1, h2, h3, strong, b) { font-weight: 500; }
      h1 { font-size: 25px; letter-spacing: -.6px; }
      h2 { font-size: 20px; }
      h3 { font-size: 16px; }
      button { display: inline-flex; align-items: center; justify-content: center; gap: 7px; min-height: 35px; padding: 7px 11px; border-radius: 8px; font-size: 12px; font-weight: 500; }
      button:hover:not(:disabled) { background: var(--workspace-field); border-color: var(--workspace-line); }
      button.primary, .firmware-hosted-flasher-link { background: var(--workspace-action); color: var(--workspace-action-text); border-color: transparent; }
      button.primary:hover:not(:disabled), .firmware-hosted-flasher-link:hover { background: color-mix(in srgb, var(--workspace-action) 88%, var(--workspace-text)); filter: none; }
      button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, summary:focus-visible { outline: 2px solid var(--tater-accent); outline-offset: 3px; }
      input, select, textarea { min-height: 38px; padding: 9px 10px; border: 1px solid var(--workspace-line); border-radius: 7px; background: var(--workspace-field); color: var(--workspace-text); font: inherit; font-size: 13px; }
      textarea { width: 100%; resize: vertical; line-height: 1.5; }
      input[type=checkbox], input[type=radio] { accent-color: var(--tater-accent); }
      .bridge-workspace { container: tater-bridge / inline-size; min-height: 100vh; }
      .workspace-topbar { display: flex; align-items: center; flex-wrap: wrap; gap: 13px; min-height: 68px; padding: 16px 24px; border-bottom: 1px solid var(--workspace-line); background: var(--workspace-nav); font-size: 13px; }
      .workspace-brand { display: block; flex: none; width: 64px; height: 30px; object-fit: cover; object-position: 50% 25%; filter: drop-shadow(0 0 1px #0008); }
      .workspace-connection { display: flex; align-items: center; gap: 7px; margin-left: auto; color: var(--workspace-muted); font-size: 11px; }
      .workspace-shell { display: grid; grid-template-columns: 190px minmax(0, 1fr); align-items: start; }
      .workspace-sidebar { position: sticky; top: 0; min-height: calc(100vh - 68px); padding: 24px 12px; border-right: 1px solid var(--workspace-line); background: var(--workspace-nav); }
      .workspace-nav-group { display: grid; gap: 4px; margin-bottom: 24px; }
      .workspace-eyebrow { display: block; color: var(--workspace-muted); font-size: 11px; letter-spacing: .08em; text-transform: uppercase; }
      .workspace-nav-group > .workspace-eyebrow { margin: 0 9px 6px; }
      .workspace-nav-item { justify-content: flex-start; padding: 9px; gap: 10px; background: transparent; border-color: transparent; color: var(--workspace-muted); text-align: left; }
      .workspace-nav-item[aria-current] { color: var(--tater-accent); background: var(--tater-accent-soft); border-color: color-mix(in srgb, var(--tater-accent) 24%, transparent); }
      .draft-dot { width: 5px; height: 5px; border-radius: 50%; background: var(--tater-accent); margin-left: auto; flex: none; }
      .workspace-sidebar-footer { display: grid; gap: 3px; padding-top: 16px; margin: 28px 9px 0; border-top: 1px solid var(--workspace-line); color: var(--workspace-muted); font-size: 11px; }
      .workspace-sidebar-footer strong { color: var(--workspace-text); margin-bottom: 3px; }
      .workspace-sidebar-footer ha-icon { width: 16px; height: 16px; --mdc-icon-size: 16px; margin-right: 4px; }
      main.workspace-main { max-width: none; min-width: 0; width: 100%; margin: 0; padding: 24px 24px 90px; }
      .topbar { gap: 16px; flex-wrap: wrap; margin-bottom: 25px; }
      .topbar h1 { margin: 3px 0 5px; }
      .topbar p { color: var(--workspace-muted); max-width: 560px; font-size: 12px; }
      .top-actions, .row-actions { gap: 7px; align-items: center; }
      .workspace-toolbar { display: flex; justify-content: space-between; align-items: center; gap: 14px; flex-wrap: wrap; margin-bottom: 6px; }
      .workspace-summary { display: flex; align-items: center; gap: 13px; flex-wrap: wrap; color: var(--workspace-muted); font-size: 12px; }
      .connection-status { display: inline-flex; align-items: center; gap: 6px; color: var(--workspace-muted); font-size: 11px; white-space: nowrap; }
      .connection-status i { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
      .connection-status.online { color: var(--workspace-good); }
      .workspace-filters { display: flex; gap: 8px; flex-wrap: wrap; }
      .workspace-filters input { width: 170px; }
      .workspace-filters select { width: auto; max-width: 210px; }
      .workspace-device-list { display: grid; }
      .workspace-device-row { display: grid; grid-template-columns: 37px minmax(0, 1fr) auto; gap: 13px; align-items: start; padding: 23px 0; border-bottom: 1px solid var(--workspace-line); }
      .workspace-device-icon { display: grid; place-items: center; height: 43px; width: 37px; border: 1px solid var(--workspace-line); border-radius: 11px; background: var(--workspace-panel); color: var(--workspace-muted); }
      .workspace-device-icon ha-icon { --mdc-icon-size: 20px; width: 20px; height: 20px; }
      .workspace-device-copy { min-width: 0; }
      .workspace-device-name { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin: 0 0 4px; }
      .workspace-device-name h2 { font-size: 14px; margin: 0; }
      .workspace-device-meta { font-size: 11px; color: var(--workspace-muted); margin-bottom: 3px; overflow-wrap: anywhere; }
      .workspace-device-actions { display: grid; justify-items: end; gap: 10px; }
      .secondary-actions button { min-height: 24px; border: 0; padding: 1px 3px; color: var(--workspace-muted); background: transparent; font-size: 11px; }
      .secondary-actions button.danger { color: var(--error-color); }
      .workspace-device-progress { grid-column: 2 / -1; font-size: 11px; }
      .workspace-device-row .device-volume { max-width: 340px; padding: 0; margin: 12px 0 0; border: 0; border-radius: 0; background: transparent; }
      .workspace-device-row .device-volume-icon { display: none; }
      .workspace-device-row .device-volume-head strong, .workspace-device-row .device-volume-head output { font-size: 11px; font-weight: 400; color: var(--workspace-muted); }
      .workspace-device-row .device-volume-range { grid-template-columns: minmax(0, 1fr); }
      .workspace-device-row .device-volume-range > span { display: none; }
      .workspace-filter-empty { padding: 24px 0; }
      .workspace-profile-strip { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; padding: 18px 0; margin-top: 25px; border-top: 1px solid var(--workspace-line); border-bottom: 1px solid var(--workspace-line); font-size: 12px; }
      .workspace-profile-strip strong, .workspace-profile-strip span { display: block; }
      .workspace-profile-strip span { font-size: 11px; margin-top: 3px; }
      .workspace-section-nav { display: flex; gap: 5px; flex-wrap: wrap; margin-bottom: 22px; }
      .workspace-section-nav button { color: var(--workspace-muted); }
      .workspace-section-nav button[aria-current] { background: var(--tater-accent-soft); border-color: var(--tater-accent); color: var(--tater-accent); }
      .awareness-monitor-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(310px, 100%), 1fr)); gap: 16px; }
      .awareness-monitor { margin: 0; display: flex; flex-direction: column; gap: 8px; }
      .awareness-monitor header, .awareness-monitor footer { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
      .awareness-camera-icon, .awareness-step-number { display: grid; place-items: center; color: var(--tater-accent); background: var(--tater-accent-soft); border-radius: 10px; width: 36px; height: 36px; }
      .awareness-monitor dl { display: grid; gap: 12px; margin: 12px 0; }
      .awareness-monitor dl div { display: grid; grid-template-columns: 47px minmax(0, 1fr); gap: 8px; font-size: 12px; }
      .awareness-monitor dt, .awareness-last-run { color: var(--workspace-muted); font-size: 11px; }
      .awareness-monitor dd { margin: 0; overflow-wrap: anywhere; }
      .awareness-monitor footer { margin-top: auto; border-top: 1px solid var(--workspace-line); padding-top: 14px; }
      .awareness-monitor footer .danger { margin-left: auto; }
      .awareness-empty { grid-column: 1 / -1; display: grid; justify-items: center; text-align: center; gap: 13px; padding: 42px 24px; }
      .awareness-empty > ha-icon { --mdc-icon-size: 36px; width: 36px; height: 36px; color: var(--tater-accent); }
      .awareness-empty p { max-width: 420px; }
      .awareness-flow { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; justify-content: center; color: var(--workspace-muted); font-size: 12px; margin: 10px 0; }
      .awareness-setup, .awareness-setup > div { display: flex; align-items: center; gap: 14px; }
      .awareness-setup { justify-content: space-between; flex-wrap: wrap; border-left: 3px solid var(--tater-accent); }
      .awareness-setup p { font-size: 12px; }
      .awareness-editor > .field { max-width: 480px; margin-bottom: 22px; }
      .awareness-enabled { display: flex; flex: none; align-items: center; gap: 7px; font-size: 12px; white-space: nowrap; }
      .awareness-enabled input, .awareness-destination input { width: 18px; min-width: 18px; height: 18px; min-height: 18px; padding: 0; margin: 0; flex: none; }
      .awareness-step { display: grid; grid-template-columns: 30px minmax(0, 1fr); gap: 15px; padding: 22px 0; border-top: 1px solid var(--workspace-line); }
      .awareness-step-number { width: 28px; height: 28px; border-radius: 50%; font-size: 12px; }
      .awareness-step h3 { font-size: 15px; margin: 1px 0 3px; }
      .awareness-step p { font-size: 12px; margin-bottom: 14px; }
      .awareness-step .field { max-width: 520px; }
      .awareness-destinations { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(230px, 100%), 1fr)); gap: 9px; }
      .awareness-destination { display: flex; align-items: center; gap: 10px; padding: 13px; border: 1px solid var(--workspace-line); border-radius: 9px; cursor: pointer; }
      .awareness-destination.selected { border-color: var(--tater-accent); background: var(--tater-accent-soft); }
      .awareness-destination strong, .awareness-destination small { display: block; }
      .awareness-destination strong { font-size: 12px; }
      .awareness-destination small { color: var(--workspace-muted); font-size: 11px; }
      .awareness-options { border-top: 1px solid var(--workspace-line); padding-top: 16px; }
      .awareness-options summary { cursor: pointer; font-size: 12px; color: var(--workspace-muted); }
      .awareness-options .settings-grid { margin-top: 16px; }
      .awareness-editor-note { font-size: 11px; margin-top: 18px; }
      .awareness-event { display: grid; grid-template-columns: 180px minmax(0, 1fr); gap: 20px; padding: 22px 0; border-top: 1px solid var(--workspace-line); }
      .awareness-event-image { aspect-ratio: 16 / 10; border-radius: 9px; overflow: hidden; background: var(--workspace-field); display: grid; place-items: center; color: var(--workspace-muted); }
      .awareness-event-image img { width: 100%; height: 100%; object-fit: contain; }
      .awareness-event p { font-size: 13px; line-height: 1.6; margin-top: 10px; }
      .awareness-deliveries { list-style: none; padding: 0; margin: 10px 0 0; font-size: 11px; display: grid; gap: 5px; color: var(--workspace-muted); }
      .awareness-deliveries ha-icon { --mdc-icon-size: 14px; height: 14px; width: 14px; }
      .awareness-error { color: var(--error-color); }
      .awareness-explainer { display: grid; gap: 10px; justify-items: start; }
      @media (max-width: 650px) { .awareness-event { grid-template-columns: minmax(0, 1fr); gap: 12px; } .awareness-event-image { max-height: 240px; } .awareness-step { gap: 10px; } .awareness-editor .workspace-section-heading { flex-wrap: wrap; } }
      .workspace-back { margin-bottom: 18px; padding-left: 0; border-color: transparent; background: transparent; color: var(--workspace-muted); }
      .workspace-editor-head h2 { font-size: 23px; letter-spacing: -.4px; margin: 3px 0 5px; }
      .workspace-editor-head p { font-size: 12px; }
      .card { border-radius: 11px; padding: 20px; box-shadow: none; overflow-wrap: anywhere; }
      .card > h2, .card > h3 { margin-bottom: 6px; }
      .card > p, .section-description { color: var(--workspace-muted); font-size: 12px; }
      .section-card { margin-bottom: 20px; }
      .grid { grid-template-columns: repeat(auto-fit, minmax(min(290px, 100%), 1fr)); margin-bottom: 20px; }
      .facts { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px 22px; margin: 20px 0; font-size: 13px; }
      .fact { min-width: 0; }
      .fact label { font-weight: 400; text-transform: none; letter-spacing: 0; }
      .fact span { margin-top: 4px; }
      .badge { border-radius: 5px; padding: 3px 6px; font-size: 11px; }
      .badge.online { color: var(--workspace-good); background: color-mix(in srgb, var(--workspace-good) 12%, var(--workspace-panel)); }
      .badge.fail-open { color: var(--tater-accent); background: var(--tater-accent-soft); }
      .settings-grid { grid-template-columns: repeat(auto-fit, minmax(min(230px, 100%), 1fr)); gap: 17px; }
      .field > span, .percentage-range-head span { font-weight: 500; font-size: 12px; }
      .field > small, .section-description, .wake-tuning-card small { font-size: 11px; line-height: 1.55; }
      .toggle-field { display: flex; align-items: center; justify-content: space-between; gap: 12px; min-width: 0; background: var(--workspace-field); border-radius: 8px; font-size: 12px; }
      .toggle-field input { width: 17px; height: 17px; min-height: 17px; flex: none; }
      .asset-row { grid-template-columns: minmax(0, 1fr) auto; }
      .workspace-selection { grid-column: 1 / -1; }
      .workspace-selection-row { display: flex; align-items: center; justify-content: space-between; gap: 13px; padding: 13px 0; border-top: 1px solid var(--workspace-line); border-bottom: 1px solid var(--workspace-line); }
      .workspace-selection-row strong { min-width: 0; overflow-wrap: anywhere; }
      .workspace-selection-row button { flex: none; }
      .wake-tuning-card { border-radius: 9px; }
      .wake-tuning-title { flex-wrap: wrap; }
      .wake-tuning-switch { font-weight: 500; }
      .device-volume { background: var(--workspace-field); border-color: var(--workspace-line); border-radius: 9px; padding: 13px; }
      .device-volume-icon { background: var(--workspace-panel); border-color: var(--workspace-line); }
      .device-volume-range { grid-template-columns: auto minmax(0, 1fr) auto; }
      .device-volume-head output, .percentage-range-head output { font-weight: 500; }
      .sticky-actions.workspace-save-bar { bottom: 0; border: 0; border-top: 1px solid var(--workspace-line); border-radius: 0; padding: 17px 0; margin-top: 24px; background: var(--workspace-bg); backdrop-filter: none; justify-content: space-between; align-items: center; flex-wrap: wrap; }
      .workspace-save-bar > div:first-child { min-width: 0; }
      .workspace-save-bar strong, .workspace-save-bar span { display: block; font-size: 12px; }
      .workspace-save-bar span { font-size: 11px; margin-top: 3px; color: var(--workspace-muted); }
      .workspace-section-heading { display: flex; align-items: start; justify-content: space-between; gap: 16px; flex-wrap: wrap; margin: 0 0 20px; }
      .workspace-section-heading h2 { font-size: 18px; margin-bottom: 5px; }
      .workspace-section-heading p { font-size: 12px; }
      .workspace-wide { grid-column: 1 / -1; }
      .assistant-mode-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; margin-bottom: 18px; }
      .assistant-mode-card { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: start; gap: 13px; padding: 18px; text-align: left; background: var(--workspace-panel); }
      .assistant-mode-card > span:nth-child(2) { display: grid; gap: 4px; }
      .assistant-mode-card strong { font-size: 17px; }
      .assistant-mode-card small { color: var(--workspace-muted); line-height: 1.45; font-weight: 400; }
      .assistant-mode-card > b, .home-scope-card > b { color: var(--workspace-muted); font-size: 11px; font-weight: 500; }
      .assistant-mode-card.active, .home-scope-card.active { border-color: var(--tater-accent); background: var(--tater-accent-soft); box-shadow: inset 0 0 0 1px var(--tater-accent); }
      .assistant-mode-card.active > b, .home-scope-card.active > b { color: var(--tater-accent); }
      .assistant-mode-icon { display: grid; place-items: center; width: 40px; height: 40px; border: 1px solid var(--workspace-line); border-radius: 11px; background: var(--workspace-field); color: var(--workspace-muted); }
      .assistant-mode-icon.tater { color: var(--workspace-action-text); background: var(--tater-accent); border-color: var(--tater-accent); font: 600 20px/1 "Marker Felt", "Segoe Print", sans-serif; }
      .assistant-flow-card, .assistant-test-card, .provider-card, .home-tool-card { margin-bottom: 16px; }
      .assistant-flow { display: grid; grid-template-columns: 1fr auto 1fr auto 1fr auto 1fr; gap: 10px; align-items: center; }
      .assistant-flow > span { display: grid; justify-items: center; gap: 8px; min-height: 84px; padding: 15px 8px; border: 1px solid var(--workspace-line); border-radius: 9px; background: var(--workspace-field); font-size: 12px; text-align: center; }
      .assistant-flow > span ha-icon { color: var(--tater-accent); }
      .assistant-flow > i { color: var(--workspace-muted); font-style: normal; }
      .assistant-test-thread { display: grid; gap: 9px; max-height: 340px; overflow: auto; margin-bottom: 13px; }
      .assistant-test-message { max-width: 82%; padding: 11px 13px; border: 1px solid var(--workspace-line); border-radius: 10px; background: var(--workspace-field); }
      .assistant-test-message.user { justify-self: end; background: var(--tater-accent-soft); border-color: color-mix(in srgb, var(--tater-accent) 35%, var(--workspace-line)); }
      .assistant-test-message span { color: var(--workspace-muted); font-size: 10px; text-transform: uppercase; letter-spacing: .07em; }
      .assistant-test-message p { margin: 4px 0 0; font-size: 13px; line-height: 1.5; white-space: pre-wrap; }
      .assistant-test-message-attachments { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
      .assistant-test-message-attachments small { padding: 4px 7px; border: 1px solid var(--workspace-line); border-radius: 999px; color: var(--workspace-muted); background: var(--workspace-field); }
      .assistant-test-sources { margin-top: 10px; padding-top: 9px; border-top: 1px solid var(--workspace-line); }
      .assistant-test-sources > strong { color: var(--workspace-muted); font-size: 10px; text-transform: uppercase; letter-spacing: .07em; }
      .assistant-test-sources > div { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
      .assistant-test-sources a { display: inline-flex; max-width: 100%; padding: 5px 8px; border: 1px solid var(--workspace-line); border-radius: 8px; color: var(--tater-accent); font-size: 12px; line-height: 1.4; overflow-wrap: anywhere; text-decoration: none; }
      .assistant-test-sources a:hover, .assistant-test-sources a:focus-visible { background: var(--tater-accent-soft); text-decoration: underline; }
      .assistant-test-image-preview { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; margin-bottom: 10px; }
      .assistant-test-image-preview article { display: grid; grid-template-columns: 52px minmax(0, 1fr) auto; gap: 9px; align-items: center; padding: 8px; border: 1px solid var(--workspace-line); border-radius: 10px; background: var(--workspace-field); }
      .assistant-test-image-preview img { width: 52px; height: 52px; border-radius: 7px; object-fit: cover; background: #111; }
      .assistant-test-image-preview span { min-width: 0; display: grid; gap: 3px; }
      .assistant-test-image-preview strong, .assistant-test-image-preview small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .assistant-test-image-preview small { color: var(--workspace-muted); }
      .assistant-test-image-preview button { min-width: 32px; padding: 7px; }
      .assistant-test-compose { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 9px; }
      .assistant-test-compose .assistant-attach-button { min-width: 42px; padding: 8px; }
      .assistant-test-compose input[type="file"] { display: none; }
      .provider-status { display: inline-flex; align-items: center; gap: 6px; color: var(--workspace-muted); font-size: 11px; }
      .provider-status ha-icon { --mdc-icon-size: 17px; width: 17px; height: 17px; }
      .provider-choice { display: inline-flex; gap: 4px; margin-bottom: 16px; padding: 4px; border: 1px solid var(--workspace-line); border-radius: 9px; background: var(--workspace-field); }
      .provider-choice button { min-height: 30px; border-color: transparent; background: transparent; color: var(--workspace-muted); }
      .provider-choice button[aria-current] { background: var(--workspace-panel); border-color: var(--workspace-line); color: var(--tater-accent); }
      .beast-mode-card { display: grid; gap: 18px; }
      .beast-mode-toggle { margin: 0; }
      .beast-role-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
      .beast-role-card { min-width: 0; padding: 15px; border: 1px solid var(--workspace-line); border-radius: 10px; background: var(--workspace-field); }
      .beast-role-card > header { display: grid; gap: 4px; margin-bottom: 14px; }
      .beast-role-card > header span { color: var(--tater-accent); font-size: 10px; text-transform: uppercase; letter-spacing: .07em; }
      .beast-role-card > header strong { font-size: 15px; }
      .beast-role-card > header small { min-height: 34px; color: var(--workspace-muted); line-height: 1.45; }
      .beast-role-card .settings-grid { grid-template-columns: minmax(0, 1fr); }
      .beast-role-card.muted { opacity: .65; }
      .home-scope-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
      .home-scope-card { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 4px 12px; align-items: start; padding: 17px; text-align: left; background: var(--workspace-field); }
      .home-scope-card > span { grid-row: 1 / span 2; color: var(--tater-accent); }
      .home-scope-card > strong { font-size: 14px; }
      .home-scope-card > small { color: var(--workspace-muted); line-height: 1.45; font-weight: 400; }
      .home-scope-card > b { grid-column: 3; grid-row: 1 / span 2; }
      .home-scope-note { display: flex; gap: 9px; align-items: flex-start; margin-top: 14px; padding: 12px; border-radius: 8px; background: var(--workspace-field); color: var(--workspace-muted); font-size: 11px; line-height: 1.5; }
      .home-scope-note ha-icon { flex: none; color: var(--workspace-good); --mdc-icon-size: 18px; width: 18px; height: 18px; }
      .entity-preview-list { display: grid; }
      .entity-preview-list > div { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 11px; align-items: center; padding: 11px 0; border-top: 1px solid var(--workspace-line); }
      .entity-preview-list > div > span { display: grid; place-items: center; width: 32px; height: 32px; border-radius: 8px; background: var(--workspace-field); color: var(--workspace-muted); }
      .entity-preview-list p, .entity-preview-list strong, .entity-preview-list small { display: block; margin: 0; }
      .entity-preview-list small { margin-top: 2px; color: var(--workspace-muted); font-size: 10px; }
      .entity-preview-list > div > b { color: var(--workspace-muted); font-size: 11px; font-weight: 500; }
      .hydra-toggle-list { display: grid; gap: 10px; margin-top: 18px; }
      .hydra-toggle-list .toggle-field { padding: 14px; }
      .hydra-toggle-list .toggle-field span { display: grid; gap: 3px; }
      .hydra-toggle-list .toggle-field small { color: var(--workspace-muted); font-weight: 400; line-height: 1.45; }
      .hydra-metrics-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; margin-bottom: 16px; }
      .hydra-metrics-grid > div { display: grid; gap: 5px; padding: 15px; border: 1px solid var(--workspace-line); border-radius: 9px; background: var(--workspace-panel); }
      .hydra-metrics-grid span { color: var(--workspace-muted); font-size: 10px; text-transform: uppercase; letter-spacing: .06em; }
      .hydra-metrics-grid strong { font-size: 23px; font-weight: 500; }
      .hydra-ledger, .conversation-data-list { display: grid; gap: 9px; }
      .hydra-ledger details, .conversation-data-list > div { border: 1px solid var(--workspace-line); border-radius: 9px; background: var(--workspace-field); }
      .hydra-ledger summary { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 12px; align-items: center; padding: 13px; cursor: pointer; }
      .hydra-ledger summary > span { color: var(--workspace-good); font-size: 10px; text-transform: uppercase; }
      .hydra-ledger summary > strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; }
      .hydra-ledger summary > b { color: var(--workspace-muted); font-size: 10px; font-weight: 500; }
      .hydra-ledger details > dl, .hydra-ledger details > section { margin: 0 13px 13px; padding-top: 12px; border-top: 1px solid var(--workspace-line); }
      .hydra-ledger dl { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 6px 12px; font-size: 11px; }
      .hydra-ledger dt { color: var(--workspace-muted); }
      .hydra-ledger dd { margin: 0; overflow-wrap: anywhere; }
      .hydra-ledger section > .badge { margin-left: 8px; }
      .hydra-ledger section > p { margin: 8px 0; color: var(--workspace-muted); font-size: 11px; }
      .hydra-ledger pre { max-height: 260px; overflow: auto; white-space: pre-wrap; }
      .conversation-data-list > div { padding: 13px; }
      .conversation-data-list span { color: var(--tater-accent); font-size: 10px; text-transform: uppercase; }
      .conversation-data-list p { margin: 6px 0; white-space: pre-wrap; font-size: 12px; }
      .conversation-data-list small { color: var(--workspace-muted); }
      .trainer-hero::after, .device-card::before { display: none; }
      .trainer-mark, .bluetooth-mark { background: var(--tater-accent-soft); color: var(--tater-accent); border-radius: 10px; font-weight: 500; font-size: 18px; width: 40px; height: 40px; }
      .trainer-head h2, .bluetooth-hero h2 { font-size: 18px; }
      .trainer-head .muted, .bluetooth-hero .muted, .editor-head .muted { font-size: 12px; }
      .bluetooth-hero { background: var(--workspace-panel); }
      .bluetooth-pair-grid { grid-template-columns: minmax(0, 1fr) minmax(0, .8fr) auto; }
      .bluetooth-paired-row { gap: 12px; flex-wrap: wrap; }
      .verifier-note { background: var(--workspace-field); border-color: var(--workspace-line); border-radius: 8px; font-size: 12px; }
      .percentage-range-field { padding: 15px; border-radius: 9px; border-color: var(--workspace-line); background: var(--workspace-field); }
      .percentage-range-head output { background: transparent; padding: 0; min-width: auto; }
      .percentage-range-field input[type=range] { border: 0; padding: 0; min-height: 24px; background: transparent; }
      .percentage-range-footer { flex-wrap: wrap; }
      .firmware-hosted-flasher { border-color: var(--workspace-line); background: var(--workspace-field); }
      .firmware-hosted-flasher-link { border-radius: 8px; font-size: 12px; font-weight: 500; }
      .firmware-mode-icon, .firmware-recovery-step-head b { font-weight: 500; }
      .banner { margin: 0 0 20px; border: 1px solid var(--workspace-line); border-radius: 8px; font-size: 12px; }
      .banner.success { background: color-mix(in srgb, var(--workspace-good) 9%, var(--workspace-panel)); color: var(--workspace-good); }
      .banner.error { color: var(--error-color); }
      details { font-size: 12px; }
      summary { font-weight: 500; }
      pre { font-size: 11px; border: 1px solid var(--workspace-line); color: var(--workspace-text); border-radius: 8px; }
      .workspace-loading { display: grid; justify-items: center; gap: 10px; padding: 38px 15px; font-size: 13px; }
      .workspace-loading .spinner { margin: 0 0 10px; }
      .workspace-dialog-backdrop { position: fixed; inset: 0; z-index: 1000; display: flex; justify-content: center; align-items: flex-start; padding: 7vh 18px 20px; background: rgb(5 8 13 / 72%); backdrop-filter: blur(5px); overflow-y: auto; overscroll-behavior: contain; }
      .workspace-dialog { width: min(640px, 100%); max-height: 86dvh; overflow-y: auto; padding: 23px; border: 1px solid var(--workspace-line); border-radius: 13px; background: var(--workspace-panel); box-shadow: 0 25px 70px rgb(0 0 0 / 25%); overscroll-behavior: contain; }
      .workspace-dialog > header { display: flex; justify-content: space-between; align-items: center; gap: 15px; margin-bottom: 20px; }
      .workspace-dialog > header h2 { font-size: 20px; }
      .workspace-dialog p { font-size: 13px; margin-bottom: 16px; }
      .workspace-dialog .row-actions { margin: 16px 0; }
      .workspace-dialog .section-card { padding: 0; border: 0; margin: 0; background: transparent; }
      .workspace-dialog .section-card > h3 { display: none; }
      .workspace-dialog .pair-code { font-size: clamp(28px, 6vw, 40px); font-weight: 500; margin: 12px 0; white-space: normal; }
      .workspace-dialog .workspace-eyebrow { margin-top: 22px; }
      .workspace-server { font: 12px/1.7 ui-monospace, SFMono-Regular, monospace; padding: 12px; border: 1px solid var(--workspace-line); border-radius: 7px; background: var(--workspace-field); overflow-wrap: anywhere; }
      .workspace-picker-options { display: grid; gap: 7px; margin-top: 16px; }
      .workspace-picker-option { display: flex; gap: 11px; align-items: center; padding: 12px; border: 1px solid var(--workspace-line); border-radius: 8px; cursor: pointer; font-size: 13px; }
      .workspace-picker-option:has(input:checked) { background: var(--tater-accent-soft); border-color: var(--tater-accent); }
      .workspace-picker-option input { width: 16px; min-height: 16px; height: 16px; margin: 0; padding: 0; flex: none; }
      .workspace-picker-option span { min-width: 0; overflow-wrap: anywhere; }
      .workspace-picker-option:has(input:disabled) { opacity: .55; cursor: not-allowed; }
      @container tater-bridge (max-width: 850px) {
        .workspace-shell { grid-template-columns: 158px minmax(0, 1fr); }
        .workspace-sidebar { padding-inline: 8px; }
        main.workspace-main { padding-inline: 18px; }
        .workspace-device-row { grid-template-columns: 34px minmax(0, 1fr); gap: 11px; }
        .workspace-device-actions { grid-column: 2; justify-items: start; display: flex; align-items: center; flex-wrap: wrap; }
        .workspace-device-actions > .connection-status { margin-right: auto; }
        .workspace-device-copy .device-volume { max-width: none; }
        .workspace-filters { width: 100%; }
        .workspace-filters input { flex: 1; width: 150px; }
        .firmware-board, .bluetooth-hero, .bluetooth-pair-grid { grid-template-columns: 1fr; }
        .bluetooth-mark { display: none; }
      }
      @container tater-bridge (max-width: 620px) {
        .workspace-topbar { padding: 18px 15px; gap: 10px; }
        .workspace-connection { display: none; }
        .workspace-shell { grid-template-columns: minmax(0, 1fr); }
        .workspace-sidebar { position: static; min-height: 0; border-right: 0; border-bottom: 1px solid var(--workspace-line); padding: 12px; }
        .workspace-sidebar nav { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 5px; }
        .workspace-nav-group { display: contents; }
        .workspace-nav-group > .workspace-eyebrow, .workspace-sidebar-footer { display: none; }
        .workspace-nav-item { font-size: 11px; padding: 8px 6px; }
        main.workspace-main { padding: 18px 15px 90px; }
        .topbar { display: flex; }
        .topbar h1 { font-size: 23px; }
        .workspace-filters select { max-width: 145px; }
        .workspace-editor-head { flex-wrap: wrap; }
        .card { padding: 16px; }
        .facts { gap: 14px; }
        .firmware-hosted-flasher { flex-direction: column; align-items: stretch; }
        .firmware-hosted-flasher-link { text-align: center; }
        .firmware-mode-grid { grid-template-columns: 1fr; }
        .workspace-save-bar .row-actions { width: 100%; }
        .trainer-identity { gap: 10px; }
        .trainer-mark { display: none; }
        .workspace-section-nav button { font-size: 11px; padding: 7px 9px; }
        .assistant-mode-grid, .home-scope-grid, .beast-role-grid { grid-template-columns: 1fr; }
        .assistant-flow { grid-template-columns: 1fr; }
        .assistant-flow > i { transform: rotate(90deg); justify-self: center; }
        .hydra-metrics-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      }
      @container tater-bridge (max-width: 480px) {
        .settings-grid, .wake-tuning-grid { grid-template-columns: minmax(0, 1fr); }
        .workspace-selection-row { flex-wrap: wrap; }
        .workspace-filters input { width: 120px; }
        .assistant-mode-card, .home-scope-card { grid-template-columns: auto minmax(0, 1fr); }
        .assistant-mode-card > b, .home-scope-card > b { grid-column: 2; grid-row: auto; }
        .assistant-test-compose { grid-template-columns: auto minmax(0, 1fr); }
        .assistant-test-compose > .primary { grid-column: 1 / -1; }
        .hydra-metrics-grid { grid-template-columns: 1fr; }
      }
      @media (max-width: 500px) { .workspace-dialog-backdrop { padding: 18px 10px; } .workspace-dialog { padding: 17px; max-height: calc(100dvh - 36px); } .workspace-dialog .settings-grid { grid-template-columns: minmax(0, 1fr); } }
      @media (pointer: coarse) { button, .workspace-nav-item { min-height: 44px; } input:not([type=range]):not([type=checkbox]):not([type=radio]), select, textarea { min-height: 44px; font-size: 16px; } }
      @media (prefers-reduced-motion: reduce) { .spinner { animation: none; } }
    `;
  }

  styles() {
    return `
      :host {
        display: block;
        color: var(--primary-text-color);
        background: var(--primary-background-color);
        min-height: 100vh;
        --tater-accent: ${ACCENT};
        --tater-accent-soft: color-mix(in srgb, ${ACCENT} 16%, transparent);
      }
      * { box-sizing: border-box; }
      main { max-width: 1220px; margin: 0 auto; padding: 24px 22px 80px; }
      h1, h2, h3, p { margin-top: 0; }
      h1 { margin-bottom: 5px; font-size: 28px; }
      h2 { margin-bottom: 8px; font-size: 21px; }
      h3 { margin-bottom: 7px; font-size: 16px; }
      .muted { color: var(--secondary-text-color); }
      .topbar { display: flex; align-items: flex-start; justify-content: space-between; gap: 20px; }
      .top-actions, .row-actions, .tabs { display: flex; gap: 9px; flex-wrap: wrap; }
      button {
        appearance: none;
        border: 1px solid var(--divider-color);
        border-radius: 9px;
        padding: 9px 14px;
        background: var(--card-background-color);
        color: var(--primary-text-color);
        font: inherit;
        font-weight: 600;
        cursor: pointer;
      }
      button:hover:not(:disabled) { border-color: var(--tater-accent); }
      button.primary { color: #fff; background: var(--tater-accent); border-color: var(--tater-accent); }
      button.danger { color: var(--error-color); }
      button:disabled { opacity: .48; cursor: not-allowed; }
      .tabs { margin: 25px 0 18px; border-bottom: 1px solid var(--divider-color); }
      .tab { border: 0; border-radius: 0; background: transparent; padding: 10px 15px 12px; color: var(--secondary-text-color); }
      .tab.active { color: var(--tater-accent); border-bottom: 3px solid var(--tater-accent); }
      .banner { margin: 16px 0; padding: 12px 14px; border-radius: 10px; }
      .banner.error { background: color-mix(in srgb, var(--error-color) 14%, transparent); color: var(--error-color); }
      .banner.success { background: color-mix(in srgb, #2eae67 15%, transparent); color: #20844c; }
      .card {
        background: var(--card-background-color);
        border: 1px solid var(--divider-color);
        border-radius: 14px;
        padding: 18px;
        box-shadow: var(--ha-card-box-shadow, none);
      }
      .pair-card { display: grid; grid-template-columns: 1fr auto; gap: 18px; align-items: center; margin-top: 18px; }
      .server { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; overflow-wrap: anywhere; }
      .pair-code { font-size: 30px; font-weight: 800; letter-spacing: .12em; color: var(--tater-accent); white-space: nowrap; }
      .trainer-hero { position: relative; overflow: hidden; }
      .trainer-hero::after {
        content: "";
        position: absolute;
        width: 190px;
        height: 190px;
        border-radius: 50%;
        right: -70px;
        top: -95px;
        background: var(--tater-accent-soft);
        pointer-events: none;
      }
      .trainer-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 18px; position: relative; z-index: 1; }
      .trainer-identity { display: flex; align-items: center; gap: 13px; }
      .trainer-mark {
        width: 46px;
        height: 46px;
        display: grid;
        place-items: center;
        flex: 0 0 auto;
        border-radius: 13px;
        color: #fff;
        background: var(--tater-accent);
        font-size: 22px;
        font-weight: 850;
      }
      .trainer-status-grid { margin-top: 18px; }
      .trainer-code-card { border-color: color-mix(in srgb, var(--tater-accent) 48%, var(--divider-color)); }
      .trainer-code {
        margin: 12px 0;
        color: var(--tater-accent);
        font-size: clamp(30px, 7vw, 48px);
        font-weight: 850;
        letter-spacing: .14em;
      }
      .trainer-steps { margin: 14px 0 0; padding-left: 22px; color: var(--secondary-text-color); }
      .trainer-steps li { margin: 7px 0; padding-left: 4px; }
      .verifier-note {
        margin-top: 16px;
        padding: 12px 14px;
        border-radius: 10px;
        border: 1px solid color-mix(in srgb, #1cb8f2 38%, var(--divider-color));
        background: color-mix(in srgb, #1cb8f2 9%, transparent);
        color: var(--secondary-text-color);
      }
      .percentage-range-field {
        display: grid;
        gap: 9px;
        padding: 13px 14px;
        border: 1px solid color-mix(in srgb, var(--tater-accent) 34%, var(--divider-color));
        border-radius: 12px;
        background: color-mix(in srgb, var(--tater-accent-soft) 45%, var(--secondary-background-color));
      }
      .percentage-range-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
      .percentage-range-head span { font-size: 13px; font-weight: 700; }
      .percentage-range-head output {
        min-width: 58px;
        padding: 5px 9px;
        border-radius: 999px;
        color: var(--tater-accent);
        background: var(--tater-accent-soft);
        text-align: center;
        font-weight: 800;
        font-variant-numeric: tabular-nums;
      }
      .percentage-range-field input[type="range"] { width: 100%; accent-color: var(--tater-accent); }
      .percentage-range-scale { display: flex; justify-content: space-between; gap: 12px; color: var(--secondary-text-color); font-size: 11px; }
      .percentage-range-footer { display: flex; align-items: center; justify-content: space-between; gap: 14px; }
      .percentage-range-footer small { color: var(--secondary-text-color); line-height: 1.4; }
      .percentage-range-footer button { flex: 0 0 auto; }
      .verifier-heading { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px 12px; }
      .verifier-heading .row-actions { flex-wrap: wrap; }
      .verifier-sliders { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); margin-top: 12px; }
      .verifier-sliders .percentage-range-field { min-width: 0; align-content: start; gap: 5px; padding: 2px 12px; border: 0; border-radius: 0; background: transparent; }
      .verifier-sliders .percentage-range-field:first-child { padding-inline-start: 0; }
      .verifier-sliders .percentage-range-field:last-child { padding-inline-end: 0; }
      .verifier-sliders .percentage-range-field + .percentage-range-field { border-inline-start: 1px solid var(--workspace-line); }
      .verifier-sliders .percentage-range-head, .verifier-sliders .percentage-range-footer { align-items: baseline; flex-wrap: nowrap; gap: 6px; }
      .verifier-sliders .percentage-range-head output { white-space: nowrap; }
      .verifier-sliders input[type="range"] { min-width: 0; margin: 0; }
      .verifier-quiet { flex: 0 0 auto; min-height: 30px; border-color: transparent; background: transparent; color: var(--workspace-muted); padding: 4px 7px; font-size: 12px; }
      .verifier-quiet:hover:not(:disabled) { color: var(--primary-text-color); background: var(--tater-accent-soft); }
      .verifier-result-group { display: grid; min-width: 0; gap: 3px; margin-top: 12px; }
      .verifier-result-group + .verifier-result-group { padding-top: 12px; border-top: 1px solid var(--workspace-line); }
      .verifier-result-group p { margin: 0; }
      .verifier-results-table { width: 100%; margin-top: 6px; border-collapse: collapse; table-layout: fixed; font-size: 13px; font-variant-numeric: tabular-nums; }
      .verifier-results-table :is(th, td) { padding: 7px 9px; border-bottom: 1px solid var(--workspace-line); text-align: start; vertical-align: top; overflow-wrap: anywhere; }
      .verifier-results-table tr > :first-child { width: 25%; padding-inline-start: 0; }
      .verifier-results-table tr > :nth-child(2) { width: 34%; }
      .verifier-results-table tr > :last-child { padding-inline-end: 0; }
      .verifier-results-table thead th { color: var(--workspace-muted); font-size: 12px; font-weight: 550; }
      .verifier-results-table tbody tr:last-child > * { border-bottom: 0; }
      .verifier-results-table strong { font-weight: 600; }
      .verifier-results-table small { display: block; margin-top: 2px; color: var(--workspace-muted); font-size: 12px; font-weight: 400; }
      .verifier-results-table .verifier-status-active { color: var(--success-color, var(--tater-accent)); }
      .verifier-result-footer { padding-top: 5px; font-variant-numeric: tabular-nums; }
      @container tater-bridge (max-width: 900px) {
        .verifier-sliders { grid-template-columns: minmax(0, 1fr); }
        .verifier-sliders .percentage-range-field { padding: 8px 0; }
        .verifier-sliders .percentage-range-field + .percentage-range-field { border-inline-start: 0; border-top: 1px solid var(--workspace-line); }
      }
      @media (pointer: coarse) {
        .verifier-sliders .percentage-range-field input[type="range"], .verifier-quiet { min-height: 44px; }
      }
      .verifier-scope-controls .card { display: grid; align-content: start; gap: 8px; }
      .verifier-scope-controls .row-actions { flex-wrap: wrap; margin-top: 4px; }
      .verifier-scope-table { overflow-x: auto; }
      .verifier-scope-table table { width: 100%; border-collapse: collapse; }
      .verifier-scope-table th, .verifier-scope-table td { padding: 8px; text-align: left; border-bottom: 1px solid var(--workspace-line); }
      .verifier-scope-table th small { display: block; }
      .verifier-scope-table td select { max-width: 100%; }
      .verifier-device.rejected { border-color: color-mix(in srgb, var(--error-color) 55%, var(--divider-color)); }
      .verifier-device.fail-open { border-color: color-mix(in srgb, #e5a323 55%, var(--divider-color)); }
      .badge.rejected { color: var(--error-color); background: color-mix(in srgb, var(--error-color) 14%, transparent); }
      .badge.fail-open { color: #b57800; background: color-mix(in srgb, #e5a323 16%, transparent); }
      .transcript {
        margin-top: 12px;
        padding: 10px 12px;
        border-radius: 9px;
        background: var(--secondary-background-color);
        font-style: italic;
        overflow-wrap: anywhere;
      }
      .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 14px; }
      .device-card { position: relative; overflow: hidden; }
      .device-card::before { content: ""; position: absolute; inset: 0 auto 0 0; width: 4px; background: var(--divider-color); }
      .device-card.online::before { background: var(--tater-accent); }
      .device-head { display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; }
      .badges { display: flex; gap: 6px; flex-wrap: wrap; margin: 10px 0 13px; }
      .badge { display: inline-flex; align-items: center; gap: 5px; padding: 4px 8px; border-radius: 999px; background: var(--secondary-background-color); font-size: 12px; }
      .badge.online { color: #228b50; background: color-mix(in srgb, #2eae67 14%, transparent); }
      .badge.update { color: var(--tater-accent); background: var(--tater-accent-soft); }
      .bluetooth-hero {
        display: grid;
        grid-template-columns: minmax(0, 1fr) auto;
        gap: 18px;
        align-items: center;
        overflow: hidden;
        background:
          radial-gradient(circle at 100% 0, var(--tater-accent-soft), transparent 42%),
          var(--card-background-color);
      }
      .bluetooth-mark {
        display: grid;
        place-items: center;
        width: 54px;
        height: 54px;
        border-radius: 16px;
        color: #fff;
        background: var(--tater-accent);
        font-size: 27px;
        font-weight: 800;
      }
      .bluetooth-proxies { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 13px; }
      .bluetooth-device { display: grid; gap: 13px; }
      .bluetooth-device-head { display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; }
      .bluetooth-address { margin-top: 3px; font: 12px/1.4 ui-monospace, SFMono-Regular, Menlo, monospace; color: var(--secondary-text-color); }
      .bluetooth-signal { color: var(--tater-accent); font-weight: 750; white-space: nowrap; }
      .bluetooth-pair-grid { display: grid; grid-template-columns: minmax(150px, 1fr) minmax(120px, .65fr) auto; gap: 9px; align-items: end; }
      .bluetooth-paired-row { display: flex; align-items: center; justify-content: space-between; gap: 14px; }
      .bluetooth-paired-copy { min-width: 0; }
      .facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px 16px; margin: 12px 0 16px; }
      .fact label { display: block; color: var(--secondary-text-color); font-size: 11px; text-transform: uppercase; letter-spacing: .04em; }
      .fact span { display: block; margin-top: 2px; overflow-wrap: anywhere; }
      .section-card { margin-bottom: 14px; }
      .section-description { color: var(--secondary-text-color); margin-bottom: 15px; font-size: 14px; }
      .settings-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(245px, 1fr)); gap: 13px; }
      .wake-model-picker { display: grid; gap: 14px; margin-top: 14px; }
      .wake-model-picker .field, .wake-model-activation { min-width: 0; max-width: 38rem; }
      .wake-model-activation { margin-top: 14px; }
      .wake-model-url, .wake-model-controls { display: flex; flex-wrap: wrap; gap: 12px; align-items: start; }
      .wake-model-url .field, .wake-model-controls .field { flex: 1 1 min(100%, 17rem); }
      .wake-model-url button { margin-top: 22px; }
      .wake-model-features { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; padding: 12px 14px; border: 1px solid var(--divider-color); border-radius: 12px; margin-bottom: 14px; }
      .wake-model-features > strong, .wake-model-features > small { flex-basis: 100%; }
      .wake-model-features > div { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
      .wake-tuning { margin-top: 18px; padding-top: 16px; border-top: 1px solid var(--divider-color); }
      .wake-tuning-head { display: flex; justify-content: space-between; gap: 14px; align-items: flex-start; margin-bottom: 12px; }
      .wake-tuning-head h3 { margin: 0 0 4px; }
      .wake-tuning-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(225px, 1fr)); gap: 11px; }
      .wake-tuning-card { padding: 13px; border: 1px solid var(--divider-color); border-radius: 12px; background: var(--secondary-background-color); }
      .wake-tuning-card.active { border-color: color-mix(in srgb, var(--tater-accent) 55%, var(--divider-color)); box-shadow: inset 0 0 0 1px var(--tater-accent-soft); }
      .wake-tuning-title { display: flex; justify-content: space-between; gap: 10px; align-items: center; margin-bottom: 5px; }
      .wake-tuning-title strong { font-size: 14px; }
      .wake-tuning-card small { display: block; color: var(--secondary-text-color); line-height: 1.35; }
      .wake-tuning-switch { display: flex; gap: 10px; align-items: center; margin-top: 12px; font-size: 13px; font-weight: 650; }
      .wake-tuning-switch input { width: 18px; min-height: 18px; margin: 0; }
      .wake-tuning-inputs { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; margin-top: 12px; }
      .wake-tuning-inputs .field span { font-size: 12px; }
      @media (max-width: 640px) { .wake-mode-grid, .wake-mode-grid.dual { grid-template-columns: 1fr; } }
      .field { display: flex; flex-direction: column; gap: 6px; }
      .field > span { font-size: 13px; font-weight: 600; }
      .field > small { color: var(--secondary-text-color); line-height: 1.35; }
      input, select {
        width: 100%;
        min-height: 42px;
        border: 1px solid var(--divider-color);
        border-radius: 9px;
        background: var(--input-fill-color, var(--primary-background-color));
        color: var(--primary-text-color);
        padding: 8px 10px;
        font: inherit;
      }
      input[type="color"] { padding: 4px; }
      .device-volume {
        --device-volume-progress: 80%;
        display: flex;
        align-items: center;
        gap: 11px;
        margin: 14px 0 16px;
        padding: 11px 12px;
        border: 1px solid color-mix(in srgb, var(--tater-accent) 30%, var(--divider-color));
        border-radius: 12px;
        background:
          radial-gradient(circle at 0 50%, var(--tater-accent-soft), transparent 44%),
          var(--secondary-background-color);
      }
      .device-volume-icon {
        display: grid;
        place-items: center;
        flex: 0 0 37px;
        width: 37px;
        height: 37px;
        border: 1px solid color-mix(in srgb, var(--tater-accent) 38%, var(--divider-color));
        border-radius: 11px;
        color: var(--tater-accent);
        background: var(--tater-accent-soft);
      }
      .device-volume-icon svg { width: 21px; height: 21px; fill: currentColor; }
      .device-volume-main { display: grid; flex: 1 1 auto; gap: 7px; min-width: 0; }
      .device-volume-head { display: flex; align-items: baseline; gap: 8px; min-width: 0; }
      .device-volume-head strong { font-size: 13px; }
      .device-volume-head output {
        min-width: 40px;
        color: var(--tater-accent);
        text-align: right;
        font-size: 13px;
        font-variant-numeric: tabular-nums;
        font-weight: 700;
      }
      .device-volume-feedback {
        flex: 1 1 auto;
        color: var(--secondary-text-color);
        text-align: right;
        font-size: 11px;
      }
      .device-volume-feedback.error { color: var(--error-color); }
      .device-volume-range {
        display: grid;
        grid-template-columns: auto minmax(90px, 1fr) auto;
        align-items: center;
        gap: 8px;
        color: var(--secondary-text-color);
        font-size: 10px;
        font-variant-numeric: tabular-nums;
      }
      .device-volume input[type="range"] {
        width: 100%;
        min-height: 18px;
        height: 18px;
        margin: 0;
        padding: 0;
        border: 0;
        outline: 0;
        border-radius: 0;
        appearance: none;
        -webkit-appearance: none;
        background: transparent;
        cursor: pointer;
      }
      .device-volume input[type="range"]::-webkit-slider-runnable-track {
        height: 6px;
        border-radius: 99px;
        background: linear-gradient(
          to right,
          var(--tater-accent) 0,
          var(--tater-accent) var(--device-volume-progress),
          color-mix(in srgb, var(--primary-text-color) 15%, transparent) var(--device-volume-progress),
          color-mix(in srgb, var(--primary-text-color) 15%, transparent) 100%
        );
      }
      .device-volume input[type="range"]::-moz-range-track {
        height: 6px;
        border-radius: 99px;
        background: color-mix(in srgb, var(--primary-text-color) 15%, transparent);
      }
      .device-volume input[type="range"]::-moz-range-progress {
        height: 6px;
        border-radius: 99px;
        background: var(--tater-accent);
      }
      .device-volume input[type="range"]::-webkit-slider-thumb {
        width: 18px;
        height: 18px;
        margin-top: -6px;
        border: 3px solid var(--tater-accent);
        border-radius: 50%;
        appearance: none;
        -webkit-appearance: none;
        background: var(--card-background-color);
        box-shadow: 0 2px 7px rgba(0, 0, 0, .28);
      }
      .device-volume input[type="range"]::-moz-range-thumb {
        width: 13px;
        height: 13px;
        border: 3px solid var(--tater-accent);
        border-radius: 50%;
        background: var(--card-background-color);
        box-shadow: 0 2px 7px rgba(0, 0, 0, .28);
      }
      .device-volume input[type="range"]:focus-visible::-webkit-slider-thumb {
        box-shadow: 0 0 0 4px var(--tater-accent-soft), 0 2px 7px rgba(0, 0, 0, .28);
      }
      .device-volume input[type="range"]:focus-visible::-moz-range-thumb {
        box-shadow: 0 0 0 4px var(--tater-accent-soft), 0 2px 7px rgba(0, 0, 0, .28);
      }
      .device-volume input[type="range"]:disabled { opacity: .55; cursor: wait; }
      .toggle-field { flex-direction: row; align-items: center; justify-content: space-between; min-height: 42px; padding: 8px 10px; border: 1px solid var(--divider-color); border-radius: 9px; }
      .toggle-field input { width: 42px; min-height: 22px; accent-color: var(--tater-accent); }
      .entity-list { display: grid; gap: 6px; max-height: 280px; overflow-y: auto; }
      .asset-row { display: grid; grid-template-columns: 1fr auto; gap: 7px; }
      .editor-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 14px; margin-bottom: 15px; }
      .sticky-actions { position: sticky; bottom: 12px; z-index: 3; margin-top: 15px; padding: 12px; display: flex; justify-content: flex-end; gap: 9px; background: color-mix(in srgb, var(--card-background-color) 92%, transparent); backdrop-filter: blur(8px); border: 1px solid var(--divider-color); border-radius: 12px; }
      .firmware-board { display: grid; grid-template-columns: 1fr auto; gap: 16px; align-items: center; }
      .firmware-recovery-grid { display: grid; gap: 15px; margin-top: 16px; }
      .firmware-recovery-step { display: grid; gap: 8px; }
      .firmware-recovery-step-head { display: flex; align-items: center; gap: 8px; }
      .firmware-recovery-step-head b {
        display: inline-grid;
        place-items: center;
        min-width: 28px;
        height: 28px;
        border-radius: 8px;
        color: var(--tater-accent);
        background: var(--tater-accent-soft);
        font-size: 12px;
      }
      .firmware-mode-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
      .firmware-mode-option {
        display: grid;
        grid-template-columns: 34px minmax(0, 1fr);
        gap: 10px;
        align-items: start;
        padding: 12px;
        text-align: left;
      }
      .firmware-mode-option.active {
        border-color: var(--tater-accent);
        background: var(--tater-accent-soft);
      }
      .firmware-mode-icon {
        display: grid;
        place-items: center;
        width: 32px;
        height: 32px;
        border-radius: 9px;
        color: var(--tater-accent);
        background: color-mix(in srgb, var(--tater-accent) 14%, var(--card-background-color));
        font-weight: 800;
      }
      .firmware-mode-copy { display: grid; gap: 4px; min-width: 0; }
      .firmware-mode-copy strong { font-size: 14px; }
      .firmware-mode-copy small { color: var(--secondary-text-color); line-height: 1.35; }
      .firmware-installer-ready {
        margin-top: 16px;
        padding: 14px;
        border: 1px solid color-mix(in srgb, var(--tater-accent) 42%, var(--divider-color));
        border-radius: 11px;
        background: var(--tater-accent-soft);
      }
      .firmware-hosted-flasher {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 14px;
        margin-top: 14px;
        padding: 13px 14px;
        border: 1px solid color-mix(in srgb, var(--tater-accent) 38%, var(--divider-color));
        border-radius: 11px;
        background: var(--tater-accent-soft);
      }
      .firmware-hosted-flasher-copy { display: grid; gap: 4px; min-width: 0; }
      .firmware-hosted-flasher-copy small { color: var(--secondary-text-color); line-height: 1.4; }
      .firmware-hosted-flasher-link {
        flex: 0 0 auto;
        padding: 9px 14px;
        border: 1px solid var(--tater-accent);
        border-radius: 9px;
        color: #fff;
        background: var(--tater-accent);
        font-weight: 650;
        text-decoration: none;
      }
      .firmware-hosted-flasher-link:hover { filter: brightness(1.06); }
      .progress { height: 7px; border-radius: 99px; overflow: hidden; background: var(--secondary-background-color); margin-top: 10px; }
      .progress > span { display: block; height: 100%; background: var(--tater-accent); }
      details { margin-top: 12px; }
      summary { cursor: pointer; font-weight: 600; }
      pre {
        margin: 10px 0 0;
        max-height: 260px;
        overflow: auto;
        white-space: pre-wrap;
        overflow-wrap: anywhere;
        padding: 12px;
        border-radius: 9px;
        background: var(--secondary-background-color);
        color: var(--secondary-text-color);
        font: 12px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace;
      }
      .empty { text-align: center; padding: 42px 18px; }
      .spinner { width: 34px; height: 34px; border-radius: 50%; border: 4px solid var(--divider-color); border-top-color: var(--tater-accent); animation: spin 1s linear infinite; margin: 40px auto; }
      @keyframes spin { to { transform: rotate(360deg); } }
      @media (max-width: 700px) {
        main { padding: 18px 12px 70px; }
        .topbar, .pair-card, .firmware-board { grid-template-columns: 1fr; display: grid; }
        .firmware-mode-grid { grid-template-columns: 1fr; }
        .firmware-hosted-flasher { align-items: stretch; flex-direction: column; }
        .firmware-hosted-flasher-link { text-align: center; }
        .bluetooth-hero, .bluetooth-pair-grid { grid-template-columns: 1fr; }
        .bluetooth-mark { display: none; }
        .bluetooth-paired-row { align-items: stretch; flex-direction: column; }
        .pair-code { font-size: 25px; }
        .facts { grid-template-columns: 1fr; }
      }
    `;
  }

  renderHeader() {
    const page = WORKSPACE_PAGES.find((row) => row.id === this._tab) || WORKSPACE_PAGES[0];
    return `
      <div class="topbar">
        <div>
          <span class="workspace-eyebrow">Home Assistant bridge</span>
          <h1>${page.label}</h1>
          <p class="muted">${page.description}</p>
        </div>
        <div class="top-actions">
          <button type="button" data-action="refresh" aria-label="Refresh bridge" ${this._loading ? "disabled" : ""}>${this.renderIcon("refresh")}</button>
          <button type="button" data-action="server" ${!this._data ? "disabled" : ""}>${this.renderIcon("link-variant")} Server & pairing</button>
          ${this._tab === "satellites" ? `<button type="button" class="primary" data-action="pair" ${this._loading ? "disabled" : ""}>${this.renderIcon("plus")} Add satellite</button>` : ""}
        </div>
      </div>
    `;
  }

  renderLoading() {
    if (this._error && !this._loading) return `<div class="workspace-loading" role="status"><strong>Bridge settings couldn't load</strong><span class="muted">You can retry here without leaving this page.</span><button type="button" class="primary" data-action="refresh">Retry connection</button></div>`;
    if (!this.hassReady()) return `<div class="workspace-loading" role="status"><div class="spinner"></div><strong>Connecting to Home Assistant</strong><span class="muted">Bridge settings will load automatically when HA reconnects.</span></div>`;
    return `<div class="workspace-loading" role="status"><div class="spinner"></div><strong>Connecting to your satellites</strong><span class="muted">Loading bridge settings and device status.</span></div>`;
  }

  renderBody() {
    return `
      ${this._tab === "assistant" ? this.renderAssistantChoice() : ""}
      ${this._tab === "models" ? this.renderModelsAndSpeech() : ""}
      ${this._tab === "vision" ? this.renderVision() : ""}
      ${this._tab === "awareness" ? this.renderAwareness() : ""}
      ${this._tab === "doorbell" ? this.renderDoorbell() : ""}
      ${this._tab === "home-control" ? this.renderHomeControl() : ""}
      ${this._tab === "hydra" ? this.renderHydra() : ""}
      ${this._tab === "dashboard-studio" ? this._studio.render() : ""}
      ${this._tab === "defaults" ? this.renderVoiceDefaults() : ""}
      ${this._tab === "verifier" ? this.renderVerifier() : ""}
      ${this._tab === "arbitration" ? this.renderArbitration() : ""}
      ${this._tab === "trainer" ? this.renderTrainer() : ""}
      ${this._tab === "firmware" ? this.renderFirmware() : ""}
      ${this._tab === "audio" ? this.renderAudio() : ""}
      ${this._tab === "bluetooth" ? this.renderBluetooth() : ""}
      ${this._tab === "satellites" ? this.renderSatellites() : ""}
    `;
  }

  tabButton(key, label) {
    return `<button class="tab ${this._tab === key ? "active" : ""}" data-tab="${key}">${label}</button>`;
  }

  renderAssistantTestMessage(message, settings) {
    const attachments = Array.isArray(message.attachments) ? message.attachments : [];
    const sources = message.role === "assistant" && Array.isArray(message.sources) ? message.sources.slice(0, 10).map(webSource).filter(Boolean) : [];
    return `<div class="assistant-test-message ${message.role === "assistant" ? "assistant" : "user"}">
      <span>${message.role === "assistant" ? escapeHtml(settings.assistant_name || "Tater") : "You"}</span>
      <p>${escapeHtml(message.content || "")}</p>
      ${attachments.length ? `<div class="assistant-test-message-attachments">${attachments.map((item) => `<small>${this.renderIcon("image-outline")} ${escapeHtml(item.name || "Image")}</small>`).join("")}</div>` : ""}
      ${sources.length ? `<div class="assistant-test-sources" role="group" aria-label="Web sources"><strong>Sources</strong><div>${sources.map((source) => `<a href="${escapeHtml(source.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(source.title)}</a>`).join("")}</div></div>` : ""}
    </div>`;
  }

  renderAssistantImagePreview() {
    if (!this._testImages.length) return "";
    return `<div class="assistant-test-image-preview">${this._testImages.map((image, index) => `<article>
      <img src="${escapeHtml(image.data_url)}" alt="Preview of ${escapeHtml(image.name)}">
      <span><strong>${escapeHtml(image.name)}</strong><small>${escapeHtml(image.type)} · ${formatBytes(image.size)}</small></span>
      <button type="button" data-remove-tater-image="${index}" aria-label="Remove ${escapeHtml(image.name)}">${this.renderIcon("close")}</button>
    </article>`).join("")}</div>`;
  }

  renderAssistantChoice() {
    const settings = this._taterDraft || {};
    const runtime = this._data.tater_assistant || {};
    const ready = runtime.ready || {};
    const mode = settings.assistant_mode || "home_assistant";
    const messages = (runtime.messages || []).slice(-6);
    return `
      <section class="assistant-mode-grid" aria-label="Conversation pipeline">
        <button type="button" class="assistant-mode-card ${mode === "home_assistant" ? "active" : ""}" data-assistant-mode="home_assistant">
          <span class="assistant-mode-icon">${this.renderIcon("home-assistant")}</span>
          <span><span class="workspace-eyebrow">Existing pipeline</span><strong>Home Assistant</strong><small>HA owns STT, the conversation agent, device tools, and TTS.</small></span>
          <b>${mode === "home_assistant" ? "Selected" : "Choose"}</b>
        </button>
        <button type="button" class="assistant-mode-card ${mode === "tater" ? "active" : ""}" data-assistant-mode="tater">
          <span class="assistant-mode-icon tater">T</span>
          <span><span class="workspace-eyebrow">Mini version of Tater</span><strong>Mini-Tater</strong><small>A streamlined Tater for Home Assistant with speech, Hydra, home control, memory, and playback.</small></span>
          <b>${mode === "tater" ? "Selected" : ready.ok ? "Choose" : "Setup needed"}</b>
        </button>
      </section>

      <section class="card assistant-flow-card">
        <div class="workspace-section-heading"><div><span class="workspace-eyebrow">${mode === "tater" ? "Mini-Tater mode" : "Home Assistant mode"}</span><h2>${mode === "tater" ? "A complete voice turn" : "Native Assist stays intact"}</h2><p class="muted">The selected pipeline applies to every connected Tater satellite.</p></div>
          <span class="badge ${mode === "tater" && !ready.ok ? "update" : "online"}">${mode === "tater" ? ready.ok ? "Ready" : "Setup needed" : "Ready"}</span>
        </div>
        <div class="assistant-flow">
          ${(mode === "tater"
            ? [["microphone", "Tater STT"], ["creation-outline", "Hydra"], ["home-automation", "Device control"], ["account-voice", "Tater TTS"]]
            : [["microphone", "HA STT"], ["message-processing-outline", "HA agent"], ["home-assistant", "HA tools"], ["account-voice", "HA TTS"]])
            .map(([icon, label], index) => `<span>${this.renderIcon(icon)}<b>${label}</b></span>${index < 3 ? '<i aria-hidden="true">→</i>' : ""}`).join("")}
        </div>
        ${mode === "tater" && !ready.ok ? `<div class="verifier-note"><strong>Finish Tater setup</strong><p>${escapeHtml((ready.missing || []).join(" · "))}</p><button type="button" data-tab="models">Open models & speech</button></div>` : ""}
      </section>

      ${mode === "tater" ? `<section class="card assistant-test-card">
        <div class="workspace-section-heading"><div><span class="workspace-eyebrow">Text test</span><h2>Talk to Mini-Tater</h2><p class="muted">Try Mini-Tater’s home tools, Tater Vision, timers, and web search here. Name a satellite or room for timer requests. No audio is recorded.</p></div></div>
        <div class="assistant-test-thread">${messages.length ? messages.map((message) => this.renderAssistantTestMessage(message, settings)).join("") : '<p class="muted">No test messages yet.</p>'}</div>
        ${this.renderAssistantImagePreview()}
        <div class="assistant-test-compose">
          <button type="button" class="assistant-attach-button" data-action="attach-tater-image" title="Attach images" aria-label="Attach images" ${!ready.ok || this._loading ? "disabled" : ""}>${this.renderIcon("image-plus")}</button>
          <input type="file" data-tater-test-image accept="image/jpeg,image/png,image/webp,image/gif" multiple>
          <input type="text" data-tater-test-message placeholder="Ask a question, control a device, or attach an image" value="${escapeHtml(this._testMessage)}" ${!ready.ok ? "disabled" : ""}>
          <button type="button" class="primary" data-action="test-tater" ${!ready.ok || this._loading ? "disabled" : ""}>${this._loading ? "Working…" : "Send"}</button>
        </div>
      </section>` : ""}

      ${this.renderDraftFooter("tater", `<button type="button" data-action="reset-tater-draft">Discard</button><button type="button" class="primary" data-action="save-tater">Save assistant</button>`)}
    `;
  }

  taterField(key, label, options = {}) {
    const settings = (options.scope === "vision" ? this._visionDraft : this._taterDraft) || {};
    const type = options.type || "text";
    const value = settings[key] ?? options.fallback ?? "";
    const saved = Boolean(settings[`${key}_set`]);
    const attributes = [
      options.min !== undefined ? `min="${options.min}"` : "",
      options.max !== undefined ? `max="${options.max}"` : "",
      options.step !== undefined ? `step="${options.step}"` : "",
      options.placeholder ? `placeholder="${escapeHtml(options.placeholder)}"` : "",
      options.autocomplete ? `autocomplete="${escapeHtml(options.autocomplete)}"` : "",
      options.disabled ? "disabled" : "",
    ].filter(Boolean).join(" ");
    return `<label class="field"><span>${escapeHtml(label)}</span><input data-${options.scope === "vision" ? "vision" : "tater"}-setting="${escapeHtml(key)}" type="${escapeHtml(type)}" value="${type === "password" ? "" : escapeHtml(value)}" ${attributes}>${options.help ? `<small>${escapeHtml(options.help)}${type === "password" && saved ? " A key is saved." : ""}</small>` : type === "password" && saved ? '<small>A key is saved. Leave this blank to keep it.</small>' : ""}</label>`;
  }

  taterSelect(key, label, options, config = {}) {
    const settings = this._taterDraft || {};
    const value = String(settings[key] ?? config.fallback ?? "");
    return `<label class="field"><span>${escapeHtml(label)}</span><select data-tater-setting="${escapeHtml(key)}" ${config.disabled ? "disabled" : ""}>${options.map(([id, text]) => `<option value="${escapeHtml(id)}" ${value === id ? "selected" : ""}>${escapeHtml(text)}</option>`).join("")}</select>${config.help ? `<small>${escapeHtml(config.help)}</small>` : ""}</label>`;
  }

  renderBeastRole(role, label, description) {
    const settings = this._taterDraft || {};
    const providerKey = `hydra_llm_${role}_provider`;
    const dedicated = settings[providerKey] === "openai_compatible";
    const disabled = !settings.hydra_beast_mode_enabled;
    const fieldsDisabled = disabled || !dedicated;
    return `
      <article class="beast-role-card ${disabled ? "muted" : ""}">
        <header><span>Hydra head</span><strong>${escapeHtml(label)}</strong><small>${escapeHtml(description)}</small></header>
        <div class="settings-grid">
          ${this.taterSelect(providerKey, "Model source", [["base", "Use Base model"], ["openai_compatible", "Dedicated model"]], { disabled })}
          ${this.taterField(`hydra_llm_${role}_host`, "API base URL", { placeholder: "https://api.openai.com/v1", disabled: fieldsDisabled })}
          ${this.taterField(`hydra_llm_${role}_model`, "Model", { placeholder: "Enter a model", disabled: fieldsDisabled })}
          ${this.taterField(`hydra_llm_${role}_api_key`, "API key", { type: "password", autocomplete: "new-password", disabled: fieldsDisabled })}
        </div>
      </article>
    `;
  }

  visionProvider() {
    return this.isTaterModeSelected() ? this._visionDraft?.vision_provider || "base" : "openai_compatible";
  }

  renderVision() {
    const miniTater = this.isTaterModeSelected();
    const provider = this.visionProvider();
    const ready = this._data.tater_assistant?.ready?.vision || { ok: false, missing: ["Vision model"] };
    const dirty = this.isScopeDirty("vision");
    const base = this._data.tater_assistant?.settings || {};
    const showsSavedProvider = provider === (base.vision_provider || "base");
    const usingSavedVision = !miniTater && !showsSavedProvider && ready.ok;
    const configured = !dirty && showsSavedProvider && ready.ok;
    const status = dirty ? "Unsaved changes" : configured ? "Configured" : usingSavedVision ? "Using saved settings" : "Setup needed";
    return `<section class="card provider-card">
      <div class="workspace-section-heading"><div><span class="workspace-eyebrow">Shared visual intelligence</span><h2>Image understanding</h2><p class="muted">Describe Awareness snapshots, greet doorbell visitors, and understand camera and chat images with one model. Works in Home Assistant and Mini-Tater mode.</p></div><span class="badge ${configured ? "online" : "update"}">${status}</span></div>
      ${miniTater ? `<div class="provider-choice" role="group" aria-label="Vision model source"><button type="button" data-tater-vision-provider="base" ${provider === "base" ? 'aria-current="true"' : ""}>Same as Base</button><button type="button" data-tater-vision-provider="openai_compatible" ${provider === "openai_compatible" ? 'aria-current="true"' : ""}>Different endpoint</button></div>` : ""}
      ${provider === "base" ? `<div class="verifier-note"><strong>Reuse the Base model</strong><p>Uses Mini-Tater’s saved Base endpoint, model, and key. The model must support image input.</p>${base.llm_model ? `<p>${escapeHtml(base.llm_model)} · ${escapeHtml(base.llm_base_url || "")}</p>` : ""}</div>` : `
        <div class="settings-grid">
          ${this.taterField("vision_base_url", "Vision API base URL", { scope: "vision", placeholder: "https://api.openai.com/v1" })}
          ${this.taterField("vision_model", "Vision model", { scope: "vision", placeholder: "Enter an image-capable model" })}
          ${this.taterField("vision_api_key", "Vision API key", { scope: "vision", type: "password", autocomplete: "new-password", help: "Use the key for this endpoint. Local endpoints can leave it blank." })}
        </div><p class="muted">Connect an OpenAI-compatible Vision endpoint.</p>`}
      ${usingSavedVision ? '<p class="muted">Vision uses its saved configuration until you save a dedicated endpoint.</p>' : ""}
      ${!dirty && showsSavedProvider && !ready.ok ? `<div class="verifier-note"><strong>Finish Vision setup</strong><p>${escapeHtml((ready.missing || []).join(" · "))}</p></div>` : ""}
    </section>
    <section class="card awareness-explainer"><span class="workspace-eyebrow">One snapshot, one description</span><h2>A useful picture of what happened</h2><p class="muted">Awareness captures the scene when a trigger fires, asks this model for a short description, and sends that same picture with the result.</p><button type="button" data-tab="awareness">Open Awareness ${this.renderIcon("arrow-right")}</button></section>
    ${this.renderDraftFooter("vision", `<button type="button" data-action="reset-vision-draft">Discard</button><button type="button" class="primary" data-action="save-vision" ${this._loading ? "disabled" : ""}>Save Vision</button>`)}`;
  }

  openAwarenessMonitor(id = "") {
    const open = () => {
      const monitor = (this._data.awareness?.monitors || []).find((row) => row.id === id);
      this._awarenessDraft = monitor ? clone(monitor) : { id: "", name: "", camera_entity: "", trigger_entity: "", trigger_value: "", destinations: [], enabled: true, cooldown_seconds: 60, instructions: "" };
      this._awarenessSection = "monitors";
      this.clearDirty("awareness");
      this.render();
    };
    if (this.isScopeDirty("awareness")) this.confirmAction("Discard monitor changes?", "Open another monitor and discard the changes to this one?", "Discard changes", open);
    else open();
  }

  awarenessSelect(key, label, rows, placeholder) {
    const value = this._awarenessDraft?.[key] || "";
    const missing = value && !rows.some((row) => row.id === value);
    return `<label class="field"><span>${escapeHtml(label)}</span><select data-awareness-setting="${key}"><option value="">${escapeHtml(placeholder)}</option>${missing ? `<option value="${escapeHtml(value)}" selected>${escapeHtml(value)} · Unavailable</option>` : ""}${rows.map((row) => `<option value="${escapeHtml(row.id)}" ${value === row.id ? "selected" : ""}>${escapeHtml(row.name)}${row.available === false ? " · Unavailable" : ""}</option>`).join("")}</select></label>`;
  }

  renderAwarenessEditor() {
    const draft = this._awarenessDraft;
    if (!draft) return "";
    const catalog = this._data.awareness?.catalog || {};
    const triggers = [...(catalog.triggers || [])].sort((a, b) => Number((b.suggested_for || []).includes(draft.camera_entity)) - Number((a.suggested_for || []).includes(draft.camera_entity)));
    const selected = triggers.find((row) => row.id === draft.trigger_entity);
    const options = (selected?.options || []).map((row) => ({ id: row.value, name: row.label }));
    const destinations = [...(catalog.destinations || [])];
    for (const id of draft.destinations) if (!destinations.some((row) => row.id === id)) destinations.push({ id, name: id.split(":").slice(1).join(":"), kind: id.startsWith("satellite:") ? "screen" : "phone", available: false });
    return `<section class="card awareness-editor">
      <div class="workspace-section-heading"><div><span class="workspace-eyebrow">${draft.id ? "Edit monitor" : "New monitor"}</span><h2>${escapeHtml(draft.name || "Watch a camera")}</h2><p class="muted">Choose what to watch, when to look, and where to send the result.</p></div><label class="awareness-enabled"><input type="checkbox" data-awareness-setting="enabled" ${draft.enabled ? "checked" : ""}> Enabled</label></div>
      <label class="field"><span>Monitor name</span><input data-awareness-setting="name" value="${escapeHtml(draft.name)}" placeholder="Front door activity" maxlength="100"></label>
      <div class="awareness-step"><span class="awareness-step-number">1</span><div><h3>Choose a camera</h3><p class="muted">Capture one fresh image when something happens.</p>${this.awarenessSelect("camera_entity", "Camera", catalog.cameras || [], "Choose a camera")}${!(catalog.cameras || []).length ? '<p class="muted">Add a camera integration to Home Assistant to get started.</p>' : ""}</div></div>
      <div class="awareness-step"><span class="awareness-step-number">2</span><div><h3>When should we look?</h3><p class="muted">Use the camera’s detection sensor or a separate sensor, doorbell event, or toggle helper.</p><div class="settings-grid">${this.awarenessSelect("trigger_entity", "Trigger source", triggers.map((row) => ({ ...row, name: `${(row.suggested_for || []).includes(draft.camera_entity) ? "Camera · " : ""}${row.name}` })), "Choose a trigger")}${this.awarenessSelect("trigger_value", "When", options, "Choose an event")}</div></div></div>
      <div class="awareness-step"><span class="awareness-step-number">3</span><div><h3>Where should it go?</h3><p class="muted">Screens and phones receive the picture and a short description.</p><div class="awareness-destinations">${destinations.map((row) => `<label class="awareness-destination ${draft.destinations.includes(row.id) ? "selected" : ""}"><input type="checkbox" data-awareness-destination="${escapeHtml(row.id)}" ${draft.destinations.includes(row.id) ? "checked" : ""}>${this.renderIcon(row.kind === "screen" ? "monitor" : "cellphone")}<span><strong>${escapeHtml(row.name)}</strong><small>${row.kind === "screen" ? "Echo screen" : "HA phone notification"}${row.available === false ? " · Unavailable" : ""}</small></span></label>`).join("") || '<p class="muted">Connect a compatible Echo screen or register a phone with the Home Assistant companion app.</p>'}</div></div></div>
      <details class="awareness-options"><summary>Optional settings</summary><div class="settings-grid"><label class="field"><span>Cooldown (seconds)</span><input data-awareness-setting="cooldown_seconds" type="number" min="0" max="86400" value="${draft.cooldown_seconds}"><small>Wait between alerts from this monitor. Default: 60 seconds.</small></label><label class="field workspace-wide"><span>What should Vision focus on?</span><textarea data-awareness-setting="instructions" maxlength="1000" rows="3" placeholder="Optional, for example: focus on packages near the door.">${escapeHtml(draft.instructions)}</textarea></label></div></details>
      <p class="muted awareness-editor-note">Tests send a real alert to your selected destinations. Save changes before testing.</p>
    </section>${this.renderDraftFooter("awareness", `<button type="button" data-action="discard-awareness">Close editor</button>${draft.id ? `<button type="button" data-awareness-test="${escapeHtml(draft.id)}" ${this._loading || this.isScopeDirty("awareness") ? "disabled" : ""}>Test monitor</button>` : ""}<button type="button" class="primary" data-action="save-awareness" ${this._loading ? "disabled" : ""}>Save monitor</button>`)}`;
  }

  renderAwareness() {
    const awareness = this._data.awareness || {};
    const monitors = awareness.monitors || [];
    const history = awareness.history || [];
    const catalog = awareness.catalog || {};
    const ready = this._data.tater_assistant?.ready?.vision?.ok;
    const label = (id) => (catalog.destinations || []).find((row) => row.id === id)?.name || id.split(":").slice(1).join(":");
    const status = (value) => ({ sent: "Delivered", partial: "Partly delivered", failed: "Failed" }[value] || value);
    const stamp = (value) => new Date(Number(value) * 1000).toLocaleString();
    return `<div class="workspace-toolbar"><div class="workspace-summary"><span>${monitors.filter((row) => row.enabled).length} active monitor${monitors.filter((row) => row.enabled).length === 1 ? "" : "s"}</span><span>Works with HA and Mini-Tater</span></div><button type="button" class="primary" data-action="new-awareness">${this.renderIcon("plus")} Add monitor</button></div>
      <nav class="workspace-section-nav" aria-label="Awareness views"><button type="button" data-awareness-section="monitors" ${this._awarenessSection === "monitors" ? 'aria-current="page"' : ""}>Monitors <span>${monitors.length}</span></button><button type="button" data-awareness-section="activity" ${this._awarenessSection === "activity" ? 'aria-current="page"' : ""}>Recent activity <span>${history.length}</span></button></nav>
      ${!ready ? `<section class="card awareness-setup"><div>${this.renderIcon("eye-outline")}<div><strong>Connect your Vision model</strong><p class="muted">Awareness needs an image-capable model. You can keep using Home Assistant for conversations.</p></div></div><button type="button" data-tab="vision">Open Vision ${this.renderIcon("arrow-right")}</button></section>` : ""}
      ${this._awarenessSection === "activity" ? `<section class="card awareness-activity"><div class="workspace-section-heading"><div><span class="workspace-eyebrow">Camera alerts</span><h2>Recent activity</h2><p class="muted">Last 50 runs, with delivery details. Images expire after one hour.</p></div></div>${history.map((row) => `<article class="awareness-event"><div class="awareness-event-image">${row.image_url ? `<img src="${escapeHtml(row.image_url)}" alt="Snapshot from ${escapeHtml(row.camera_name || "camera")}" loading="lazy">` : this.renderIcon("camera-outline")}</div><div><div class="workspace-device-name"><h3>${escapeHtml(row.name)}</h3><span class="badge ${row.status === "sent" ? "online" : "update"}">${status(row.status)}</span>${row.test ? '<span class="badge">Test</span>' : ""}</div><small class="muted">${escapeHtml(row.camera_name)} · ${escapeHtml(stamp(row.created_at))}</small><p>${escapeHtml(row.description || row.error || "No description available.")}</p>${row.description && row.error ? `<p class="awareness-error">${escapeHtml(row.error)}</p>` : ""}${row.image_error ? '<p class="awareness-error">The snapshot could not be saved for phone delivery or history.</p>' : ""}<ul class="awareness-deliveries">${(row.deliveries || []).map((delivery) => `<li class="${delivery.status === "failed" ? "awareness-error" : ""}">${this.renderIcon(delivery.status === "sent" ? "check-circle-outline" : "alert-circle-outline")} ${escapeHtml(label(delivery.destination))} · ${delivery.status === "sent" ? "Sent" : escapeHtml(delivery.error || "Delivery failed")}</li>`).join("")}</ul></div></article>`).join("") || `<div class="awareness-empty">${this.renderIcon("image-multiple-outline")}<h3>Your camera alerts will appear here</h3><p class="muted">Run a monitor test or wait for its selected trigger.</p></div>`}</section>` : `${this.renderAwarenessEditor()}<div class="awareness-monitor-grid" ${this._awarenessDraft ? "hidden" : ""}>${monitors.map((row) => {
        const last = history.find((event) => event.monitor_id === row.id);
        const camera = (catalog.cameras || []).find((camera) => camera.id === row.camera_entity);
        const trigger = (catalog.triggers || []).find((trigger) => trigger.id === row.trigger_entity);
        const running = (awareness.running || []).includes(row.id);
        return `<article class="card awareness-monitor"><header><span class="awareness-camera-icon">${this.renderIcon("camera-outline")}</span><span class="badge ${row.enabled ? "online" : ""}">${running ? "Processing" : row.enabled ? "Enabled" : "Paused"}</span></header><h3>${escapeHtml(row.name)}</h3><p class="muted">${escapeHtml(camera?.name || row.camera_entity)}</p><dl><div><dt>When</dt><dd>${escapeHtml(trigger?.name || row.trigger_entity)} · ${escapeHtml(trigger?.options?.find((option) => option.value === row.trigger_value)?.label || row.trigger_value)}</dd></div><div><dt>Notify</dt><dd>${escapeHtml(row.destinations.map(label).join(", "))}</dd></div></dl><div class="awareness-last-run">${last ? `${status(last.status)} · ${escapeHtml(stamp(last.created_at))}` : "Waiting for its first event"}</div><footer><button type="button" data-awareness-edit="${escapeHtml(row.id)}">Edit monitor</button><button type="button" data-awareness-test="${escapeHtml(row.id)}" ${this._loading || running || !ready ? "disabled" : ""}>Test</button><button type="button" class="danger" data-awareness-delete="${escapeHtml(row.id)}" aria-label="Delete ${escapeHtml(row.name)}">${this.renderIcon("delete-outline")}</button></footer></article>`;
      }).join("") || (!this._awarenessDraft ? `<section class="card awareness-empty">${this.renderIcon("camera-iris")}<h2>A little more awareness</h2><p class="muted">Choose a camera, connect a trigger, and let a picture tell you what happened.</p><div class="awareness-flow"><span>Camera</span>${this.renderIcon("arrow-right")}<span>Vision</span>${this.renderIcon("arrow-right")}<span>Your screens & phones</span></div><button type="button" class="primary" data-action="new-awareness">Create your first monitor</button></section>` : "")}</div>`}`;
  }

  openDoorbell(id = "") {
    const open = () => {
      const row = (this._data.doorbell?.doorbells || []).find((item) => item.id === id);
      this._doorbellDraft = row ? clone(row) : { id: "", name: "", camera_entity: "", trigger_entity: "", trigger_value: "", enabled: true, greeting_enabled: true, speaker_entity: "", prompt: this._data.doorbell?.default_prompt || "", screens: [], cooldown_seconds: 30, display_seconds: 60 };
      this._doorbellSection = "doorbells";
      this.clearDirty("doorbell");
      this.render();
    };
    if (this.isScopeDirty("doorbell")) this.confirmAction("Discard doorbell changes?", "Open another doorbell and discard these unsaved changes?", "Discard changes", open);
    else open();
  }

  doorbellSelect(key, label, rows, placeholder) {
    const value = this._doorbellDraft?.[key] || "";
    const options = [...rows];
    if (value && !options.some((row) => row.id === value)) options.push({ id: value, name: value, available: false });
    return `<label class="field"><span>${escapeHtml(label)}</span><select data-doorbell-setting="${key}"><option value="">${escapeHtml(placeholder)}</option>${options.map((row) => `<option value="${escapeHtml(row.id)}" ${value === row.id ? "selected" : ""}>${escapeHtml(row.name)}${row.available === false ? " · Unavailable" : ""}</option>`).join("")}</select></label>`;
  }

  renderDoorbellEditor() {
    const draft = this._doorbellDraft;
    if (!draft) return "";
    const catalog = this._data.doorbell?.catalog || {};
    const triggers = [...(catalog.triggers || [])].sort((a, b) => Number(/doorbell|ring|press/i.test(b.name + b.id)) - Number(/doorbell|ring|press/i.test(a.name + a.id)));
    const trigger = triggers.find((row) => row.id === draft.trigger_entity);
    const screens = [...(catalog.screens || [])];
    for (const id of draft.screens) if (!screens.some((row) => row.id === id)) screens.push({ id, name: id, available: false, supported: false });
    const visionReady = this._data.tater_assistant?.ready?.vision?.ok;
    return `<section class="card awareness-editor">
      <div class="workspace-section-heading"><div><span class="workspace-eyebrow">${draft.id ? "Edit doorbell" : "New doorbell"}</span><h2>${escapeHtml(draft.name || "A warmer welcome")}</h2><p class="muted">Choose the door, the greeting, and where to see your visitor.</p></div><label class="awareness-enabled"><input type="checkbox" data-doorbell-setting="enabled" ${draft.enabled ? "checked" : ""}> Enabled</label></div>
      <label class="field"><span>Doorbell name</span><input data-doorbell-setting="name" value="${escapeHtml(draft.name)}" placeholder="Front door" maxlength="100"></label>
      <div class="awareness-step"><span class="awareness-step-number">1</span><div><h3>When the doorbell rings</h3><p class="muted">Use the press sensor or event supplied by your doorbell’s Home Assistant integration.</p><div class="settings-grid">${this.doorbellSelect("trigger_entity", "Doorbell trigger", triggers, "Choose a press sensor or event")}${this.doorbellSelect("trigger_value", "When", (trigger?.options || []).map((row) => ({ id: row.value, name: row.label })), "Choose a press event")}</div></div></div>
      <div class="awareness-step"><span class="awareness-step-number">2</span><div><h3>See who is there</h3><p class="muted">Capture a fresh image for the greeting. The camera can be a different device from the doorbell.</p>${this.doorbellSelect("camera_entity", "Camera", catalog.cameras || [], "Choose a camera")}</div></div>
      <div class="awareness-step"><span class="awareness-step-number">3</span><div><div class="workspace-section-heading"><div><h3>Greet your visitor</h3><p class="muted">A short, natural greeting shaped by the picture and your instructions.</p></div><label class="awareness-enabled"><input type="checkbox" data-doorbell-setting="greeting_enabled" ${draft.greeting_enabled ? "checked" : ""}> AI greeting</label></div>${draft.greeting_enabled ? `${this.doorbellSelect("speaker_entity", "Greeting speaker", catalog.speakers || [], "Choose an audio-capable media player")}<p class="muted">Any compatible HA media player: your doorbell’s speaker or a separate speaker near the door.</p><label class="field"><span>How should the assistant greet people?</span><textarea data-doorbell-setting="prompt" maxlength="2000" rows="4">${escapeHtml(draft.prompt)}</textarea></label><p class="muted">${this.isTaterModeSelected() ? "Uses Mini-Tater’s configured TTS voice." : "Uses the voice in Home Assistant’s default Assist pipeline."} Greeting images use your shared Vision settings.</p>${!visionReady ? `<div class="workspace-profile-strip"><span>Connect Vision to generate greetings.</span><button type="button" data-tab="vision">Open Vision ${this.renderIcon("arrow-right")}</button></div>` : ""}` : '<p class="muted">Camera viewing will work without generating speech.</p>'}</div></div>
      <div class="awareness-step"><span class="awareness-step-number">4</span><div><h3>Bring up the camera <span class="muted">· Optional</span></h3><p class="muted">Open the live doorbell camera immediately on selected Show or Rook screens. Camera viewing continues if the greeting fails.</p><div class="awareness-destinations">${screens.map((row) => `<label class="awareness-destination ${draft.screens.includes(row.id) ? "selected" : ""}"><input type="checkbox" data-doorbell-screen="${escapeHtml(row.id)}" ${draft.screens.includes(row.id) ? "checked" : ""} ${!row.supported && !draft.screens.includes(row.id) ? "disabled" : ""}>${this.renderIcon("monitor")}<span><strong>${escapeHtml(row.name)}</strong><small>${!row.supported ? "Firmware update needed for auto-open" : row.available === false ? "Offline" : "Live camera popup"}</small></span></label>`).join("") || '<p class="muted">Connect a Show or Rook satellite to select a screen.</p>'}</div>${draft.screens.length ? `<label class="field"><span>Keep the camera open (seconds)</span><input data-doorbell-setting="display_seconds" type="number" min="10" max="300" value="${draft.display_seconds}"><small>Closes automatically, or dismiss it on the screen.</small></label>` : ""}</div></div>
      <details class="awareness-options"><summary>Timing</summary><label class="field"><span>Cooldown (seconds)</span><input data-doorbell-setting="cooldown_seconds" type="number" min="0" max="86400" value="${draft.cooldown_seconds}"><small>Ignore repeated presses during this interval. Default: 30 seconds.</small></label></details>
      <p class="muted awareness-editor-note">A test speaks through your selected speaker and opens your selected screens. Save changes before testing.</p>
    </section>${this.renderDraftFooter("doorbell", `<button type="button" data-action="discard-doorbell">Close editor</button>${draft.id ? `<button type="button" data-doorbell-test="${escapeHtml(draft.id)}" ${this._loading || this.isScopeDirty("doorbell") ? "disabled" : ""}>Test doorbell</button>` : ""}<button type="button" class="primary" data-action="save-doorbell" ${this._loading ? "disabled" : ""}>Save doorbell</button>`)}`;
  }

  renderDoorbell() {
    const data = this._data.doorbell || {};
    const rows = data.doorbells || [];
    const history = data.history || [];
    const catalog = data.catalog || {};
    const label = (id) => [...(catalog.speakers || []), ...(catalog.screens || []), ...(catalog.cameras || []), ...(catalog.triggers || [])].find((row) => row.id === id)?.name || id;
    const stamp = (value) => value ? new Date(value * 1000).toLocaleString() : "Never";
    const status = (value) => ({ sent: "Sent", partial: "Partly sent", failed: "Failed" }[value] || value);
    return `<div class="workspace-toolbar"><div class="workspace-summary"><span>${rows.filter((row) => row.enabled).length} active doorbell${rows.filter((row) => row.enabled).length === 1 ? "" : "s"}</span><span>Works with HA and Mini-Tater</span></div><button type="button" class="primary" data-action="new-doorbell">${this.renderIcon("plus")} Add doorbell</button></div>
      <nav class="workspace-section-nav" aria-label="Doorbell views"><button type="button" data-doorbell-section="doorbells" ${this._doorbellSection === "doorbells" ? 'aria-current="page"' : ""}>Doorbells <span>${rows.length}</span></button><button type="button" data-doorbell-section="activity" ${this._doorbellSection === "activity" ? 'aria-current="page"' : ""}>Recent activity <span>${history.length}</span></button></nav>
      ${this._doorbellSection === "activity" ? `<section class="card awareness-activity"><div class="workspace-section-heading"><div><span class="workspace-eyebrow">Visitor greetings</span><h2>Recent activity</h2><p class="muted">The last 50 runs, with separate speaker and screen results.</p></div></div>${history.map((row) => `<article class="awareness-event"><div class="awareness-camera-icon">${this.renderIcon("doorbell-video")}</div><div><div class="workspace-device-name"><h3>${escapeHtml(row.name)}</h3><span class="badge ${row.status === "sent" ? "online" : "update"}">${status(row.status)}</span>${row.test ? '<span class="badge">Test</span>' : ""}</div><small class="muted">${escapeHtml(stamp(row.created_at))}</small><p>${escapeHtml(row.greeting || "Camera display only, or no greeting was generated.")}</p><ul class="awareness-deliveries">${(row.deliveries || []).map((item) => `<li class="${item.status === "failed" ? "awareness-error" : ""}">${this.renderIcon(item.kind === "screen" ? "monitor" : "speaker")} ${escapeHtml(label(item.destination))} · ${item.status === "sent" ? "Sent" : escapeHtml(item.error || "Delivery failed")}</li>`).join("")}</ul></div></article>`).join("") || `<div class="awareness-empty">${this.renderIcon("doorbell-video")}<h3>Your doorbell activity will appear here</h3><p class="muted">Test a saved doorbell or wait for someone to ring.</p></div>`}</section>` : `${this.renderDoorbellEditor()}<div class="awareness-monitor-grid" ${this._doorbellDraft ? "hidden" : ""}>${rows.map((row) => {
        const last = history.find((event) => event.doorbell_id === row.id);
        const running = (data.running || []).includes(row.id);
        return `<article class="card awareness-monitor"><header><span class="awareness-camera-icon">${this.renderIcon("doorbell-video")}</span><span class="badge ${row.enabled ? "online" : ""}">${running ? "Greeting" : row.enabled ? "Enabled" : "Paused"}</span></header><h3>${escapeHtml(row.name)}</h3><p class="muted">${escapeHtml(label(row.camera_entity))}</p><dl><div><dt>When</dt><dd>${escapeHtml(label(row.trigger_entity))}</dd></div><div><dt>Speak</dt><dd>${row.greeting_enabled ? escapeHtml(label(row.speaker_entity)) : "Greeting off"}</dd></div><div><dt>Screens</dt><dd>${escapeHtml(row.screens.map(label).join(", ") || "None selected")}</dd></div></dl><div class="awareness-last-run">${last ? `${status(last.status)} · ${escapeHtml(stamp(last.created_at))}` : "Ready for the next visitor"}</div><footer><button type="button" data-doorbell-edit="${escapeHtml(row.id)}">Edit doorbell</button><button type="button" data-doorbell-test="${escapeHtml(row.id)}" ${this._loading || running ? "disabled" : ""}>Test</button><button type="button" class="danger" data-doorbell-delete="${escapeHtml(row.id)}" aria-label="Delete ${escapeHtml(row.name)}">${this.renderIcon("delete-outline")}</button></footer></article>`;
      }).join("") || (!this._doorbellDraft ? `<section class="card awareness-empty">${this.renderIcon("doorbell-video")}<h2>A warmer welcome at the door</h2><p class="muted">Turn a doorbell press into a personal greeting and a live view on your screens. Choose your own camera and speaker, from any compatible HA integration.</p><div class="awareness-flow"><span>Doorbell</span>${this.renderIcon("arrow-right")}<span>Vision & greeting</span>${this.renderIcon("arrow-right")}<span>Speaker & screens</span></div><button type="button" class="primary" data-action="new-doorbell">Set up your doorbell</button></section>` : "")}</div>`}`;
  }

  renderModelsAndSpeech() {
    const settings = this._taterDraft || {};
    const sttProvider = settings.stt_provider || "openai";
    const ttsProvider = settings.tts_provider || "openai";
    return `
      <section class="card provider-card">
        <div class="workspace-section-heading"><div><span class="workspace-eyebrow">Hydra model</span><h2>Language model</h2><p class="muted">OpenAI or any compatible Chat Completions endpoint with function tools.</p></div><span class="provider-status">${settings.llm_api_key_set ? this.renderIcon("check-circle-outline") + " Key saved" : this.renderIcon("key-outline") + " Key not set"}</span></div>
        <div class="settings-grid">
          ${this.taterField("llm_base_url", "API base URL", { placeholder: "https://api.openai.com/v1" })}
          ${this.taterField("llm_model", "Model", { placeholder: "Enter a tool-capable model" })}
          ${this.taterField("llm_api_key", "API key", { type: "password", autocomplete: "new-password" })}
          ${this.taterField("llm_temperature", "Temperature", { type: "number", min: 0, max: 2, step: 0.1 })}
          ${this.taterField("assistant_name", "Assistant name", { placeholder: "Tater" })}
          <label class="field workspace-wide"><span>Personality</span><textarea data-tater-setting="personality" rows="4">${escapeHtml(settings.personality || "")}</textarea><small>Used for conversational style. Device permissions are always enforced separately.</small></label>
        </div>
      </section>

      <section class="card provider-card"><div class="workspace-section-heading"><div><span class="workspace-eyebrow">Shared with Awareness</span><h2>Image understanding</h2><p class="muted">Camera descriptions and chat images use the shared Vision settings.</p></div><button type="button" data-tab="vision">Open Vision ${this.renderIcon("arrow-top-right")}</button></div></section>

      <section class="card provider-card beast-mode-card">
        <div class="workspace-section-heading"><div><span class="workspace-eyebrow">Advanced routing</span><h2>Beast Mode</h2><p class="muted">Give planning, execution, and the final response their own models. When disabled, all three heads use the Base model above.</p></div><span class="badge ${settings.hydra_beast_mode_enabled ? "online" : ""}">${settings.hydra_beast_mode_enabled ? "Enabled" : "Base model"}</span></div>
        <label class="toggle-field beast-mode-toggle"><span><strong>Use dedicated head models</strong><small>Each head can still choose Use Base model, matching Tater’s Beast Mode behavior.</small></span><input data-tater-setting="hydra_beast_mode_enabled" type="checkbox" ${settings.hydra_beast_mode_enabled ? "checked" : ""}></label>
        <div class="beast-role-grid">
          ${this.renderBeastRole("astraeus", "Astraeus", "Plans every requested action and routes conversation turns.")}
          ${this.renderBeastRole("thanatos", "Thanatos", "Executes each locked Home Assistant action without broadening it.")}
          ${this.renderBeastRole("hermes", "Hermes", "Composes the final spoken answer from verified results.")}
        </div>
      </section>

      <section class="card provider-card">
        <div class="workspace-section-heading"><div><span class="workspace-eyebrow">Incoming speech</span><h2>Speech-to-text</h2><p class="muted">Tater sends satellite microphone audio directly to this provider.</p></div></div>
        <div class="provider-choice" role="group" aria-label="Speech-to-text provider"><button type="button" data-tater-provider="stt:openai" ${sttProvider === "openai" ? 'aria-current="true"' : ""}>OpenAI compatible</button><button type="button" data-tater-provider="stt:wyoming" ${sttProvider === "wyoming" ? 'aria-current="true"' : ""}>Wyoming</button></div>
        <div class="settings-grid">
          ${sttProvider === "openai" ? `
            ${this.taterField("stt_base_url", "STT API base URL", { placeholder: "https://api.openai.com/v1" })}
            ${this.taterField("stt_model", "Transcription model", { placeholder: "gpt-4o-transcribe" })}
            ${this.taterField("stt_api_key", "Separate STT key", { type: "password", autocomplete: "new-password", help: "Leave blank to use the LLM key." })}
            ${this.taterField("stt_language", "Language hint", { placeholder: "Optional, such as en" })}
          ` : `
            ${this.taterField("stt_wyoming_host", "Wyoming host", { placeholder: "192.168.1.50" })}
            ${this.taterField("stt_wyoming_port", "Wyoming port", { type: "number", min: 1, max: 65535 })}
            ${this.taterField("stt_wyoming_model", "Wyoming model name", { help: "Leave blank to use the Wyoming service default." })}
            ${this.taterField("stt_language", "Language hint", { placeholder: "Optional, such as en" })}
          `}
        </div>
      </section>

      <section class="card provider-card">
        <div class="workspace-section-heading"><div><span class="workspace-eyebrow">Spoken reply</span><h2>Text-to-speech</h2><p class="muted">Tater creates the final audio and returns it to the originating satellite.</p></div></div>
        <div class="provider-choice" role="group" aria-label="Text-to-speech provider"><button type="button" data-tater-provider="tts:openai" ${ttsProvider === "openai" ? 'aria-current="true"' : ""}>OpenAI compatible</button><button type="button" data-tater-provider="tts:wyoming" ${ttsProvider === "wyoming" ? 'aria-current="true"' : ""}>Wyoming</button></div>
        <div class="settings-grid">
          ${ttsProvider === "openai" ? `
            ${this.taterField("tts_base_url", "TTS API base URL", { placeholder: "https://api.openai.com/v1" })}
            ${this.taterField("tts_model", "Speech model", { placeholder: "gpt-4o-tts" })}
            ${this.taterField("tts_voice", "Voice", { placeholder: "alloy" })}
            ${this.taterField("tts_api_key", "Separate TTS key", { type: "password", autocomplete: "new-password", help: "Leave blank to use the LLM key." })}
          ` : `
            ${this.taterField("tts_wyoming_host", "Wyoming host", { placeholder: "192.168.1.50" })}
            ${this.taterField("tts_wyoming_port", "Wyoming port", { type: "number", min: 1, max: 65535 })}
            ${this.taterField("tts_wyoming_voice", "Wyoming voice name", { help: "Leave blank to use the Wyoming service default." })}
          `}
        </div>
      </section>
      ${this.renderDraftFooter("tater", `<button type="button" data-action="reset-tater-draft">Discard</button><button type="button" class="primary" data-action="save-tater">Save models & speech</button>`)}
    `;
  }

  renderHomeControl() {
    const settings = this._taterDraft || {};
    const summary = this._data.tater_assistant?.home_control || {};
    const vision = this._data.tater_assistant?.tater_vision || {};
    const timers = this._data.tater_assistant?.timers || {};
    const scope = settings.entity_scope || "exposed";
    const examples = summary.examples || [];
    const cameraExamples = vision.examples || [];
    const additionalTools = (this._data.tater_assistant?.built_in_tools || []).filter((row) => !["device_control", "tater_vision", "voicepe_remote_timer", "schedule_home", "web_search"].includes(row.id));
    const toolLabels = { todo_list: "Shopping & to-do lists", weather_forecast: "Home Assistant weather", broadcast: "Spoken announcements", music_assistant: "Music & playback" };
    return `
      <section class="card home-tool-card">
        <div class="workspace-section-heading"><div><span class="workspace-eyebrow">Fresh camera vision</span><h2>Tater Vision</h2><p class="muted">Tater Vision is Tater's visual-question tool. Use it whenever the answer requires looking at a person, object, room, or named camera-covered area right now—including 'what is this?', 'how do I look?', 'is the dog in the game room?', 'are there any dogs in the backyard?', and conversational follow-ups such as 'what did you see when you looked?'. If the user names a room or area, it automatically uses the cameras covering that location. If no location is named, use trusted room context supplied by a satellite or other room-aware platform; when no room context exists, ask which room, area, or camera to use.</p></div><span class="badge online">tater_vision</span></div>
        <div class="home-scope-note">${this.renderIcon("camera-outline")}<span>${Number(vision.camera_count || 0)} camera source${Number(vision.camera_count || 0) === 1 ? "" : "s"} in the selected scope across ${Number(vision.areas || 0)} area${Number(vision.areas || 0) === 1 ? "" : "s"}. Current stills are analyzed ephemerally and raw images are not written to conversation history or the Hydra ledger.</span></div>
        <div class="entity-preview-list">${cameraExamples.length ? cameraExamples.map((row) => `<div><span>${this.renderIcon(row.source === "native_satellite" ? "access-point" : "camera-outline")}</span><p><strong>${escapeHtml(row.name || "Camera")}</strong><small>${escapeHtml([row.room, row.source === "native_satellite" ? "Tater satellite" : "Home Assistant camera"].filter(Boolean).join(" · "))}</small></p><b>${row.available === false ? "Unavailable" : "Ready"}</b></div>`).join("") : '<p class="muted">Expose a Home Assistant camera to Assist, select all entities, or connect a camera-capable Tater satellite to use current-camera vision.</p>'}</div>
      </section>
      <section class="card home-tool-card">
        <div class="workspace-section-heading"><div><span class="workspace-eyebrow">Satellite timers</span><h2>Timer</h2><p class="muted">Use this for normal timer requests. Set, start, pause, resume, adjust, cancel, stop, silence, snooze, or check multiple named timers from one natural-language request. Examples: set a pasta timer for 5 minutes; start a 90 second timer; how much time is left on the pasta timer; cancel the 10 minute timer.</p></div><span class="badge online">voicepe_remote_timer</span></div>
        <div class="home-scope-note">${this.renderIcon("timer-outline")}<span>${Number(timers.satellite_count || 0)} connected satellite${Number(timers.satellite_count || 0) === 1 ? " supports" : "s support"} timers. Running timers count down and ring on the satellite, including while disconnected. Paused timers are saved in Home Assistant until resumed. Ask from a satellite or name one in chat. Snooze defaults to five minutes; new timers are limited to two hours, matching the Timer Verba default.</span></div>
      </section>
      ${additionalTools.map((tool) => `<section class="card home-tool-card"><div class="workspace-section-heading"><div><span class="workspace-eyebrow">Built-in HA tool</span><h2>${escapeHtml(toolLabels[tool.id] || tool.id)}</h2><p class="muted">${escapeHtml(tool.description)}</p></div><span class="badge online">${escapeHtml(tool.id)}</span></div></section>`).join("")}
      <section class="card home-tool-card">
        <div class="workspace-section-heading"><div><span class="workspace-eyebrow">Device actions for later</span><h2>Scheduled actions</h2><p class="muted">Ask Mini-Tater to run a device action later, or list and cancel pending actions. For example: “Turn off the kitchen lights in ten minutes” or “What actions are scheduled?”</p></div><span class="badge online">schedule_home</span></div>
        <div class="home-scope-note">${this.renderIcon("clock-outline")}<span>Schedule one-time actions up to seven days ahead using Home Assistant’s local time. Device targets are saved with the action, schedules survive HA restarts, and the selected entity scope is checked again before running. Actions missed by more than a minute during an outage are marked missed.</span></div>
      </section>
      <section class="card home-tool-card">
        <div class="workspace-section-heading"><div><span class="workspace-eyebrow">Current information</span><h2>Web search</h2><p class="muted">Ask Mini-Tater to look up current information, news, or public facts. For example: “Search for the latest Home Assistant release.”</p></div><span class="badge online">web_search</span></div>
        <div class="home-scope-note">${this.renderIcon("magnify")}<span>DuckDuckGo search with an automatic Bing fallback, with no API key or setup needed. Answers use search snippets, with clickable source links in chat. Searches require an internet connection.</span></div>
      </section>
      <section class="card"><div class="workspace-section-heading"><div><span class="workspace-eyebrow">Home Assistant clock</span><h2>Local date & time</h2><p class="muted">Every model request receives Home Assistant’s current date, time, and configured timezone. No additional tool or clock setting is needed.</p></div></div></section>
      <section class="card"><p class="muted">Home tools use Home Assistant’s configured entities and services; web search uses public search engines. Named music needs Music Assistant or a searchable HA player. No separate weather API account is required. Mini-Tater does not load Cores, Portals, Shop, or downloadable Verbas.</p></section>
      <section class="card home-tool-card">
        <div class="workspace-section-heading"><div><span class="workspace-eyebrow">Built-in Home Assistant capabilities</span><h2>Home Assistant device control</h2><p class="muted">Use for any request to control or check smart-home devices across integrations, including lights, switches, plugs, fans, covers, garage doors, locks, thermostats, media players, remotes, scenes, scripts, and appliance readings such as washer, dryer, or dishwasher status and remaining time. Use Tater Vision for visual camera questions.</p></div><span class="badge online">device_control</span></div>
        <div class="home-scope-grid">
          <button type="button" class="home-scope-card ${scope === "exposed" ? "active" : ""}" data-entity-scope="exposed"><span>${this.renderIcon("shield-home-outline")}</span><strong>Exposed to Assist</strong><small>Use the choices already managed in Home Assistant’s Voice Assistants settings.</small><b>${scope === "exposed" ? "Selected" : "Choose"}</b></button>
          <button type="button" class="home-scope-card ${scope === "all" ? "active" : ""}" data-entity-scope="all"><span>${this.renderIcon("home-group")}</span><strong>All HA entities</strong><small>Let Tater read supported sensors and control supported device domains.</small><b>${scope === "all" ? "Selected" : "Choose"}</b></button>
        </div>
        <div class="home-scope-note">${this.renderIcon("shield-check-outline")}<span>The selected scope is checked when Tater builds context, resolves a target, and immediately before every action. Entity names and states in this scope may be sent to the configured language model.</span></div>
      </section>
      <section class="card">
        <div class="workspace-section-heading"><div><span class="workspace-eyebrow">Available now</span><h2>${Number(summary.entity_count || 0)} entities across ${Number(summary.areas || 0)} areas</h2><p class="muted">${escapeHtml((summary.domains || []).join(" · ") || "No entities are currently available in this scope.")}</p></div></div>
        <div class="entity-preview-list">${examples.length ? examples.map((row) => `<div><span>${this.renderIcon(row.domain === "light" ? "lightbulb-outline" : row.domain === "sensor" ? "gauge" : "devices")}</span><p><strong>${escapeHtml(row.name || row.entity_id)}</strong><small>${escapeHtml([row.area, row.entity_id].filter(Boolean).join(" · "))}</small></p><b>${escapeHtml(row.state || "unknown")}</b></div>`).join("") : '<p class="muted">Expose entities to Assist or select all entities to make device control available.</p>'}</div>
      </section>
      ${this.renderDraftFooter("tater", `<button type="button" data-action="reset-tater-draft">Discard</button><button type="button" class="primary" data-action="save-tater">Save home tools</button>`)}
    `;
  }

  renderHydra() {
    const settings = this._taterDraft || {};
    const runtime = this._data.tater_assistant || {};
    const metrics = runtime.metrics || {};
    const ledger = runtime.ledger || [];
    const messages = runtime.messages || [];
    return `
      <nav class="workspace-section-nav" aria-label="Hydra sections">
        ${[["ledger", "Ledger"], ["behavior", "Behavior"], ["conversations", "Conversation data"]].map(([id, label]) => `<button type="button" data-hydra-section="${id}" ${this._hydraSection === id ? 'aria-current="page"' : ""}>${label}</button>`).join("")}
      </nav>
      ${this._hydraSection === "behavior" ? `
        <section class="card">
          <div class="workspace-section-heading"><div><span class="workspace-eyebrow">Three-head runtime</span><h2>Hydra behavior</h2><p class="muted">Astraeus plans, Thanatos executes each locked action, and Hermes writes the verified response.</p></div></div>
          <div class="settings-grid">
            ${this.taterField("max_display", "Messages shown", { type: "number", min: 1, max: 100 })}
            ${this.taterField("max_store", "Maximum stored messages", { type: "number", min: 0, max: 10000, help: "Use 0 for unlimited storage." })}
            ${this.taterField("max_llm", "Messages sent to LLM", { type: "number", min: 1, max: 100 })}
            ${this.taterField("hydra_max_ledger_items", "Maximum ledger items", { type: "number", min: 1, max: 10000 })}
          </div>
          <div class="hydra-toggle-list">
            <label class="toggle-field"><span><strong>Astraeus second plan check</strong><small>Review the complete atomic plan for missing actions, invented targets, or broadened scope before Thanatos runs it.</small></span><input data-tater-setting="hydra_astraeus_plan_review_enabled" type="checkbox" ${settings.hydra_astraeus_plan_review_enabled ? "checked" : ""}></label>
            <label class="toggle-field"><span><strong>Auto-continue incomplete final response</strong><small>Ask the model once more when a tool turn does not produce a spoken answer.</small></span><input data-tater-setting="hydra_auto_continue_incomplete_final_enabled" type="checkbox" ${settings.hydra_auto_continue_incomplete_final_enabled ? "checked" : ""}></label>
          </div>
        </section>
        ${this.renderDraftFooter("tater", `<button type="button" data-action="reset-tater-draft">Discard</button><button type="button" class="primary" data-action="save-tater">Save Hydra behavior</button>`)}
      ` : this._hydraSection === "conversations" ? `
        <section class="card">
          <div class="workspace-section-heading"><div><span class="workspace-eyebrow">Stored messages</span><h2>Conversation data</h2><p class="muted">Recent user and assistant messages retained for follow-up context.</p></div><button type="button" class="danger" data-action="clear-hydra-conversations" ${messages.length ? "" : "disabled"}>Clear conversations</button></div>
          <div class="conversation-data-list">${messages.length ? messages.slice().reverse().map((row) => `<div><span>${escapeHtml(row.role || "message")}</span><p>${escapeHtml(row.content || "")}</p><small>${escapeHtml(row.conversation_id || "")}</small></div>`).join("") : '<p class="muted">No Tater conversations are stored yet.</p>'}</div>
        </section>
      ` : `
        <section class="hydra-metrics-grid">
          ${[["Turns", metrics.turns], ["Completed", metrics.completed], ["Failed", metrics.failed], ["Tool calls", metrics.tool_calls], ["Conversations", metrics.conversations]].map(([label, value]) => `<div><span>${label}</span><strong>${Number(value || 0)}</strong></div>`).join("")}
        </section>
        <section class="card">
          <div class="workspace-section-heading"><div><span class="workspace-eyebrow">Recent activity</span><h2>Hydra ledger</h2><p class="muted">Inspect the Astraeus plan, review result, Thanatos actions, Hermes response, and timing.</p></div><button type="button" class="danger" data-action="clear-hydra-ledger" ${ledger.length ? "" : "disabled"}>Clear ledger</button></div>
          <div class="hydra-ledger">${ledger.length ? ledger.map((row) => `<details><summary><span>${escapeHtml(row.outcome || "unknown")}</span><strong>${escapeHtml(row.request || "Voice turn")}</strong><b>${Number(row.total_ms || 0)} ms</b></summary><dl><dt>Response</dt><dd>${escapeHtml(row.response || row.error || "—")}</dd><dt>Device</dt><dd>${escapeHtml(row.device_id || "—")}</dd><dt>Conversation</dt><dd>${escapeHtml(row.conversation_id || "—")}</dd></dl>${row.plan ? `<section><strong>Astraeus plan</strong><span class="badge ${row.plan_review?.approved ? "online" : "update"}">${row.plan_review?.approved ? "Approved" : "Review"}</span><p>${escapeHtml(row.plan_review?.reason || "")}</p><pre>${escapeHtml(JSON.stringify(row.plan, null, 2))}</pre></section>` : ""}${(row.tools || []).map((tool) => `<section><strong>Thanatos · ${escapeHtml(tool.name || "device_control")}</strong><span class="badge ${tool.approved ? "online" : "update"}">${tool.approved ? "Completed" : "Failed"}</span><p>${escapeHtml(tool.review || "")}</p><pre>${escapeHtml(JSON.stringify({ arguments: tool.arguments, result: tool.result }, null, 2))}</pre></section>`).join("")}</details>`).join("") : '<p class="muted">The ledger will appear after the first Tater conversation.</p>'}</div>
        </section>
      `}
    `;
  }

  renderSatellites() {
    const devices = this._data.devices || [];
    if (this._selectedDeviceId) {
      const device = devices.find((row) => row.device_id === this._selectedDeviceId);
      if (device) return this.renderDeviceEditor(device);
    }
    if (!devices.length) {
      return `
        <section class="card empty">
          <h2>No satellites paired yet</h2>
          <p class="muted">Generate a pairing code, put the satellite in setup mode, and point it at this Home Assistant instance.</p>
          <button class="primary" data-action="pair">Add Satellite</button>
        </section>
      `;
    }
    const rooms = [...new Set(devices.map((device) => String(device.room || "")).filter(Boolean))].sort();
    if (this._roomFilter && !rooms.includes(this._roomFilter)) this._roomFilter = "";
    const connected = devices.filter((device) => device.connected).length;
    const updates = devices.filter((device) => device.firmware?.update_available).length;
    const wake = this._data.shared_wake_settings || this._data.wake_family_settings?.echo || {};
    const mode = { mww: "MWW", oww: "OWW", nww: "NWW", mww_oww: "MWW + OWW", mww_nww: "MWW + NWW" }[wake.wake_detector_mode] || "MWW";
    return `
      <div class="workspace-toolbar">
        <div class="workspace-summary"><span class="connection-status online"><i></i>${connected} online</span><span>${devices.length - connected} offline</span><span>${updates} ${updates === 1 ? "update" : "updates"}</span></div>
        <div class="workspace-filters"><input type="search" data-device-search aria-label="Find a satellite" placeholder="Find a satellite" value="${escapeHtml(this._deviceQuery)}">
          ${rooms.length > 1 ? `<select data-room-filter aria-label="Filter satellites by room"><option value="">All rooms</option>${rooms.map((room) => `<option value="${escapeHtml(room)}" ${room === this._roomFilter ? "selected" : ""}>${escapeHtml(room)}</option>`).join("")}</select>` : ""}
        </div>
      </div>
      <div class="workspace-device-list">${devices.map((device) => this.renderDeviceCard(device)).join("")}</div>
      <p class="muted workspace-filter-empty" hidden>No satellites match your search.</p>
      <div class="workspace-profile-strip"><div><strong>Shared wake profile</strong><span class="muted">${mode} · Shared voice defaults for your satellites</span></div><button type="button" data-tab="defaults">Voice defaults ${this.renderIcon("arrow-top-right")}</button></div>
    `;
  }

  applyDeviceFilter() {
    let visible = 0;
    this.shadowRoot.querySelectorAll("[data-device-search-text]").forEach((row) => {
      row.hidden = !row.dataset.deviceSearchText.includes(this._deviceQuery.trim().toLowerCase()) || Boolean(this._roomFilter && row.dataset.deviceRoom !== this._roomFilter);
      if (!row.hidden) visible++;
    });
    const empty = this.shadowRoot.querySelector(".workspace-filter-empty");
    if (empty) empty.hidden = visible > 0;
  }

  renderBluetooth() {
    const bluetooth = this._data.bluetooth || {};
    const scanners = bluetooth.scanners || [];
    const paired = bluetooth.paired || [];
    const grouped = new Map();
    for (const row of bluetooth.nearby || []) {
      if (paired.some((item) => item.address === row.address)) continue;
      const current = grouped.get(row.address);
      if (!current) {
        grouped.set(row.address, { ...row, paths: [row] });
      } else {
        current.paths.push(row);
        if (Number(row.rssi) > Number(current.rssi)) Object.assign(current, row, { paths: current.paths });
      }
    }
    const nearby = [...grouped.values()];
    const scannerBadges = scanners.length
      ? scanners.map((scanner) => {
          const capacity = scanner.scanning ? `Scanning · ${scanner.remaining_s}s` : scanner.continuous ? "Continuous listening enabled" : !scanner.on_demand ? "Firmware update needed" : scanner.slots
            ? `${scanner.free}/${scanner.slots} connections free`
            : "Bluetooth ready";
          return `<span class="badge online">${escapeHtml(scanner.satellite_name)} · ${escapeHtml(capacity)}</span>`;
        }).join("")
      : `<span class="badge">No compatible satellite connected</span>`;
    const pairedCards = paired.length
      ? paired.map((device) => `
          <section class="card bluetooth-paired-row">
            <div class="bluetooth-paired-copy">
              <h3>${escapeHtml(device.name || device.address)}</h3>
              <div class="bluetooth-address">${escapeHtml(device.address)}</div>
              <div class="muted" style="margin-top:6px">Bond stored on ${escapeHtml(device.satellite_name || device.satellite_id || "Satellite")}. The PIN is not stored.</div>
            </div>
            <button class="danger" data-action="bluetooth-unpair" data-address="${escapeHtml(device.address)}" data-satellite-id="${escapeHtml(device.satellite_id || "")}" ${this._loading ? "disabled" : ""}>Unpair</button>
          </section>
        `).join("")
      : `<section class="card empty"><h3>No paired Bluetooth devices</h3><p class="muted">Nearby devices appear below when a satellite discovers them.</p></section>`;
    const nearbyCards = nearby.length
      ? nearby.map((device) => {
          const paths = [...device.paths].sort((a, b) => Number(b.rssi) - Number(a.rssi));
          const options = paths.map((path) => `<option value="${escapeHtml(path.satellite_id)}">${escapeHtml(path.satellite_name)} · ${escapeHtml(path.rssi)} dBm</option>`).join("");
          return `
            <section class="card bluetooth-device" data-bluetooth-device="${escapeHtml(device.address)}">
              <div class="bluetooth-device-head">
                <div><h3>${escapeHtml(device.name || "Unknown Bluetooth device")}</h3><div class="bluetooth-address">${escapeHtml(device.address)}</div></div>
                <div class="bluetooth-signal">${escapeHtml(device.rssi)} dBm</div>
              </div>
              <div class="bluetooth-pair-grid">
                <label class="field"><span>Satellite</span><select data-bluetooth-satellite>${options}</select></label>
                <label class="field"><span>Six-digit PIN</span><input data-bluetooth-pin inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="[0-9]{6}" placeholder="123456"></label>
                <button class="primary" data-action="bluetooth-pair" data-address="${escapeHtml(device.address)}" ${this._loading ? "disabled" : ""}>Pair</button>
              </div>
            </section>`;
        }).join("")
      : `<section class="card empty"><h3>No nearby devices yet</h3><p class="muted">Put your device in pairing mode and start a scan. Discovery stops automatically.</p></section>`;
    return `
      <section class="card section-card bluetooth-hero">
        <div>
          <h2>Satellite Bluetooth Proxy</h2>
          <p class="muted">Discover and connect devices through a compatible satellite. Enable continuous scanning for ongoing Bluetooth sensor updates, or start a 15-second discovery scan when needed. Opening this page does not start a scan.</p>
          <div class="bluetooth-proxies">${scannerBadges}</div>
        </div>
        <div class="bluetooth-mark">ᛒ</div>
      </section>
      ${this.renderSettingsSections(this._globalDraft || {}, "global", null, { include: ["bluetooth"] })}
      <div class="device-head" style="margin:22px 0 10px"><div><h2>Paired devices</h2><div class="muted">PIN-protected bonds saved on a satellite.</div></div></div>
      <div class="grid">${pairedCards}</div>
      <div class="device-head" style="margin:24px 0 10px"><div><h2>Nearby devices</h2><div class="muted">Choose the satellite that will hold this device’s bond.</div></div><button class="primary" data-action="bluetooth-scan" ${this._loading || !scanners.some(scanner => scanner.on_demand) ? "disabled" : ""}>Scan for devices · 15s</button><button data-action="bluetooth-stop" ${this._loading || !scanners.some(scanner => scanner.scanning) ? "disabled" : ""}>Stop scan</button></div>
      <div class="grid">${nearbyCards}</div>
      ${this.renderDraftFooter("bluetooth", `
        <button data-action="reset-draft">Discard changes</button>
        <button class="primary" data-action="save-bluetooth-settings" ${this._loading ? "disabled" : ""}>Save Bluetooth settings</button>
      `)}
    `;
  }

  renderAudio() {
    const devices = this._data.devices || [];
    const pairs = this._data.stereo_pairs || [];
    const intercom = this._data.intercom || {};
    const latestIntercom = intercom.recent?.[0] || null;
    return `
      <div class="workspace-section-heading"><div><h2>Saved stereo pairs</h2><p class="muted">Pairs appear as Home Assistant media players and keep left/right routing.</p></div><button type="button" class="primary" data-action="new-stereo" ${devices.length < 2 ? "disabled" : ""}>${this.renderIcon("plus")} Create stereo pair</button></div>
      <div class="grid">
        ${pairs.map((pair) => `
          <article class="card device-card ${pair.ready ? "online" : ""}">
            <div class="device-head">
              <div><h2>${escapeHtml(pair.name)}</h2><div class="muted">Sendspin stereo pair</div></div>
              <span class="badge ${pair.ready ? "online" : ""}">${pair.ready ? "Ready" : "Unavailable"}</span>
            </div>
            <div class="facts">
              <div class="fact"><label>Left</label><span>${escapeHtml(pair.members?.[0]?.name || pair.left_device_id)}</span></div>
              <div class="fact"><label>Right</label><span>${escapeHtml(pair.members?.[1]?.name || pair.right_device_id)}</span></div>
              <div class="fact"><label>Left trim</label><span>${Number(pair.left_volume_percent ?? 100)}% · ${Number(pair.left_delay_ms || 0)} ms</span></div>
              <div class="fact"><label>Right trim</label><span>${Number(pair.right_volume_percent ?? 100)}% · ${Number(pair.right_delay_ms || 0)} ms</span></div>
            </div>
            <div class="row-actions"><button class="danger" data-remove-stereo="${escapeHtml(pair.id)}">Delete pair</button></div>
          </article>
        `).join("")}
      </div>
      ${!pairs.length ? `<section class="card section-card empty"><h3>No stereo pairs yet</h3><p class="muted">${devices.length < 2 ? "Pair at least two satellites to create stereo." : "Choose two satellites to create a left/right pair."}</p></section>` : ""}
      <section class="card section-card" style="margin-top:14px">
        <div class="device-head">
          <div><h3>Push-to-talk intercom</h3><div class="muted">Hold the satellite action button, speak, and release to broadcast to every other connected Tater satellite.</div></div>
          <span class="badge ${intercom.ready ? "online" : ""}">${intercom.ready ? "Ready" : "Needs two satellites"}</span>
        </div>
        <div class="facts">
          <div class="fact"><label>Connected</label><span>${Number(intercom.connected_count || 0)} satellites</span></div>
          <div class="fact"><label>Recording</label><span>${Number(intercom.active_count || 0) ? `${Number(intercom.active_count)} active` : "Idle"}</span></div>
          <div class="fact"><label>Latest</label><span>${latestIntercom ? `${escapeHtml(latestIntercom.phase)} · ${Number(latestIntercom.sent_count || 0)} delivered` : "No broadcasts yet"}</span></div>
          <div class="fact"><label>Privacy</label><span>Temporary memory only</span></div>
        </div>
        <p class="muted" style="margin-bottom:0">Intercom audio bypasses the Assist pipeline. Music is ducked with a firmware overlay when supported, and recordings expire automatically.</p>
      </section>
      <div class="workspace-profile-strip"><div><strong>Multi-room playback</strong><span class="muted">Group satellites and saved pairs with Home Assistant’s Join action.</span></div><button type="button" data-action="grouping-help">Grouping help ${this.renderIcon("arrow-top-right")}</button></div>
    `;
  }

  renderStereoPairEditor() {
    const devices = this._data.devices || [];
    const options = (selected = "") => devices.map((device) => `<option value="${escapeHtml(device.device_id)}" ${device.device_id === selected ? "selected" : ""}>${escapeHtml(device.name)}${device.connected ? "" : " (offline)"}</option>`).join("");
    return `
      ${devices.length >= 2 ? `
        <section class="card section-card" style="margin-top:14px">
          <h3>Create a stereo pair</h3>
          <div class="section-description">Choose the speaker that should reproduce each channel. Fine-tune delay only when the physical placement or hardware path needs compensation.</div>
          <div class="settings-grid">
            <label class="field"><span>Pair name</span><input data-stereo-name maxlength="80" placeholder="Office Stereo" value="${escapeHtml(this._stereoDraft.name || "")}"></label>
            <label class="field"><span>Left satellite</span><select data-stereo-left><option value="">Choose left speaker</option>${options(this._stereoDraft.left || "")}</select></label>
            <label class="field"><span>Right satellite</span><select data-stereo-right><option value="">Choose right speaker</option>${options(this._stereoDraft.right || "")}</select></label>
            <label class="field"><span>Left channel trim (%)</span><input data-stereo-left-volume type="number" min="0" max="100" value="${escapeHtml(this._stereoDraft.leftVolume ?? 100)}"></label>
            <label class="field"><span>Right channel trim (%)</span><input data-stereo-right-volume type="number" min="0" max="100" value="${escapeHtml(this._stereoDraft.rightVolume ?? 100)}"></label>
            <label class="field"><span>Left delay (ms)</span><input data-stereo-left-delay type="number" min="0" max="250" value="${escapeHtml(this._stereoDraft.leftDelay ?? 0)}"></label>
            <label class="field"><span>Right delay (ms)</span><input data-stereo-right-delay type="number" min="0" max="250" value="${escapeHtml(this._stereoDraft.rightDelay ?? 0)}"></label>
          </div>
          <div class="row-actions" style="margin-top:15px"><button type="button" data-action="discard-stereo">Discard pair draft</button><button type="button" class="primary" data-action="save-stereo" ${this._loading ? "disabled" : ""}>Create stereo media player</button></div>
        </section>
      ` : `<section class="card empty" style="margin-top:14px"><h3>Pair two satellites first</h3><p class="muted">At least two paired satellites are required for stereo.</p></section>`}
    `;
  }

  renderDeviceCard(device) {
    const firmware = device.firmware || {};
    const board = String(firmware.label || device.board || "Satellite");
    const hasScreen = device.capabilities?.display || /show|spot|box|crown|athena|rook|checkers/i.test(board);
    const searchText = [device.name, device.room, board, device.device_id].join(" ").toLowerCase();
    return `
      <article class="workspace-device-row" data-device-search-text="${escapeHtml(searchText)}" data-device-room="${escapeHtml(device.room || "")}">
        <span class="workspace-device-icon">${this.renderIcon(hasScreen ? "monitor" : "speaker")}</span>
        <div class="workspace-device-copy">
          <div class="workspace-device-name"><h2>${escapeHtml(device.name)}</h2>${firmware.update_available ? '<span class="badge update">Update available</span>' : ""}</div>
          <div class="workspace-device-meta">${device.room ? `${escapeHtml(device.room)} · ` : ""}${escapeHtml(board)}</div>
          <div class="workspace-device-meta">${escapeHtml(device.state || "offline")} · ${device.connected ? `${device.wifi_rssi ?? "—"} dBm` : `Last seen ${formatAge(device.last_seen)}`}</div>
          ${this.renderDeviceVolume(device)}
        </div>
        <div class="workspace-device-actions">
          <span class="connection-status ${device.connected ? "online" : ""}"><i></i>${device.connected ? "Online" : "Offline"}</span>
          <div class="row-actions"><button type="button" data-identify="${escapeHtml(device.device_id)}" ${device.connected ? "" : "disabled"}>Identify</button><button type="button" data-configure="${escapeHtml(device.device_id)}">Open ${this.renderIcon("arrow-right")}</button></div>
          <div class="row-actions secondary-actions">${firmware.has_ota && device.connected ? `<button type="button" data-ota="${escapeHtml(device.device_id)}">${firmware.update_available ? "Update" : "Reinstall"}</button>` : ""}${!device.connected ? `<button type="button" class="danger" data-forget="${escapeHtml(device.device_id)}">Forget</button>` : ""}</div>
        </div>
        ${
          device.ota?.in_progress
            ? `<div class="workspace-device-progress"><div class="progress"><span style="width:${Math.max(0, Math.min(100, Number(device.ota.progress || 0)))}%"></span></div><div class="muted">${escapeHtml(device.ota.message || "Updating…")}</div></div>`
            : ""
        }
      </article>
    `;
  }

  renderDeviceVolume(device) {
    if (device.capabilities?.speaker === false) return "";
    const rawValue = Number(device.settings?.volume_percent ?? 80);
    const value = Math.max(0, Math.min(100, Number.isFinite(rawValue) ? Math.round(rawValue) : 80));
    return `
      <div class="device-volume" style="--device-volume-progress:${value}%">
        <span class="device-volume-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" focusable="false">
            <path d="M4 9v6h4l5 4V5L8 9H4zm12.5 3a4.5 4.5 0 0 0-2.1-3.8v7.6a4.5 4.5 0 0 0 2.1-3.8zm-2.1-8.2v2.1a7 7 0 0 1 0 12.2v2.1a9 9 0 0 0 0-16.4z"></path>
          </svg>
        </span>
        <label class="device-volume-main">
          <span class="device-volume-head">
            <strong>Volume</strong>
            <span class="device-volume-feedback" data-volume-feedback></span>
            <output data-volume-output>${value}%</output>
          </span>
          <span class="device-volume-range">
            <span aria-hidden="true">0</span>
            <input type="range" min="0" max="100" step="1" value="${value}"
              aria-label="${escapeHtml(device.name)} speaker volume"
              data-device-volume="${escapeHtml(device.device_id)}" data-volume-last="${value}">
            <span aria-hidden="true">100</span>
          </span>
        </label>
      </div>
    `;
  }

  prepareSettingsDraft(settings) {
    const draft = clone(settings);
    if (draft.wake_detector_mode === "dual") draft.wake_detector_mode = "mww_oww";
    if (
      draft.wake_detector_mode === "mww" &&
      draft.oww_wake_word === "custom_url" &&
      Number(draft.wake_bundle_schema_version) > 0 &&
      draft.oww_wake_word_url
    ) {
      draft.wake_word = "custom_url";
      draft.wake_word_url = draft.oww_wake_word_url;
    }
    if (
      draft.wake_word === "custom_url" &&
      !draft.wake_model_asset_id &&
      isWakeWordCatalogUrl(draft.wake_word_url)
    ) {
      draft.wake_word = "catalog";
      draft.wake_word_catalog_url = draft.wake_word_url;
    } else {
      draft.wake_word_catalog_url = "";
    }
    if (
      draft.oww_wake_word === "custom_url" &&
      isWakeWordCatalogUrl(draft.oww_wake_word_url)
    ) {
      draft.oww_wake_word = "catalog";
      draft.oww_wake_word_catalog_url = draft.oww_wake_word_url;
    } else {
      draft.oww_wake_word_catalog_url = "";
    }
    return draft;
  }

  prepareDeviceDraft(deviceId, markDirty = false) {
    const device = (this._data?.devices || []).find((row) => row.device_id === deviceId);
    if (!device) return;
    if (deviceId !== this._selectedDeviceId) this.rememberDeviceDraft();
    this._selectedDeviceId = deviceId;
    if (!this.isScopeDirty("identity")) this._identityDrafts.set(deviceId, { device_name: device.name, room: device.room || "" });
    const saved = this._deviceDrafts.get(deviceId);
    if (saved && this.isScopeDirty("device")) {
      this._deviceDraft = clone(saved.draft);
      this._deviceOriginal = clone(saved.original);
      this._pipelineDraft = saved.pipeline;
      return;
    }
    this._deviceDraft = this.prepareSettingsDraft(device.settings);
    this._deviceOriginal = this.prepareSettingsDraft(device.settings);
    this._pipelineDraft = device.pipeline_id || "";
    if (markDirty) this.markDirty("device");
  }

  deviceSettingGroups(device) {
    const sections = this.settingsSectionsFor(this._deviceDraft, "device", device);
    const available = new Set(sections.map((section) => section.section));
    const groups = DEVICE_SETTING_GROUPS.filter((group) => ["voice", "diagnostics"].includes(group.id) || (group.id === "audio" && device.capabilities?.speaker !== false) || group.sections.some((section) => available.has(section)));
    const covered = new Set(DEVICE_SETTING_GROUPS.flatMap((group) => group.sections));
    const other = [...available].filter((section) => !covered.has(section));
    return [{ id: "overview", label: "Overview", sections: [] }, ...groups, ...(other.length ? [{ id: "other", label: "Other settings", sections: other }] : [])];
  }

  renderSectionNavigation(groups, active, attribute, label) {
    return `<nav class="workspace-section-nav" aria-label="${label}">${groups.map((group) => `<button type="button" ${attribute}="${group.id}" ${active === group.id ? 'aria-current="page"' : ""}>${group.label}</button>`).join("")}</nav>`;
  }

  renderDeviceEditor(device) {
    const pipelines = this._data.pipelines || [];
    const groups = this.deviceSettingGroups(device);
    const active = groups.find((group) => group.id === this._deviceSection) || groups[0];
    this._deviceSection = active.id;
    return `
      <button type="button" class="workspace-back" data-action="back">${this.renderIcon("arrow-left")} All satellites</button>
      <div class="editor-head workspace-editor-head">
        <div>
          <span class="workspace-eyebrow">${escapeHtml(device.room || "Satellite workspace")}</span>
          <h2>${escapeHtml(device.name)}</h2>
          <p class="muted">${escapeHtml(device.firmware?.label || device.board)} · Settings for this satellite</p>
        </div>
        <span class="connection-status ${device.connected ? "online" : ""}"><i></i>${device.connected ? "Online" : "Offline"}</span>
      </div>
      ${this.renderSectionNavigation(groups, active.id, "data-device-section", "Satellite settings")}
      ${active.id === "overview" ? this.renderDeviceOverview(device) : ""}
      ${active.id === "overview" ? this.renderDeviceIdentity(device) : ""}
      ${active.id === "voice" ? `
      <section class="card section-card">
        <h3>Home Assistant Voice</h3>
        <div class="settings-grid">
          <label class="field">
            <span>Assist pipeline</span>
            <select data-special="pipeline">
              <option value="" ${!this._pipelineDraft ? "selected" : ""}>Preferred pipeline</option>
              ${pipelines.map((row) => `<option value="${escapeHtml(row.id)}" ${row.id === this._pipelineDraft ? "selected" : ""}>${escapeHtml(row.name)}</option>`).join("")}
            </select>
          </label>
        </div>
      </section>
      ` : ""}
      ${active.id !== "overview" ? this.renderSettingsSections(this._deviceDraft, "device", device, { include: active.sections }) : ""}
      ${active.id === "audio" ? this.renderDeviceVolume(device) : ""}
      ${active.id === "diagnostics" ? this.renderDeviceDiagnostics(device) : ""}
      ${active.id !== "overview" ? this.renderDraftFooter("device", `
        <button data-sync-settings="${escapeHtml(device.device_id)}" ${device.connected ? "" : "disabled"}>Resend live settings</button>
        <button data-action="reset-device">Use all shared defaults</button>
        <button class="primary" data-action="save-device" ${this._loading ? "disabled" : ""}>Save satellite</button>
      `) : ""}
    `;
  }

  renderDeviceNetwork(device, detailed = false) {
    const network = device.connected ? (device.network || {}) : {};
    const connection = device.connected ? (network.connection || "Not reported") : "Offline";
    const link = network.ethernet_link === true ? "Up" : network.ethernet_link === false ? "Down" : "Not reported";
    const state = String(network.usb_ethernet_state || "").replaceAll("_", " ");
    return `<div class="fact"><label>Network</label><span>${escapeHtml(connection)}</span></div>
      <div class="fact"><label>Connection IP</label><span>${escapeHtml(network.connection_ip || "—")}</span></div>
      ${detailed ? `<div class="fact"><label>Ethernet IP</label><span>${escapeHtml(network.ethernet_ip || "—")}</span></div>
      <div class="fact"><label>Wi-Fi IP</label><span>${escapeHtml(network.wifi_ip || "—")}</span></div>
      <div class="fact"><label>Ethernet link</label><span>${link}</span></div>
      <div class="fact"><label>Ethernet adapter</label><span>${escapeHtml(state || "Not reported")}</span></div>` : ""}`;
  }

  renderDeviceOverview(device) {
    const firmware = device.firmware || {};
    return `<section class="card section-card"><h3>At a glance</h3><p class="muted">This satellite uses your shared voice defaults unless you override a setting.</p>
      <div class="facts">
        <div class="fact"><label>Hardware</label><span>${escapeHtml(firmware.label || device.board)}</span></div>
        <div class="fact"><label>Firmware</label><span>${escapeHtml(device.firmware_version || "Unknown")}</span></div>
        ${this.renderDeviceNetwork(device)}
        <div class="fact"><label>Wi-Fi signal</label><span>${device.wifi_rssi ?? "—"}${device.wifi_rssi != null ? " dBm" : ""}</span></div>
        <div class="fact"><label>Free memory</label><span>${formatBytes(device.free_heap)}</span></div>
        <div class="fact"><label>Last seen</label><span>${formatAge(device.last_seen)}</span></div>
        <div class="fact"><label>Voice state</label><span>${escapeHtml(device.state || "offline")}</span></div>
      </div>
      ${this.renderDeviceVolume(device)}
      <div class="row-actions"><button type="button" data-identify="${escapeHtml(device.device_id)}" ${device.connected ? "" : "disabled"}>${this.renderIcon("star-four-points-outline")} Identify satellite</button><button type="button" data-device-section="diagnostics">View diagnostics</button>${firmware.has_ota && device.connected ? `<button type="button" data-ota="${escapeHtml(device.device_id)}">${firmware.update_available ? "Install update" : "Reinstall latest"}</button>` : ""}${!device.connected ? `<button type="button" class="danger" data-forget="${escapeHtml(device.device_id)}">Forget satellite</button>` : ""}</div>
    </section>`;
  }

  renderDeviceIdentity(device) {
    const draft = this._identityDrafts.get(device.device_id) || { device_name: device.name, room: device.room || "" };
    const supported = device.capabilities?.identity_update === true;
    const disabled = this._loading || !supported || !device.connected;
    return `<section class="card section-card"><span class="workspace-eyebrow">Saved on this satellite</span><h3>Name &amp; room</h3>
      <p class="muted">Choose how this satellite appears and which room it uses. Changes apply live and stay saved after a restart.</p>
      ${String(device.last_error || "").startsWith("Name and room were not confirmed:") ? `<p class="banner error" role="alert">${escapeHtml(device.last_error)}</p>` : ""}
      ${!supported ? '<p class="muted">Update this satellite’s firmware to change its name and room.</p>' : !device.connected ? '<p class="muted">Connect this satellite before saving changes.</p>' : ''}
      <div class="settings-grid">
        <label class="field"><span>Satellite name</span><input data-identity="device_name" value="${escapeHtml(draft.device_name)}" maxlength="63" ${disabled ? "disabled" : ""}></label>
        <label class="field"><span>Room</span><input data-identity="room" value="${escapeHtml(draft.room)}" maxlength="63" placeholder="Unassigned" ${disabled ? "disabled" : ""}></label>
      </div><div class="row-actions"><span data-draft-status="identity">${this.isScopeDirty("identity") ? "Unsaved changes" : "Confirmed on satellite"}</span><button class="primary" data-save-identity ${disabled || !this.isScopeDirty("identity") ? "disabled" : ""}>${this._loading ? "Saving…" : "Save name & room"}</button></div>
    </section>`;
  }

  renderDeviceDiagnostics(device) {
    const xmos = device.xmos_firmware || {};
    const transport = device.transport || {};
    const sync = device.settings_sync || {};
    const wake = device.wake_model || {};
    const syncLabel = {
      never: "Not sent",
      sending: "Sending",
      sent: "Awaiting confirmation",
      confirmed: "Confirmed",
      timeout: "Not confirmed",
      failed: "Failed",
      offline: "Offline",
    }[sync.state] || String(sync.state || "Unknown");
    const wakeState = wake.downloading
      ? "Downloading"
      : wake.matches
        ? "Active"
        : wake.last_error
          ? `Not active — ${wake.last_error}`
          : "Not active";
    const appliedWakeSound =
      wake.wake_sound_enabled == null ? "Not reported by this board" : wake.wake_sound_enabled ? "Enabled" : "Disabled";
    const logs = (device.logs || [])
      .map((row) => {
        const when = row.ts ? new Date(Number(row.ts) * 1000).toLocaleTimeString() : "";
        return `${when} [${String(row.level || "info").toUpperCase()}] ${row.message || ""}`;
      })
      .join("\n");
    return `
      <section class="card section-card">
        <h3>Satellite Diagnostics</h3>
        <div class="facts">
          <div class="fact"><label>Firmware</label><span>${escapeHtml(device.firmware_version || "Unknown")}</span></div>
          ${this.renderDeviceNetwork(device, true)}
          <div class="fact"><label>Wi-Fi signal</label><span>${device.wifi_rssi ?? "—"}${device.wifi_rssi != null ? " dBm" : ""}</span></div>
          <div class="fact"><label>Free memory</label><span>${formatBytes(device.free_heap)}</span></div>
          <div class="fact"><label>Audio drops</label><span>${Number(device.audio_drops || 0)}</span></div>
          <div class="fact"><label>Settings sync</label><span>${escapeHtml(syncLabel)}</span></div>
          <div class="fact"><label>Settings generation</label><span>${Number(sync.generation || 0)}</span></div>
          <div class="fact"><label>Desired wake word</label><span>${escapeHtml(wake.desired || "Unknown")}</span></div>
          <div class="fact"><label>Active wake model</label><span>${escapeHtml(wake.active_label || wake.active || "None")}</span></div>
          <div class="fact"><label>Wake model state</label><span>${escapeHtml(wakeState)}</span></div>
          <div class="fact"><label>Desired wake sound</label><span>${wake.desired_wake_sound_enabled ? "Enabled" : "Disabled"}</span></div>
          <div class="fact"><label>Applied wake sound</label><span>${escapeHtml(appliedWakeSound)}</span></div>
          <div class="fact"><label>XMOS firmware</label><span>${escapeHtml(xmos.installed_version || "Not reported")}</span></div>
          <div class="fact"><label>TX queue</label><span>${escapeHtml(transport.audio_tx_queue_depth ?? "—")}</span></div>
        </div>
        ${sync.message ? `<div class="verifier-note">${escapeHtml(sync.message)}</div>` : ""}
        <details>
          <summary>Recent satellite log</summary>
          <pre>${escapeHtml(logs || "No satellite log messages have been received.")}</pre>
        </details>
      </section>
    `;
  }

  renderSettingsEditor(title, values, scope, sectionFilter = {}) {
    return `
      <div class="editor-head">
        <div>
          <h2>${escapeHtml(title)}</h2>
          <div class="muted">Changes are pushed live and confirmed by every connected satellite. A changed shared wake model or wake sound replaces conflicting per-satellite overrides.</div>
        </div>
      </div>
      ${this.renderSettingsSections(values || {}, scope, null, sectionFilter)}
      <div class="sticky-actions">
        <button data-action="reset-draft">Discard changes</button>
        <button class="primary" data-action="save-global" ${this._loading ? "disabled" : ""}>Save and update all</button>
      </div>
    `;
  }

  renderVoiceDefaults() {
    const sections = this.settingsSectionsFor(this._globalDraft || {}, "global", null, { exclude: ["wake", "feedback", "verifier", "bluetooth"] });
    const available = new Set(sections.map((section) => section.section));
    const covered = new Set(SHARED_SETTING_GROUPS.flatMap((group) => group.sections));
    const other = [...available].filter((section) => !covered.has(section));
    const groups = [{ id: "wake", label: "Wake profile", sections: [] }, ...SHARED_SETTING_GROUPS.filter((group) => group.sections.some((section) => available.has(section))), ...(other.length ? [{ id: "other", label: "Other settings", sections: other }] : [])];
    const active = groups.find((group) => group.id === this._voiceSection) || groups[0];
    this._voiceSection = active.id;
    return `
      ${this.renderSectionNavigation(groups, active.id, "data-voice-section", "Shared voice sections")}
      ${active.id === "wake" ? this.renderSharedWakeEditor(this._wakeDraft || {}) : `
      ${this.renderSettingsSections(this._globalDraft || {}, "global", null, { include: active.sections })}
      ${this.renderDraftFooter("global", `
        <button data-action="reset-draft">Discard shared changes</button>
        <button class="primary" data-action="save-global" ${this._loading ? "disabled" : ""}>Save shared settings</button>
      `)}
      `}
    `;
  }

  wakeModelSelection(values) {
    const prefix = values.wake_detector_mode === "mww" ? "" : "oww_";
    const source = values._wakeModelSource || (
      prefix === "" && values.wake_model_asset_id ? "upload" : values[`${prefix}wake_word`] || "hey_tater"
    );
    const url = source === "catalog" ? values[`${prefix}wake_word_catalog_url`] || values[`${prefix}wake_word_url`]
      : source === "custom_url" ? values[`${prefix}wake_word_url`] : "";
    return { source, url: String(url || "").trim() };
  }

  wakeModelCatalog(currentUrl) {
    const options = new Map();
    for (const type of ["mww", "oww", "nww"]) {
      for (const option of this.wakeWordCatalogOptions("", type)) {
        if (option.value) options.set(option.label, option);
      }
    }
    if (currentUrl && ![...options.values()].some((option) => option.value === currentUrl)) {
      options.set("Current catalog model", { value: currentUrl, label: "Current catalog model" });
    }
    return [...options.values()];
  }

  setWakeModelSelection(source, url = "") {
    const draft = this._wakeDraft;
    draft._wakeModelSource = source;
    if (source !== "upload") draft.wake_model_asset_id = "";
    for (const prefix of ["", "oww_"]) {
      draft[`${prefix}wake_word`] = source === "upload" ? "custom_url" : source;
      draft[`${prefix}wake_word_url`] = url;
      draft[`${prefix}wake_word_catalog_url`] = source === "catalog" ? url : "";
    }
    this.markDirty("wake");
  }

  wakeModelDetails(values) {
    const { source, url } = this.wakeModelSelection(values);
    if (source === "hey_tater") {
      return { name: "Hey Tater", oww: true, nww_architectures: ["cnn", "gru"], boundary: true, verifier: true };
    }
    if (source === "upload" && values.wake_model_asset_id) {
      const asset = (this._data.assets || []).find((row) => row.id === values.wake_model_asset_id);
      return { name: asset?.label || "Uploaded wake model", oww: false, nww_architectures: [], boundary: false, verifier: false };
    }
    return this._wakeModelPreview?.url === url ? this._wakeModelPreview.model : undefined;
  }

  wakeDetectorOptions(model) {
    return [
      ["mww", "microWakeWord (MWW)", true],
      ["oww", "openWakeWord (OWW)", model.oww],
      ["nww", "NanoWakeWord (NWW)", model.nww_architectures.length],
      ["mww_oww", "MWW + OWW", model.oww],
      ["mww_nww", "MWW + NWW", model.nww_architectures.length],
    ].filter(([, , available]) => available);
  }

  alignWakeDetector() {
    const values = this._wakeDraft;
    const model = this.wakeModelDetails(values);
    if (!model) return;
    if (!this.wakeDetectorOptions(model).some(([value]) => value === values.wake_detector_mode)) {
      const { source, url } = this.wakeModelSelection(values);
      this.setWakeModelSelection(source, url);
      values.wake_detector_mode = "mww";
    }
    if (["nww", "mww_nww"].includes(values.wake_detector_mode) && !model.nww_architectures.includes(values.nww_architecture)) {
      values.nww_architecture = model.nww_architectures[0];
      this.markDirty("wake");
    }
  }

  async checkWakeModel() {
    const { url } = this.wakeModelSelection(this._wakeDraft);
    if (!url) return;
    if (this._wakeModelPreview?.url === url && this._wakeModelPreview.promise) return this._wakeModelPreview.promise;
    const preview = { url };
    this._wakeModelPreview = preview;
    preview.promise = (async () => {
      try {
        const result = await this.api("POST", "settings/wake/preview", { url });
        if (!Array.isArray(result?.model?.nww_architectures)) throw new Error("The wake JSON could not be checked.");
        preview.model = result.model;
      } catch (error) {
        preview.error = formatApiError(error);
      }
      preview.promise = null;
      if (this._wakeModelPreview === preview && this.wakeModelSelection(this._wakeDraft).url === url) {
        this.alignWakeDetector();
        this.render();
      }
      return preview.model;
    })();
    this.render();
    return preview.promise;
  }

  async saveSharedWake() {
    const draft = this._wakeDraft;
    const { source, url } = this.wakeModelSelection(draft);
    if (draft.wake_engine === "micro_wake_word") {
      if (source === "upload" && !draft.wake_model_asset_id) throw new Error("Select or upload a microWakeWord model.");
      if (source === "catalog" || source === "custom_url") {
        if (!url) throw new Error("Choose a catalog model or enter a wake JSON URL.");
        const previewFailed = this._wakeModelPreview?.url === url && this._wakeModelPreview.error;
        if (!this.wakeModelDetails(draft) && !previewFailed) await this.checkWakeModel();
        // The bridge also supports MWW manifests reachable only from the satellite.
        if (!this.wakeModelDetails(draft) && draft.wake_detector_mode !== "mww") {
          throw new Error(this._wakeModelPreview?.error || "The wake JSON could not be checked.");
        }
      }
    }
    const settings = { ...draft };
    delete settings._wakeModelSource;
    const modelSource = source === "hey_tater" ? source : "custom_url";
    Object.assign(settings, {
      wake_word: modelSource,
      wake_word_url: url,
      oww_wake_word: url ? "custom_url" : "hey_tater",
      oww_wake_word_url: url,
    });
    await this.api("POST", "settings/wake", { settings });
  }

  renderSharedWakeEditor(values) {
    const connected = (this._data.devices || []).filter((device) => device.connected).length;
    const fields = (this._data.settings_schema || []).find((section) => section.section === "wake")?.fields || [];
    const engine = fields.find((field) => field.key === "wake_engine");
    const asset = fields.find((field) => field.key === "wake_model_asset_id");
    const enabled = (values.wake_engine || "micro_wake_word") === "micro_wake_word";
    const { source, url } = this.wakeModelSelection(values);
    const options = this.wakeModelCatalog(source === "catalog" ? url : "");
    const preview = this._wakeModelPreview?.url === url ? this._wakeModelPreview : null;
    const model = this.wakeModelDetails(values);
    const disabled = this._loading ? "disabled" : "";
    const sourceOptions = [
      ["hey_tater", "Built-in Hey Tater"],
      ["catalog", "Wake Word Catalog"],
      ["custom_url", "Custom JSON URL"],
      ["upload", "Upload a microWakeWord model"],
    ];
    return `
      <section class="card section-card">
        <div class="device-head">
          <div><h3>microWakeWord model</h3><div class="muted">Choose the wake phrase shared by your satellites.</div></div>
          <span class="badge ${connected ? "online" : ""}">${connected} connected</span>
        </div>
        ${enabled ? `
          <div class="wake-model-picker">
            <label class="field"><span>Model source</span><select data-wake-model-source ${disabled}>
              ${sourceOptions.map(([value, label]) => `<option value="${value}" ${value === source ? "selected" : ""} ${value === "catalog" && !options.length ? "disabled" : ""}>${label}</option>`).join("")}
            </select></label>
            ${source === "catalog" ? `
              <label class="field"><span>Catalog model</span><select data-wake-model-catalog ${disabled}>
                ${options.map((option) => `<option value="${escapeHtml(option.value)}" ${option.value === url ? "selected" : ""}>${escapeHtml(option.label)}</option>`).join("")}
              </select></label>
            ` : ""}
            ${source === "custom_url" ? `
              <div class="wake-model-url">
                <label class="field"><span>Wake model JSON URL</span><input type="url" data-wake-model-url value="${escapeHtml(url)}" placeholder="https://example.local/wake-word.wake-bundle.json" ${disabled}>
                  <small>Use a Trainer wake bundle or an ESPHome microWakeWord JSON.</small>
                </label>
                <button type="button" data-check-wake-model ${!url || preview?.promise || this._loading ? "disabled" : ""}>Check model</button>
              </div>
            ` : ""}
            ${source === "upload" && asset ? this.renderField({ ...asset, empty_option_label: "Select an uploaded model" }, values, "wake") : ""}
            <div data-wake-model-details>
              ${preview?.error ? `<p class="muted" role="status">${escapeHtml(preview.error)} ${source === "catalog" ? '<button type="button" data-check-wake-model>Retry</button>' : ""}</p>
                ${source === "custom_url" && values.wake_detector_mode !== "mww" ? '<button type="button" data-wake-mww-fallback>Use microWakeWord</button>' : ""}` : ""}
              ${preview?.promise ? '<p class="muted" role="status">Checking model…</p>' : ""}
              ${model ? this.renderWakeModePicker(values, model) : ""}
            </div>
          </div>` : ""}
        ${engine ? `<div class="wake-model-activation">${this.renderField(engine, values, "wake")}</div>` : ""}
        ${enabled ? this.renderWakeTuningOverrides(values) : ""}
        ${this.renderDraftFooter("wake", `
          <button data-reset-shared-wake ${disabled}>Discard wake changes</button>
          <button class="primary" data-save-shared-wake ${disabled}>Save and update all satellites</button>
        `)}
      </section>
    `;
  }

  renderWakeModePicker(values, model) {
    const selected = values.wake_detector_mode || "mww_oww";
    const options = this.wakeDetectorOptions(model);
    const disabled = this._loading ? "disabled" : "";
    const features = [["Wake boundary model", model.boundary], ["On-device verifier", model.verifier]];
    return `
      <div class="wake-model-features" aria-label="Optional wake models">
        <strong>${escapeHtml(model.name)}</strong>
        ${features.map(([label, included]) => `<div><span>${label}</span><span class="badge ${included ? "online" : ""}">${included ? "Included" : "Not included"}</span></div>`).join("")}
        <small class="muted">Optional models run on compatible satellites.</small>
      </div>
      <div class="wake-model-controls">
        <label class="field"><span>Wake detector</span><select data-wake-mode ${disabled}>
          ${options.map(([value, label]) => `<option value="${value}" ${selected === value ? "selected" : ""}>${label}</option>`).join("")}
        </select>${options.length > 1 ? "<small>Satellites that only support microWakeWord use it automatically. Dual modes require both detectors to agree.</small>" : ""}</label>
        ${["nww", "mww_nww"].includes(selected) ? `
          <label class="field"><span>NanoWakeWord architecture</span><select data-wake-architecture ${disabled}>
            ${model.nww_architectures.map((variant) => `<option value="${escapeHtml(variant)}" ${values.nww_architecture === variant ? "selected" : ""}>${escapeHtml(variant.toUpperCase())}</option>`).join("")}
          </select></label>` : ""}
      </div>
    `;
  }

  renderWakeTuningOverrides(values) {
    const mode = String(values?.wake_detector_mode || "mww_oww");
    const active = {
      mww: ["mww", "mww_oww", "mww_nww"].includes(mode),
      oww: ["oww", "mww_oww"].includes(mode),
      nww: ["nww", "mww_nww"].includes(mode),
    };
    const architecture = String(values?.nww_architecture || "cnn").toLowerCase();
    const owwDual = mode === "mww_oww";
    const models = [
      {
        key: "mww",
        title: "microWakeWord",
        enabled: "mww_tuning_override_enabled",
        threshold: "mww_threshold_override",
        patience: "mww_sliding_window_override",
        patienceLabel: "Sliding window",
        baseThreshold: values?.wake_profile_threshold ?? 0.98,
        basePatience: values?.wake_profile_sliding_window ?? 5,
      },
      {
        key: "oww",
        title: "openWakeWord",
        enabled: "oww_tuning_override_enabled",
        threshold: "oww_threshold_override",
        patience: "oww_patience_override",
        patienceLabel: "Patience",
        baseThreshold: owwDual
          ? values?.oww_profile_confirmation_threshold ?? 0.92
          : values?.oww_profile_threshold ?? 0.99,
        basePatience: owwDual
          ? values?.oww_profile_confirmation_patience ?? 3
          : values?.oww_profile_patience ?? 3,
      },
      {
        key: "nww",
        title: `NanoWakeWord ${architecture.toUpperCase()}`,
        enabled: "nww_tuning_override_enabled",
        threshold: "nww_threshold_override",
        patience: "nww_patience_override",
        patienceLabel: "Patience",
        baseThreshold:
          values?.[`nww_${architecture}_profile_threshold`] ??
          values?.nww_profile_threshold ??
          0.99,
        basePatience:
          values?.[`nww_${architecture}_profile_patience`] ??
          values?.nww_profile_patience ??
          3,
      },
    ].filter((model) => active[model.key]);
    if (!models.length) return "";
    return `
      <div class="wake-tuning">
        <div class="wake-tuning-head">
          <div>
            <h3>Wake model tuning</h3>
            <div class="muted">Bundle values stay active until you enable an override for that model.</div>
          </div>
        </div>
        <div class="wake-tuning-grid">
          ${models.map((model) => {
            const enabled = Boolean(values?.[model.enabled]);
            return `
              <article class="wake-tuning-card ${enabled ? "active" : ""}">
                <div class="wake-tuning-title"><strong>${escapeHtml(model.title)}</strong><span class="badge">Bundle ${escapeHtml(model.baseThreshold)} · ${escapeHtml(model.basePatience)}</span></div>
                <small>Override the trainer-tested values for built-in, catalog, and custom wake bundles.</small>
                <label class="wake-tuning-switch">
                  <input type="checkbox" data-setting="${model.enabled}" data-scope="wake" ${enabled ? "checked" : ""}>
                  <span>Override bundle values</span>
                </label>
                ${enabled ? `
                  <div class="wake-tuning-inputs">
                    <label class="field"><span>Threshold</span><input type="number" min="0.01" max="${model.key === "mww" ? "0.99" : "1"}" step="0.01" value="${escapeHtml(values?.[model.threshold] ?? model.baseThreshold)}" data-setting="${model.threshold}" data-scope="wake"></label>
                    <label class="field"><span>${escapeHtml(model.patienceLabel)}</span><input type="number" min="1" max="${model.key === "mww" ? "10" : "20"}" step="1" value="${escapeHtml(values?.[model.patience] ?? model.basePatience)}" data-setting="${model.patience}" data-scope="wake"></label>
                  </div>
                ` : ""}
              </article>
            `;
          }).join("")}
        </div>
      </div>
    `;
  }

  capabilityRequirementMet(definition, device, boardKey) {
    const required = String(definition?.required_capability || "").trim();
    if (!required) return true;
    if ((definition.capability_fallback_boards || []).includes(boardKey)) return true;
    const raw = device?.capabilities?.[required];
    const current = raw === true ? 1 : Number(raw || 0);
    const minimum = Number(definition.minimum_capability_version || 1);
    return Number.isFinite(current) && current >= minimum;
  }

  settingsSectionsFor(values, scope, device = null, sectionFilter = {}) {
    const boardKey = String(device?.board_key || device?.board || "")
      .trim()
      .toLowerCase()
      .replaceAll("-", "_");
    return (this._data.settings_schema || [])
      .filter((section) => !section.scopes || section.scopes.includes(scope))
      .filter(
        (section) =>
          !(section.include_boards || []).length ||
          section.include_boards.includes(boardKey),
      )
      .filter((section) => !(section.exclude_boards || []).includes(boardKey))
      .filter((section) => this.capabilityRequirementMet(section, device, boardKey))
      .filter((section) => !(sectionFilter.exclude || []).includes(section.section))
      .filter((section) => !(sectionFilter.include || []).length || sectionFilter.include.includes(section.section))
      .map(
        (section) => {
          const wakeFamily = sectionFilter.wakeFamily || device?.wake_family || "";
          const fields = (section.fields || [])
            .filter((field) => !(field.scopes || []).length || field.scopes.includes(scope))
            .filter((field) => !field.override_control)
            .filter((field) => !(sectionFilter.excludeFields || []).includes(field.key))
            .filter((field) => !(scope === "wake" && field.key === "wake_detector_mode"))
            .filter((field) => !(field.include_boards || []).length || field.include_boards.includes(boardKey))
            .filter((field) => !(field.exclude_boards || []).includes(boardKey))
            .filter((field) => this.capabilityRequirementMet(field, device, boardKey))
            .filter((field) => !(field.wake_families || []).length || field.wake_families.includes(wakeFamily))
            .filter((field) => !(field.detector_modes || []).length || field.detector_modes.includes(String(values?.wake_detector_mode || "mww")))
            .filter((field) => this.fieldVisible(field, values));
          return { ...section, fields };
        },
      )
      .filter((section) => section.fields.length);
  }

  renderSettingsSections(values, scope, device = null, sectionFilter = {}) {
    return this.settingsSectionsFor(values, scope, device, sectionFilter)
      .map((section) => {
          const contents = `
            ${sectionFilter.bare ? "" : `<h3>${escapeHtml(section.title)}</h3>`}
            ${sectionFilter.bare ? "" : `<div class="section-description">${escapeHtml(section.description || "")}</div>`}
            <div class="settings-grid">
              ${section.fields.map((field) => this.renderField(field, values, scope)).join("")}
            </div>
          `;
          return sectionFilter.bare ? contents : `<section class="card section-card">${contents}</section>`;
        })
      .join("");
  }

  renderTrainer() {
    const trainer = this._data.trainer_link || {};
    const pairing = trainer.pairing || {};
    const linked = Boolean(trainer.linked);
    return `
      ${this.renderSettingsSections(this._globalDraft || {}, "global", null, { include: ["feedback"] })}
      <section class="card section-card">
        <h3>Audio delivery</h3>
        <p class="muted">Uploads wait until the voice turn and playback finish. Counters reset when a satellite restarts.</p>
      </section>
      <div class="grid">
        ${(this._data.devices || []).map((device) => this.renderTrainerCapture(device)).join("") || '<section class="card section-card muted">Pair a satellite to see its capture reports.</section>'}
      </div>
      <section class="card section-card trainer-hero">
        <div class="trainer-head">
          <div class="trainer-identity">
            <div class="trainer-mark" aria-hidden="true">W</div>
            <div>
              <div class="muted">Optional · Auto-training</div>
              <h2>Auto-training link</h2>
              <div class="muted">Automatically apply newly trained wake models. Audio uploads do not need this link.</div>
            </div>
          </div>
          <span class="badge ${linked ? "online" : ""}">${linked ? "Linked" : "Not linked"}</span>
        </div>
        ${
          linked
            ? `
              <div class="facts trainer-status-grid">
                <div class="fact"><label>Trainer</label><span>${escapeHtml(trainer.trainer_name || "Wake Word Trainer")}</span></div>
                <div class="fact"><label>Model publisher URL</label><span>${escapeHtml(trainer.trainer_url || "Not reported")}</span></div>
                <div class="fact"><label>Linked</label><span>${escapeHtml(formatDateTime(trainer.linked_at))}</span></div>
                <div class="fact"><label>Last publish</label><span>${escapeHtml(trainer.last_publish_at ? `${trainer.last_wake_word || "Wake word"} · ${formatDateTime(trainer.last_publish_at)}` : "No wake word published yet")}</span></div>
              </div>
              <div class="row-actions">
                <button data-action="trainer-pair">Relink Trainer</button>
                <button class="danger" data-action="trainer-unlink">Unlink</button>
              </div>
            `
            : `
              <p class="muted" style="margin:18px 0">Enter the pairing code in the trainer’s Auto tab to allow model updates.</p>
              <button class="primary" data-action="trainer-pair">Link for auto-training</button>
            `
        }
      </section>
      ${
        pairing.active
          ? `
            <section class="card section-card trainer-code-card">
              <div class="muted">Auto-training pairing code</div>
              <div class="trainer-code">${escapeHtml(pairing.display_code)}</div>
              <div class="row-actions">
                <button data-copy-trainer-code="${escapeHtml(pairing.display_code)}">Copy code</button>
                <button data-copy-trainer-url="${escapeHtml(this._data.server_address)}">Copy Home Assistant address</button>
              </div>
              <ol class="trainer-steps">
                <li>Open the Wake Word Trainer and select the <strong>Auto</strong> tab.</li>
                <li>Select <strong>Link Tater</strong> and enter <span class="server">${escapeHtml(this._data.server_address)}</span>.</li>
                <li>Enter this code. It expires in about ${Math.max(1, Math.ceil(Number(pairing.expires_in_s || 0) / 60))} minute(s).</li>
              </ol>
            </section>
          `
          : ""
      }
      ${this.renderDraftFooter("trainer", `
        <button data-action="reset-draft">Discard changes</button>
        <button class="primary" data-action="save-trainer" ${this._loading ? "disabled" : ""}>Save audio settings</button>
      `)}
    `;
  }

  renderTrainerCapture(device) {
    const capture = device.trainer_capture || {};
    const enabled = device.settings?.capture_wake_audio || device.settings?.capture_close_misses;
    const error = String(capture.last_error || "");
    const status = !device.connected ? "Offline — last report"
      : !capture.reported ? "Waiting for satellite report"
      : !enabled ? "Capture disabled"
      : capture.upload_running ? "Uploading"
      : capture.upload_pending ? "Queued for idle"
      : error === "pending capture expired" ? "Capture expired"
      : error ? "Upload needs attention"
      : Number(capture.uploads || 0) > 0 ? "Uploaded"
      : "Waiting for a capture";
    const count = (key) => capture.reported ? Number(capture[key] || 0) : "—";
    return `
      <article class="card verifier-device">
        <div class="device-head">
          <div><h3>${escapeHtml(device.name)}</h3><div class="muted">${escapeHtml(device.wake_model?.active_label || device.wake_model?.active || "Wake word not reported")}</div></div>
          <span class="badge ${device.connected && status === "Uploaded" ? "online" : ""}">${escapeHtml(status)}</span>
        </div>
        <div class="facts">
          <div class="fact"><label>Uploaded clips</label><span>${count("uploads")}</span></div>
          <div class="fact"><label>Failed uploads</label><span>${count("upload_failures")}</span></div>
          <div class="fact"><label>Deferred attempts</label><span>${count("upload_deferred")}</span></div>
          <div class="fact"><label>Skipped clips</label><span>${count("upload_skipped")}</span></div>
          <div class="fact"><label>Last delivery detail</label><span>${escapeHtml(error || (capture.reported ? "No error reported" : "Not reported yet"))}</span></div>
          ${capture.free_internal_heap == null ? "" : `<div class="fact"><label>Internal memory free</label><span>${Number(capture.free_internal_heap).toLocaleString()} bytes</span></div>`}
        </div>
        ${!device.connected ? '<p class="muted">Reconnect the satellite for current delivery status.</p>' : ""}
      </article>
    `;
  }

  renderArbitration() {
    const arbitration = this._data.wake_arbitration || {};
    const draft = this._arbitrationDraft || {};
    const fields = arbitration.fields || [];
    const reasons = { strongest_audio: "Strongest audio", first_wake: "First wake", busy: "Already handling a turn" };
    return `
      <section class="card section-card trainer-hero">
        <div class="trainer-head">
          <div class="trainer-identity"><div class="trainer-mark" aria-hidden="true">${this.renderIcon("access-point-check")}</div>
            <div><h2>One wake. One reply.</h2><div class="muted">Choose which satellite answers when several hear the same wake word. Works with Home Assistant and Mini-Tater.</div></div>
          </div>
          <span class="badge ${arbitration.settings?.enabled ? "online" : ""}">${arbitration.settings?.enabled ? "Enabled" : "Disabled"}</span>
        </div>
        <div class="facts trainer-status-grid">
          <div class="fact"><label>Comparing now</label><span>${Number(arbitration.pending || 0)}</span></div>
          <div class="fact"><label>Protected rooms / home</label><span>${Number(arbitration.busy || 0)}</span></div>
          <div class="fact"><label>Saved selection window</label><span>${Number(arbitration.settings?.window_ms || 900)} ms</span></div>
        </div>
        <div class="verifier-note">Command audio stays buffered during selection, including the first words after the wake. Other satellites quietly return to idle. Button starts and continued conversations skip the comparison.</div>
      </section>
      <section class="card section-card">
        <h3>Choose who answers</h3>
        <div class="section-description">Save to apply to new wakes. The current conversation keeps its settings.</div>
        <div class="settings-grid">${fields.filter(field => !["release_ms", "busy_timeout_s"].includes(field.key)).map(field => this.renderField(field, draft, "arbitration")).join("")}</div>
      </section>
      <section class="card section-card">
        <h3>Keep the reply in one place</h3>
        <div class="section-description">Protect the winner while it listens, thinks, and speaks. The safety timeout releases a stuck turn automatically.</div>
        <div class="settings-grid">${fields.filter(field => ["release_ms", "busy_timeout_s"].includes(field.key)).map(field => this.renderField(field, draft, "arbitration")).join("")}</div>
        <p class="muted">In HA mode, Home Assistant also applies its own cooldown for the same wake phrase across the home, even when bridge arbitration is set to the same room.</p>
      </section>
      <section class="card section-card">
        <h3>Recent decisions</h3><div class="section-description">The last 30 decisions since the bridge started. Audio levels describe the comparison, not distance from the speaker.</div>
        ${(arbitration.history || []).map(row => `<article class="card">
          <div class="editor-head"><div><strong>${escapeHtml(row.winner)}</strong><div class="muted">${escapeHtml(row.room || "No room set")} · ${escapeHtml(row.phrase || "Wake")}</div></div><span class="badge">${escapeHtml(reasons[row.reason] || row.reason)}</span></div>
          <p class="muted">${escapeHtml(new Date(Number(row.timestamp) * 1000).toLocaleTimeString())} · ${(row.candidates || []).map(candidate => `${escapeHtml(candidate.name)}${candidate.selected ? " · selected" : " · quiet"} (${candidate.audio_dbfs == null ? "no comparison audio" : `${Number(candidate.audio_dbfs).toFixed(1)} dBFS`})`).join("; ")}</p>
        </article>`).join("") || '<p class="muted">Wake a satellite to see the result here.</p>'}
      </section>
      ${this.renderDraftFooter("arbitration", `<button data-action="reset-draft">Discard changes</button><button class="primary" data-action="save-arbitration" ${this._loading ? "disabled" : ""}>Save wake arbitration</button>`)}
    `;
  }

  renderVerifierControls(devices) {
    const settings = this._data.global_settings || {};
    const roomMode = settings.room_verifier_enabled === false ? "off" : "on";
    const sttMode = settings.wake_verifier_mode || "off";
    const labels = { on: "On", off: "Off", observe: "Observe", enforce: "On", require_match: "Require match" };
    const disabled = this._loading ? "disabled" : "";
    const button = (kind, mode, text) =>
      `<button type="button" data-verifier-kind="${kind}" data-verifier-mode="${mode}" ${disabled}>${text}</button>`;
    const selection = (device, kind, mode, defaultMode, options) => `
      <select data-verifier-device="${escapeHtml(device.device_id)}" data-verifier-kind="${kind}"
          aria-label="${escapeHtml(device.name)} ${kind === "room" ? "on-device" : "STT"} wake verification" ${disabled}>
        <option value="inherit" ${mode === "inherit" ? "selected" : ""}>Use default (${labels[defaultMode]})</option>
        ${options.map((value) => `<option value="${value}" ${mode === value ? "selected" : ""}>${labels[value]}</option>`).join("")}
      </select>`;
    return `
      <section class="card section-card">
        <h2>Verification controls</h2>
        <p class="section-description">On-device verification uses the satellite’s wake bundle. STT verification uses its Assist pipeline. Using both can add delay.</p>
        <div class="grid verifier-scope-controls">
          <div class="card"><h3>On-device verification</h3><div class="muted">Default for compatible satellites · ${labels[roomMode]}</div>
            <div class="row-actions">${button("room", "on", "Turn on for all")}${button("room", "off", "Turn off for all")}</div>
          </div>
          <div class="card"><h3>STT verification</h3><div class="muted">Default for satellites · ${labels[sttMode]}</div>
            <div class="row-actions">${button("stt", "enforce", "Turn on for all")}${button("stt", "require_match", "Require match for all")}${button("stt", "observe", "Observe on all")}${button("stt", "off", "Turn off for all")}</div>
            <small class="muted"><strong>Require match</strong> also blocks wakes if STT returns no text, fails, or times out at the bridge. If the satellite stops waiting first, it can still listen.</small>
          </div>
        </div>
        <p class="muted">Applying a mode to all clears individual overrides for that verifier.</p>
        ${devices.length ? `<div class="verifier-scope-table"><table aria-label="Wake verifier settings by satellite">
          <thead><tr><th>Satellite</th><th>On-device</th><th>STT</th></tr></thead><tbody>
          ${devices.map((device) => {
            const overrides = device.overrides || {};
            const caps = device.capabilities || {};
            const room = typeof overrides.room_verifier_enabled === "boolean" ? (overrides.room_verifier_enabled ? "on" : "off") : "inherit";
            const stt = overrides.wake_verifier_mode || "inherit";
            return `<tr><th scope="row">${escapeHtml(device.name)}${device.connected ? "" : '<small class="muted">Offline</small>'}</th>
              <td>${caps.room_verifier_toggle === true ? selection(device, "room", room, roomMode, ["on", "off"]) : caps.wake_bundle_verifier_version || device.room_verifier ? "Update firmware" : "Unavailable"}</td>
              <td>${device.wake_verifier?.supported ? selection(device, "stt", stt, sttMode, ["off", "observe", "enforce", "require_match"]) : "Unavailable"}</td></tr>`;
          }).join("")}
          </tbody></table></div>` : '<p class="muted">Pair a satellite to set its verifier modes.</p>'}
      </section>`;
  }

  renderRoomVerifier(devices) {
    const reports = devices.filter((device) => device.room_verifier);
    const countLabels = {
      enforce: ["accepted", "rejected"],
      observe: ["would accept", "would reject"],
    };
    const scoreLabel = (value) => Number.isFinite(value) ? value.toFixed(3) : "—";
    return `
      <section class="verifier-result-group" aria-labelledby="verifier-on-device">
        <h3 id="verifier-on-device">On-device</h3>
        <p class="muted">Counts reset when a satellite restarts.</p>
        ${reports.length ? `<table class="verifier-results-table" aria-label="On-device wake verification results">
          <thead><tr><th scope="col">Satellite</th><th scope="col">Checks</th><th scope="col">Last check</th></tr></thead>
          <tbody>${reports.map((device) => {
            const report = device.room_verifier;
            const [acceptedLabel, rejectedLabel] = countLabels[report.mode] || ["passed", "failed"];
            const lastCheck = [report.last_result, Number.isFinite(report.last_ms) ? `${report.last_ms} ms` : ""].filter(Boolean).join(" · ");
            return `<tr>
              <th scope="row"><strong>${escapeHtml(device.name)}</strong>
                <small class="${["Observe", "Enforcing"].includes(report.status) ? "verifier-status-active" : ""}">${escapeHtml(report.status)}</small>
              </th>
              <td><strong>${report.observed} checks</strong>
                <small>${report.would_accept} ${acceptedLabel} · ${report.would_reject} ${rejectedLabel}</small>
                <small>${report.skipped} skipped · ${report.failures} errors</small>
              </td>
              <td>
                ${lastCheck ? `<strong>${escapeHtml(lastCheck)}</strong>` : "<small>No checks recorded</small>"}
                ${Number.isFinite(report.last_score) || Number.isFinite(report.threshold) ? `<small>Score ${scoreLabel(report.last_score)} · Cutoff ${scoreLabel(report.threshold)}</small>` : ""}
                ${report.arena_bytes ? `<small>Memory arena ${Math.round(report.arena_bytes / 1024)} KiB</small>` : ""}
              </td>
            </tr>`;
          }).join("")}</tbody></table>` : '<p class="muted">Waiting for a satellite to report on-device verification.</p>'}
      </section>`;
  }

  renderVerifierTuning() {
    const values = this._globalDraft || {};
    const sections = this.settingsSectionsFor(values, "global", null, { include: ["verifier"], excludeFields: ["wake_verifier_mode"] });
    const fields = sections.flatMap((section) => section.fields);
    if (!fields.length) return "";
    const copy = {
      wake_verifier_threshold: ["Match threshold", "Minimum similarity to the wake phrase."],
      wake_verifier_window_ms: ["Audio window", "Amount of pre-wake audio sent to STT."],
      wake_verifier_timeout_ms: ["Wake-check wait", "How long the satellite waits for a decision before it starts listening."],
    };
    const dirty = this.isScopeDirty("verifier");
    return `<section class="card section-card" aria-labelledby="verifier-tuning">
      <div class="verifier-heading">
        <div><h2 id="verifier-tuning">STT tuning</h2><p class="section-description">Applies to satellites using STT verification.</p></div>
        <div class="row-actions">
          ${dirty ? '<button type="button" class="verifier-quiet" data-action="reset-draft">Discard changes</button>' : ""}
          <button type="button" class="primary" data-action="save-verifier" ${this._loading || !dirty ? "disabled" : ""}>Save STT tuning</button>
        </div>
      </div>
      <div class="verifier-sliders">${fields.map((field) => {
        const [label, description] = copy[field.key] || [field.label, field.description];
        return this.renderField({ ...field, label, description, compact_range: true }, values, "global");
      }).join("")}</div>
    </section>`;
  }

  renderVerifier() {
    const devices = this._data.devices || [];
    const totals = devices.reduce(
      (summary, device) => {
        const verifier = device.wake_verifier || {};
        const counts = verifier.server || verifier;
        summary.checks += Number(counts.count || 0);
        summary.matched += this.sttMatches(verifier);
        summary.rejected += Number(counts.rejections || 0);
        summary.failOpen += Number(counts.fail_open || 0);
        return summary;
      },
      { checks: 0, matched: 0, rejected: 0, failOpen: 0 },
    );
    return `
      ${this.renderVerifierControls(devices)}
      ${this.renderVerifierTuning()}
      <section class="card section-card verifier-results">
        <h2>Verification results</h2>
        ${this.renderRoomVerifier(devices)}
        <section class="verifier-result-group" aria-labelledby="verifier-stt">
          <div class="verifier-heading">
            <div><h3 id="verifier-stt">STT</h3><p class="muted">Observe records the result without blocking the wake.</p></div>
            <small class="muted">Uses each satellite’s Assist pipeline</small>
          </div>
          ${devices.length ? `<table class="verifier-results-table" aria-label="STT wake verification results">
            <thead><tr><th scope="col">Satellite</th><th scope="col">Checks</th><th scope="col">Last check</th></tr></thead>
            <tbody>${devices.map((device) => this.renderVerifierDevice(device)).join("")}</tbody>
          </table>` : '<p class="muted">No STT checks recorded yet.</p>'}
          <div class="verifier-heading verifier-result-footer">
            <small class="muted">${totals.checks} total checks · ${totals.matched} matched · ${totals.rejected} rejected · ${totals.failOpen} without a result</small>
            <button type="button" class="verifier-quiet" data-action="reset-verifier-stats" ${this._loading || !totals.checks ? "disabled" : ""}>Reset STT statistics</button>
          </div>
        </section>
      </section>
    `;
  }

  sttMatches(verifier) {
    if (verifier.server) return Number(verifier.server.accepted || 0);
    return Math.max(0, Number(verifier.accepted || 0) - Number(verifier.fail_open || 0));
  }

  renderVerifierDevice(device) {
    const verifier = device.wake_verifier || {};
    const counts = verifier.server || verifier;
    const checks = Number(counts.count || 0);
    const unavailable = Number(counts.fail_open || 0);
    const reported = verifier.device || {};
    const last = verifier.last || {};
    const pipeline = verifier.pipeline || {};
    const mode = String(verifier.mode || "off");
    const hasLast = Boolean(last.reason);
    const blocked = String(last.reason || "").includes("_blocked");
    const lastLabel = last.available === false ? "STT unavailable"
      : last.reason === "stt_no_text_blocked" ? "No transcript · Rejected"
      : last.reason === "server_timeout_blocked" ? "STT timed out · Rejected"
      : last.reason === "wake_phrase_unknown_blocked" ? "Unknown phrase · Rejected"
      : blocked ? "STT unavailable · Rejected"
      : last.accepted === false ? "STT mismatch" : "Matched";
    const lastCheck = [lastLabel, Number.isFinite(last.stt_ms) ? `${last.stt_ms.toFixed(1)} ms` : ""].filter(Boolean).join(" · ");
    const score = hasLast && last.available !== false && !blocked ?
      `${Math.round(Number(last.score || 0) * 100)}% match · ${Math.round(Number(last.threshold ?? this._globalDraft?.wake_verifier_threshold ?? 0.85) * 100)}% required` : "";
    const transcript = [last.transcript ? `“${last.transcript}”` : "", score].filter(Boolean).join(" · ");
    const firmwareMode = mode === "require_match" ? "enforce" : mode;
    const modePending = mode !== "off" && verifier.applied_mode !== firmwareMode;
    const status =
      !device.connected ? "Offline"
      : !verifier.supported ? "Firmware update needed"
      : mode === "off" ? "Off"
      : modePending ? "Applying settings"
      : mode === "require_match" ? "Require match"
      : mode === "observe" ? "Observe" : "Enforcing";
    const deviceReason = String(reported.last_reason || "");
    const deviceOutcome = reported.pending || deviceReason === "pending"
      ? "Waiting for result"
      : !deviceReason ? "Not reported yet"
      : deviceReason.includes("fail_open")
        ? deviceReason.includes("timeout") ? "Timed out — listening allowed" : "Check unavailable — listening allowed"
      : deviceReason.includes("_blocked") ? "Wake blocked"
      : deviceReason === "transcript_mismatch"
        ? mode === "observe" ? "Mismatch recorded — Observe mode" : "Wake blocked"
      : deviceReason === "matched" ? "Wake accepted"
      : deviceReason.replaceAll("_", " ");
    return `<tr>
      <th scope="row">
        <strong>${escapeHtml(device.name)}</strong>
        <small class="${["Observe", "Enforcing", "Require match"].includes(status) ? "verifier-status-active" : ""}">${escapeHtml(status)}</small>
        <small>${escapeHtml(pipeline.name || "Preferred Assist pipeline")}</small>
      </th>
      <td>
        <strong>${checks} checks</strong>
        ${checks ? `<small>${this.sttMatches(verifier)} matched · ${Number(counts.rejections || 0)} rejected</small>` : ""}
        ${unavailable ? `<small>${unavailable} continued without a result</small>` : ""}
      </td>
      <td>
        ${hasLast ? `<strong>${escapeHtml(lastCheck)}</strong>` : "<small>No checks recorded</small>"}
        ${transcript ? `<small>${escapeHtml(transcript)}</small>` : ""}
        <small>Engine ${escapeHtml(pipeline.stt_engine || "not configured")} · Expected ${escapeHtml(verifier.target_phrase || "phrase unknown")}</small>
        ${hasLast && last.available === false ? `<small>${escapeHtml(String(last.reason).replaceAll("_", " "))}</small>` : ""}
        ${verifier.supported && (mode !== "off" || deviceReason) ? `<small>Last satellite report · ${escapeHtml(deviceOutcome)}</small>` : ""}
      </td>
    </tr>`;
  }

  fieldVisible(field, values) {
    const condition = field.show_when;
    if (!condition) return true;
    return values?.[condition.key] === condition.equals;
  }

  wakeWordCatalogOptions(currentValue = "", modelType = "mww") {
    const sourceKey = modelType === "nww" ? "nww_options" : modelType === "oww" ? "oww_options" : "options";
    const options = clone(this._wakeWordCatalog?.[sourceKey] || []);
    if (
      currentValue &&
      isWakeWordCatalogUrl(currentValue) &&
      !options.some((option) => String(option.value) === String(currentValue))
    ) {
      const path = new URL(currentValue).pathname.split("/");
      const version = path.at(-2)?.replace("microWakeWords", "") || "Catalog";
      const label = decodeURIComponent(path.at(-1) || "wake_word.json")
        .replace(/\.json$/i, "")
        .replaceAll("_", " ")
        .replace(/\b\w/g, (letter) => letter.toUpperCase());
      options.unshift({ value: currentValue, label: `${label} [${version}]` });
    }
    if (!options.length) {
      options.push({ value: "", label: "Catalog unavailable" });
    }
    return options;
  }

  wakeWordCatalogDescription(field, modelType = "mww") {
    const catalog = this._wakeWordCatalog || {};
    const count = modelType === "mww"
      ? Number(catalog.count || 0)
      : this.wakeWordCatalogOptions("", modelType).filter((option) => option.value).length;
    const versions = Array.isArray(catalog.versions) ? catalog.versions : [];
    const range = versions.length
      ? versions.length === 1
        ? `V${versions[0]}`
        : `V${versions[0]}–V${versions.at(-1)}`
      : "";
    const summary = count
      ? `${count} official wake models${range ? ` across ${range}` : ""}.`
      : String(field.description || "");
    return [summary, catalog.warning].filter(Boolean).join(" ");
  }

  renderField(field, values, scope, inPicker = false) {
    const value = values?.[field.key] ?? "";
    const common = `data-setting="${escapeHtml(field.key)}" data-scope="${scope}"`;
    if (field.type === "percentage_range" || field.type === "duration_range") {
      const duration = field.type === "duration_range";
      const compact = field.compact_range;
      const minimum = Number(field.min ?? (duration ? 500 : 0.5));
      const maximum = Number(field.max ?? (duration ? 2000 : 1));
      const step = Number(field.step ?? (duration ? 100 : 0.01));
      const defaultValue = Number(field.default ?? (duration ? 500 : 0.85));
      const numericValue = Math.max(minimum, Math.min(maximum, Number(value === "" ? defaultValue : value)));
      const format = (number) => duration ? `${Math.round(number)} ms` : `${Math.round(number * 100)}%`;
      return `
        <div class="percentage-range-field">
          <div class="percentage-range-head"><span>${escapeHtml(field.label)}</span><output>${format(numericValue)}</output></div>
          <input type="range" ${common} aria-label="${escapeHtml(field.label)}" aria-valuetext="${format(numericValue)}" data-range-format="${duration ? "milliseconds" : "percent"}" min="${minimum}" max="${maximum}" step="${step}" value="${numericValue}">
          ${compact ? "" : `<div class="percentage-range-scale"><span>${format(minimum)} · ${escapeHtml(field.min_label || (duration ? "shorter wait" : "more tolerant"))}</span><span>${format(maximum)} · ${escapeHtml(field.max_label || (duration ? "more time to verify" : "exact match"))}</span></div>`}
          <div class="percentage-range-footer">
            <small>${escapeHtml(field.description || "")}</small>
            <button type="button" ${compact ? `class="verifier-quiet" aria-label="Reset ${escapeHtml(field.label.toLowerCase())}"` : ""}
              data-reset-setting="${escapeHtml(field.key)}" data-reset-scope="${scope}" data-reset-value="${defaultValue}" ${numericValue === defaultValue ? "disabled" : ""}>${compact ? "Reset" : `Reset to ${format(defaultValue)}`}</button>
          </div>
        </div>
      `;
    }
    if (field.type === "boolean") {
      return `
        <label class="toggle-field">
          <span>${escapeHtml(field.label)}</span>
          <input type="checkbox" ${common} ${value ? "checked" : ""}>
        </label>
      `;
    }
    if (field.type === "entity_list") {
      const selected = String(value || "")
        .split(",")
        .map((item) => item.trim())
        .filter(Boolean);
      const limit = Number(field.max_items || 0);
      const full = limit > 0 && selected.length >= limit;
      const options = clone(field.options || []);
      return `
        <div class="field">
          <span>${escapeHtml(field.label)}${limit ? ` (${selected.length}/${limit})` : ""}</span>
          <div class="entity-list">
            ${options.length
              ? options.map((option) => {
                  const checked = selected.includes(String(option.value));
                  return `
                    <label class="toggle-field">
                      <span>${escapeHtml(option.label)}</span>
                      <input type="checkbox" data-setting-list="${escapeHtml(field.key)}" data-scope="${scope}"
                        value="${escapeHtml(option.value)}" ${checked ? "checked" : ""} ${full && !checked ? "disabled" : ""}>
                    </label>
                  `;
                }).join("")
              : `<small>${escapeHtml(field.empty_label || "Nothing to choose from.")}</small>`}
          </div>
          ${field.description ? `<small>${escapeHtml(field.description)}</small>` : ""}
        </div>
      `;
    }
    if (field.type === "select") {
      const mode = String(values?.wake_detector_mode || "mww_oww");
      const catalogType = ["nww", "mww_nww"].includes(mode) ? "nww" : "oww";
      let options = field.key === "wake_word_catalog_url"
        ? this.wakeWordCatalogOptions(value, "mww")
        : field.key === "oww_wake_word_catalog_url"
          ? this.wakeWordCatalogOptions(value, catalogType)
          : clone(field.options || []);
      if (field.key === "nww_architecture") {
        const available = new Set(
          String(values?.nww_available_architectures || "")
            .split(",")
            .map((item) => item.trim().toLowerCase())
            .filter(Boolean),
        );
        const waitingForBundle =
          String(values?.oww_wake_word || "hey_tater") !== "hey_tater" &&
          available.size === 0;
        options = options.map((option) => ({
          ...option,
          disabled:
            waitingForBundle ||
            (available.size > 0 && !available.has(String(option.value).toLowerCase())),
        }));
      }
      const description =
        field.key === "wake_word_catalog_url"
          ? this.wakeWordCatalogDescription(field, "mww")
          : field.key === "oww_wake_word_catalog_url"
            ? this.wakeWordCatalogDescription(field, catalogType)
          : field.description || "";
      if (PICKER_SETTING_KEYS.has(field.key)) {
        if (inPicker && !options.length) return '<p class="muted">No options are available. Refresh the bridge to try again.</p>';
        if (inPicker) return `<div class="workspace-picker-options">${options.map((option) => `
          <label class="workspace-picker-option" data-picker-text="${escapeHtml(String(option.label).toLowerCase())}" ${!String(option.label).toLowerCase().includes(this._pickerQuery.toLowerCase()) ? "hidden" : ""}>
            <input type="radio" name="workspace-picker" ${common} value="${escapeHtml(option.value)}" ${String(option.value) === String(value) ? "checked" : ""} ${option.disabled ? "disabled" : ""}><span>${escapeHtml(option.label)}${option.disabled ? " — not in bundle" : ""}</span>
          </label>`).join("")}</div>`;
        const selected = options.find((option) => String(option.value) === String(value));
        return `<div class="field workspace-selection"><span>${escapeHtml(field.label)}</span><div class="workspace-selection-row"><strong>${escapeHtml(selected?.label || value || "Choose an option")}</strong><button type="button" data-pick-setting="${escapeHtml(field.key)}" data-pick-scope="${scope}" aria-label="Choose ${escapeHtml(field.label.toLowerCase())}">Choose ${this.renderIcon("arrow-top-right")}</button></div>${description ? `<small>${escapeHtml(description)}</small>` : ""}</div>`;
      }
      return `
        <label class="field">
          <span>${escapeHtml(field.label)}</span>
          <select ${common}>
            ${options.map((option) => `<option value="${escapeHtml(option.value)}" ${String(option.value) === String(value) ? "selected" : ""} ${option.disabled ? "disabled" : ""}>${escapeHtml(option.label)}${option.disabled ? " — not in bundle" : ""}</option>`).join("")}
          </select>
          ${description ? `<small>${escapeHtml(description)}</small>` : ""}
        </label>
      `;
    }
    if (field.type === "wake_model_asset" || field.type === "wake_sound_asset") {
      const kind = field.type === "wake_model_asset" ? "wake_model" : "wake_sound";
      const assets = (this._data.assets || []).filter((row) => row.kind === kind);
      return `
        <label class="field">
          <span>${escapeHtml(field.label)}</span>
          <div class="asset-row">
            <select ${common}>
              <option value="">${escapeHtml(field.empty_option_label || "Use external URL")}</option>
              ${assets.map((asset) => `<option value="${escapeHtml(asset.id)}" ${asset.id === value ? "selected" : ""}>${escapeHtml(asset.label)}</option>`).join("")}
            </select>
            <button type="button" data-upload-kind="${kind}" data-upload-key="${escapeHtml(field.key)}" data-upload-scope="${escapeHtml(scope)}">Upload</button>
          </div>
        </label>
      `;
    }
    const type =
      field.type === "color"
        ? "color"
        : field.type === "number"
          ? "number"
          : field.type === "time"
            ? "time"
            : "text";
    return `
      <label class="field">
        <span>${escapeHtml(field.label)}</span>
        <input type="${type}" ${common}
          value="${escapeHtml(value)}"
          ${field.min != null ? `min="${field.min}"` : ""}
          ${field.max != null ? `max="${field.max}"` : ""}
          ${field.step != null ? `step="${field.step}"` : ""}
          ${field.placeholder ? `placeholder="${escapeHtml(field.placeholder)}"` : ""}>
      </label>
    `;
  }

  renderFirmware() {
    const catalog = this._data.firmware || {};
    const browserCapability = browserUsbCapability();
    const devices = this._data.devices || [];
    const boardRows = Object.values(catalog.devices || {}).filter(
      (row) => row.browser_usb_supported !== false,
    );
    const boardValues = boardRows.map((row) => String(row.board || row.key));
    if (!boardValues.includes(this._recoveryBoard)) {
      this._recoveryBoard = boardValues[0] || "";
    }
    const recoveryBoardInfo = boardRows.find(
      (row) => String(row.board || row.key) === this._recoveryBoard,
    ) || {};
    if (
      (this._recoveryFlashKind === "ota" && !recoveryBoardInfo.has_ota) ||
      (this._recoveryFlashKind === "factory" && !recoveryBoardInfo.has_factory)
    ) {
      this._recoveryFlashKind = recoveryBoardInfo.has_factory ? "factory" : "ota";
    }
    const keepsSettings = this._recoveryFlashKind === "ota";
    return `
      ${this.renderSectionNavigation([{ id: "updates", label: "Updates" }, { id: "usb", label: "USB recovery" }], this._firmwareSection, "data-firmware-section", "Firmware sections")}
      ${this._firmwareSection === "updates" ? `
      <section class="card section-card">
        <div class="firmware-board">
          <div>
            <h2>Satellite Firmware</h2>
            <div class="muted">Release catalogs: ${escapeHtml(catalog.version || "Unavailable")}</div>
            ${catalog.last_error ? `<div class="banner error">${escapeHtml(catalog.last_error)}</div>` : ""}
          </div>
          <button data-action="refresh-firmware">Check for updates</button>
        </div>
      </section>
      <div class="grid">
        ${devices.map((device) => this.renderFirmwareDevice(device)).join("")}
      </div>
      ` : `
      <section class="card section-card" style="margin-top:14px">
        <h2>Browser USB Flasher</h2>
        <p class="muted">Connect the satellite directly to this computer and use Chrome or Edge to open its USB device picker.</p>
        <p class="muted">Echo devices use their model-specific Echo factory installers. ThirdReality S420 factory installation and recovery use Tater Local USB with the debug board. Their verified Wi-Fi OTA updates appear above.</p>
        <p class="muted">${escapeHtml(browserCapability.message)}</p>
        <div class="firmware-hosted-flasher">
          <span class="firmware-hosted-flasher-copy">
            <strong>Secure Tater USB Flasher</strong>
            <small>Use Tater’s HTTPS website to install the latest Factory or Keep Settings firmware when this Home Assistant page cannot access Browser USB.</small>
          </span>
          <a
            class="firmware-hosted-flasher-link"
            href="${escapeHtml(TATER_HOSTED_USB_FLASHER_URL)}"
            target="_blank"
            rel="noopener noreferrer"
          >Open Web Flasher ↗</a>
        </div>
        <div class="firmware-recovery-grid">
          <div class="firmware-recovery-step">
            <div class="firmware-recovery-step-head"><b>1</b><strong>Choose the satellite hardware</strong></div>
            <label class="field">
              <span>Satellite hardware</span>
              <select data-recovery-board>
                ${boardRows.map((row) => {
                  const board = String(row.board || row.key);
                  return `<option value="${escapeHtml(board)}" ${board === this._recoveryBoard ? "selected" : ""}>${escapeHtml(row.label)} · ${escapeHtml(row.flash_size)}</option>`;
                }).join("")}
              </select>
            </label>
          </div>
          <div class="firmware-recovery-step">
            <div class="firmware-recovery-step-head"><b>2</b><strong>Choose the USB flash type</strong></div>
            <div class="firmware-mode-grid" role="radiogroup" aria-label="USB flash type">
              <button
                class="firmware-mode-option ${this._recoveryFlashKind === "factory" ? "active" : ""}"
                data-recovery-kind="factory"
                role="radio"
                aria-checked="${this._recoveryFlashKind === "factory" ? "true" : "false"}"
                ${recoveryBoardInfo.has_factory ? "" : "disabled"}>
                <span class="firmware-mode-icon">↻</span>
                <span class="firmware-mode-copy"><strong>Factory</strong><small>Fresh installation. Erases Wi-Fi, pairing, and saved settings.</small></span>
              </button>
              <button
                class="firmware-mode-option ${this._recoveryFlashKind === "ota" ? "active" : ""}"
                data-recovery-kind="ota"
                role="radio"
                aria-checked="${this._recoveryFlashKind === "ota" ? "true" : "false"}"
                ${recoveryBoardInfo.has_ota ? "" : "disabled"}>
                <span class="firmware-mode-icon">✓</span>
                <span class="firmware-mode-copy"><strong>OTA Update · Keep Settings</strong><small>Updates over USB without erasing Wi-Fi, pairing, or saved settings.</small></span>
              </button>
            </div>
          </div>
          <div class="firmware-recovery-step">
            <div class="firmware-recovery-step-head"><b>3</b><strong>Prepare the verified installer</strong></div>
            <button class="primary" data-action="prepare-recovery">
              ${keepsSettings ? "Prepare OTA USB Update" : "Prepare Factory USB Installer"}
            </button>
          </div>
        </div>
        ${
          this._recovery?.blobUrl &&
          this._recovery.board === this._recoveryBoard &&
          this._recovery.flashKind === this._recoveryFlashKind
            ? `<div class="firmware-installer-ready"><esp-web-install-button manifest="${escapeHtml(this._recovery.blobUrl)}"></esp-web-install-button><div class="muted" style="margin-top:7px">Select Connect, choose the satellite USB serial port, then follow the ${keepsSettings ? "keep-settings update" : "factory installation"}.</div></div>`
            : ""
        }
      </section>
      `}
    `;
  }

  renderFirmwareDevice(device) {
    const firmware = device.firmware || {};
    return `
      <article class="card">
        <div class="device-head">
          <div><h3>${escapeHtml(device.name)}</h3><div class="muted">${escapeHtml(firmware.label || device.board)}</div></div>
          <span class="badge ${device.connected ? "online" : ""}">${device.connected ? "Online" : "Offline"}</span>
        </div>
        <div class="facts">
          <div class="fact"><label>Installed</label><span>${escapeHtml(device.firmware_version || "Unknown")}</span></div>
          <div class="fact"><label>Available</label><span>${escapeHtml(firmware.firmware_version || "Unknown")}</span></div>
        </div>
        ${firmware.ota_blocked_reason ? `<p class="muted">${escapeHtml(firmware.ota_blocked_reason)}</p>` : ""}
        <button class="${firmware.update_available ? "primary" : ""}" data-ota="${escapeHtml(device.device_id)}" ${device.connected && firmware.has_ota ? "" : "disabled"}>
          ${firmware.update_available ? "Install update" : "Reinstall latest"}
        </button>
        ${device.ota?.in_progress ? `<div class="progress"><span style="width:${Number(device.ota.progress || 0)}%"></span></div>` : ""}
      </article>
    `;
  }

  async saveDeviceVolume(input) {
    const deviceId = input.dataset.deviceVolume || "";
    const wrap = input.closest(".device-volume");
    const output = wrap?.querySelector("[data-volume-output]");
    const feedback = wrap?.querySelector("[data-volume-feedback]");
    const previous = Number(input.dataset.volumeLast ?? input.value ?? 80);
    const volume = Math.max(0, Math.min(100, Math.round(Number(input.value || 0))));
    if (!deviceId || input.disabled || volume === previous) return;
    input.disabled = true;
    if (feedback) {
      feedback.textContent = "Saving…";
      feedback.classList.remove("error");
    }
    try {
      const response = await this.api("POST", `settings/device/${deviceId}`, {
        settings: { volume_percent: volume },
      });
      const updated = response?.device;
      if (updated?.device_id) {
        this._data.devices = (this._data.devices || []).map((device) =>
          device.device_id === updated.device_id ? updated : device,
        );
      }
      const savedValue = Math.max(
        0,
        Math.min(100, Math.round(Number(updated?.settings?.volume_percent ?? volume))),
      );
      input.value = String(savedValue);
      input.dataset.volumeLast = String(savedValue);
      wrap?.style.setProperty("--device-volume-progress", `${savedValue}%`);
      if (output) output.textContent = `${savedValue}%`;
      if (feedback) {
        feedback.textContent = "Saved";
        window.setTimeout(() => {
          if (feedback.isConnected && feedback.textContent === "Saved") feedback.textContent = "";
        }, 2200);
      }
    } catch (error) {
      input.value = String(previous);
      wrap?.style.setProperty("--device-volume-progress", `${previous}%`);
      if (output) output.textContent = `${previous}%`;
      if (feedback) {
        feedback.textContent = "Couldn’t save";
        feedback.classList.add("error");
      }
      this._error = `Could not save satellite volume: ${formatApiError(error)}`;
    } finally {
      if (input.isConnected) input.disabled = false;
    }
  }

  bindDoorbellEvents(root) {
    root.querySelectorAll('[data-action="new-doorbell"]').forEach((button) => button.addEventListener("click", () => this.openDoorbell()));
    root.querySelectorAll("[data-doorbell-edit]").forEach((button) => button.addEventListener("click", () => this.openDoorbell(button.dataset.doorbellEdit)));
    root.querySelectorAll("[data-doorbell-section]").forEach((button) => button.addEventListener("click", () => { this._doorbellSection = button.dataset.doorbellSection; this.render(); }));
    root.querySelectorAll("[data-doorbell-setting]").forEach((input) => input.addEventListener(input.type === "text" || input.tagName === "TEXTAREA" ? "input" : "change", () => {
      const key = input.dataset.doorbellSetting;
      const draft = this._doorbellDraft;
      draft[key] = input.type === "checkbox" ? input.checked : input.type === "number" ? Number(input.value) : input.value;
      this.markDirty("doorbell");
      if (["trigger_entity", "camera_entity", "greeting_enabled"].includes(key)) {
        const catalog = this._data.doorbell?.catalog || {};
        const selected = (catalog.triggers || []).find((row) => row.id === draft.trigger_entity);
        if (key === "trigger_entity") {
          if (!(selected?.options || []).some((row) => row.value === draft.trigger_value)) draft.trigger_value = selected?.options?.[0]?.value || "";
          if (!draft.camera_entity && selected?.suggested_for?.length === 1) draft.camera_entity = selected.suggested_for[0];
        }
        const camera = (catalog.cameras || []).find((row) => row.id === draft.camera_entity);
        const speakers = (catalog.speakers || []).filter((row) => camera?.device_id && row.device_id === camera.device_id);
        if (!draft.speaker_entity && speakers.length === 1) draft.speaker_entity = speakers[0].id;
        this.render();
      }
    }));
    root.querySelectorAll("[data-doorbell-screen]").forEach((input) => input.addEventListener("change", () => {
      const selected = new Set(this._doorbellDraft.screens);
      if (input.checked) selected.add(input.dataset.doorbellScreen);
      else selected.delete(input.dataset.doorbellScreen);
      this._doorbellDraft.screens = [...selected]; this.markDirty("doorbell"); this.render();
    }));
    root.querySelector('[data-action="save-doorbell"]')?.addEventListener("click", () => {
      const draft = clone(this._doorbellDraft);
      this.run(async () => { const result = await this.api("POST", "doorbell/doorbells", { id: draft.id, doorbell: draft }); this._doorbellDraft = clone(result.doorbell); }, "Doorbell saved.", ["doorbell"]);
    });
    root.querySelector('[data-action="discard-doorbell"]')?.addEventListener("click", () => {
      const close = () => { this._doorbellDraft = null; this.clearDirty("doorbell"); this.render(); };
      if (this.isScopeDirty("doorbell")) this.confirmAction("Discard doorbell changes?", "Close the editor and discard these unsaved changes?", "Discard changes", close);
      else close();
    });
    root.querySelectorAll("[data-doorbell-test]").forEach((button) => button.addEventListener("click", () => {
      if (this.isScopeDirty("doorbell") && this._doorbellDraft?.id === button.dataset.doorbellTest) { this._error = "Save this doorbell’s changes before testing."; this.render(); return; }
      this.run(async () => { await this.api("POST", `doorbell/doorbells/${encodeURIComponent(button.dataset.doorbellTest)}/test`, {}); this._doorbellSection = "activity"; }, "Test finished. Review the speaker and screen results below.");
    }));
    root.querySelectorAll("[data-doorbell-delete]").forEach((button) => button.addEventListener("click", () => {
      const id = button.dataset.doorbellDelete;
      this.confirmAction("Delete this doorbell?", "Stop its trigger and remove the saved doorbell. Recent activity remains available.", "Delete doorbell", () => this.run(async () => {
        await this.api("DELETE", `doorbell/doorbells/${encodeURIComponent(id)}`);
        if (this._doorbellDraft?.id === id) { this._doorbellDraft = null; this.clearDirty("doorbell"); }
      }, "Doorbell removed."));
    }));
  }

  bindAwarenessEvents(root) {
    root.querySelectorAll('[data-action="new-awareness"]').forEach((button) => button.addEventListener("click", () => this.openAwarenessMonitor()));
    root.querySelectorAll("[data-awareness-edit]").forEach((button) => button.addEventListener("click", () => this.openAwarenessMonitor(button.dataset.awarenessEdit)));
    root.querySelectorAll("[data-awareness-section]").forEach((button) => button.addEventListener("click", () => {
      this._awarenessSection = button.dataset.awarenessSection;
      this.render();
    }));
    root.querySelectorAll("[data-awareness-setting]").forEach((input) => {
      input.addEventListener(input.type === "text" || input.tagName === "TEXTAREA" ? "input" : "change", () => {
        const key = input.dataset.awarenessSetting;
        this._awarenessDraft[key] = input.type === "checkbox" ? input.checked : input.type === "number" ? Number(input.value) : input.value;
        this.markDirty("awareness");
        if (key === "camera_entity" || key === "trigger_entity") {
          const triggers = this._data.awareness?.catalog?.triggers || [];
          if (key === "camera_entity" && !this._awarenessDraft.trigger_entity) {
            const suggested = triggers.filter((row) => (row.suggested_for || []).includes(input.value));
            if (suggested.length === 1) this._awarenessDraft.trigger_entity = suggested[0].id;
          }
          const selected = triggers.find((row) => row.id === this._awarenessDraft.trigger_entity);
          if (!(selected?.options || []).some((row) => row.value === this._awarenessDraft.trigger_value)) this._awarenessDraft.trigger_value = selected?.options?.[0]?.value || "";
          this.render();
        }
      });
    });
    root.querySelectorAll("[data-awareness-destination]").forEach((input) => input.addEventListener("change", () => {
      const selected = new Set(this._awarenessDraft.destinations);
      if (input.checked) selected.add(input.dataset.awarenessDestination);
      else selected.delete(input.dataset.awarenessDestination);
      this._awarenessDraft.destinations = [...selected];
      this.markDirty("awareness");
      this.render();
    }));
    root.querySelector('[data-action="save-awareness"]')?.addEventListener("click", () => {
      const draft = clone(this._awarenessDraft);
      this.run(async () => {
        const result = await this.api("POST", "awareness/monitors", { id: draft.id, monitor: draft });
        this._awarenessDraft = clone(result.monitor);
      }, "Awareness monitor saved.", ["awareness"]);
    });
    root.querySelector('[data-action="discard-awareness"]')?.addEventListener("click", () => {
      const close = () => { this._awarenessDraft = null; this.clearDirty("awareness"); this.render(); };
      if (this.isScopeDirty("awareness")) this.confirmAction("Discard monitor changes?", "Close the editor and discard this monitor’s unsaved changes?", "Discard changes", close);
      else close();
    });
    root.querySelectorAll("[data-awareness-test]").forEach((button) => button.addEventListener("click", () => {
      if (this.isScopeDirty("awareness") && this._awarenessDraft?.id === button.dataset.awarenessTest) {
        this._error = "Save this monitor’s changes before testing.";
        this.render();
        return;
      }
      return this.run(async () => {
      await this.api("POST", `awareness/monitors/${encodeURIComponent(button.dataset.awarenessTest)}/test`, {});
      this._awarenessSection = "activity";
      }, "Test finished. Review the description and delivery results below.");
    }));
    root.querySelectorAll("[data-awareness-delete]").forEach((button) => button.addEventListener("click", () => {
      const id = button.dataset.awarenessDelete;
      this.confirmAction("Delete this monitor?", "Stop watching its trigger and remove the saved monitor. Recent activity remains available.", "Delete monitor", () => this.run(async () => {
        await this.api("DELETE", `awareness/monitors/${encodeURIComponent(id)}`);
        if (this._awarenessDraft?.id === id) { this._awarenessDraft = null; this.clearDirty("awareness"); }
      }, "Awareness monitor removed."));
    }));
    root.querySelectorAll("[data-vision-setting]").forEach((input) => input.addEventListener("input", () => {
      this._visionDraft[input.dataset.visionSetting] = input.value;
      this.markDirty("vision");
    }));
    root.querySelector('[data-action="save-vision"]')?.addEventListener("click", () => this.run(async () => {
      const settings = pickSettings(this._visionDraft, new Set([...VISION_SETTING_KEYS].filter((key) => !key.endsWith("_set"))));
      settings.vision_provider = this.visionProvider();
      const result = await this.api("POST", "vision/settings", { settings });
      this._data.tater_assistant.settings = result.settings;
      this._visionDraft = pickSettings(result.settings, VISION_SETTING_KEYS);
      Object.assign(this._taterDraft, this._visionDraft);
    }, "Shared Vision settings saved.", ["vision"]));
    root.querySelector('[data-action="reset-vision-draft"]')?.addEventListener("click", () => {
      this._visionDraft = pickSettings(this._data.tater_assistant?.settings || {}, VISION_SETTING_KEYS);
      this.clearDirty("vision");
      this.render();
    });
  }

  bindEvents() {
    const root = this.shadowRoot;
    if (this._tab === "dashboard-studio") this._studio.bindEvents();
    this.bindAwarenessEvents(root);
    this.bindDoorbellEvents(root);
    root.querySelectorAll("[data-tab]").forEach((button) => {
      button.addEventListener("click", () => this.navigate(button.dataset.tab));
    });
    root.querySelector("[data-device-search]")?.addEventListener("input", (event) => {
      this._deviceQuery = event.target.value;
      this.applyDeviceFilter();
    });
    root.querySelector("[data-room-filter]")?.addEventListener("change", (event) => {
      this._roomFilter = event.target.value;
      this.applyDeviceFilter();
    });
    for (const [attribute, property] of [["device-section", "_deviceSection"], ["voice-section", "_voiceSection"], ["firmware-section", "_firmwareSection"]]) {
      root.querySelectorAll(`[data-${attribute}]`).forEach((button) => button.addEventListener("click", () => {
        this[property] = button.getAttribute(`data-${attribute}`);
        this.render();
      }));
    }
    root.querySelectorAll("[data-hydra-section]").forEach((button) => button.addEventListener("click", () => {
      this._hydraSection = button.dataset.hydraSection;
      this.render();
    }));
    root.querySelectorAll("[data-assistant-mode]").forEach((button) => button.addEventListener("click", () => {
      this._taterDraft.assistant_mode = button.dataset.assistantMode;
      this.markDirty("tater");
      this.render();
    }));
    root.querySelectorAll("[data-tater-provider]").forEach((button) => button.addEventListener("click", () => {
      const [kind, provider] = String(button.dataset.taterProvider || "").split(":");
      if (!["stt", "tts"].includes(kind) || !["openai", "wyoming"].includes(provider)) return;
      this._taterDraft[`${kind}_provider`] = provider;
      this.markDirty("tater");
      this.render();
    }));
    root.querySelectorAll("[data-tater-vision-provider]").forEach((button) => button.addEventListener("click", () => {
      this._visionDraft.vision_provider = button.dataset.taterVisionProvider === "openai_compatible" ? "openai_compatible" : "base";
      this.markDirty("vision");
      this.render();
    }));
    root.querySelectorAll("[data-entity-scope]").forEach((button) => button.addEventListener("click", () => {
      this._taterDraft.entity_scope = button.dataset.entityScope;
      this.markDirty("tater");
      this.render();
    }));
    root.querySelectorAll("[data-tater-setting]").forEach((input) => {
      const update = () => {
        let value = input.type === "checkbox" ? input.checked : input.value;
        if (input.type === "number") value = Number(value);
        const key = input.dataset.taterSetting;
        this._taterDraft[key] = value;
        this.markDirty("tater");
        if (key === "hydra_beast_mode_enabled" || key === "vision_provider" || /^hydra_llm_(astraeus|thanatos|hermes)_provider$/.test(key)) this.render();
      };
      input.addEventListener(input.tagName === "TEXTAREA" ? "input" : "change", update);
    });
    const testMessageInput = root.querySelector("[data-tater-test-message]");
    const testImageInput = root.querySelector("[data-tater-test-image]");
    testMessageInput?.addEventListener("input", (event) => {
      this._testMessage = event.target.value;
    });
    root.querySelector('[data-action="attach-tater-image"]')?.addEventListener("click", () => testImageInput?.click());
    testImageInput?.addEventListener("change", async () => {
      const files = [...(testImageInput.files || [])];
      if (!files.length) return;
      if (files.length > 4) {
        this._error = "Attach no more than four images at a time.";
        this.render();
        return;
      }
      const accepted = new Set(["image/jpeg", "image/png", "image/webp", "image/gif"]);
      if (files.some((file) => !accepted.has(file.type))) {
        this._error = "Images must be JPEG, PNG, WebP, or GIF files.";
        this.render();
        return;
      }
      if (files.some((file) => file.size > 5 * 1024 * 1024) || files.reduce((sum, file) => sum + file.size, 0) > 12 * 1024 * 1024) {
        this._error = "Each image must be 5 MB or smaller, with 12 MB total per message.";
        this.render();
        return;
      }
      try {
        this._testImages = await Promise.all(files.map(async (file) => ({
          name: file.name || "Image",
          type: file.type,
          size: file.size,
          data_url: `data:${file.type};base64,${await fileToBase64(file)}`,
        })));
        this._error = "";
      } catch (error) {
        this._error = `Could not read the image: ${formatApiError(error)}`;
      }
      this.render();
    });
    root.querySelectorAll("[data-remove-tater-image]").forEach((button) => button.addEventListener("click", () => {
      this._testImages.splice(Number(button.dataset.removeTaterImage), 1);
      this.render();
    }));
    const submitTaterTest = () => {
      if (this._loading) return;
      const text = String(testMessageInput?.value || "").trim();
      if (!text && !this._testImages.length) return;
      return this.run(async () => {
        const payload = { text, conversation_id: this._testConversationId };
        if (this._testImages.length) payload.images = this._testImages.map((image) => ({ name: image.name, data_url: image.data_url }));
        const result = await this.api("POST", "tater/test", payload);
        this._testConversationId = result.conversation_id || this._testConversationId;
        this._testMessage = "";
        this._testImages = [];
      }, "Tater completed the test turn.");
    };
    testMessageInput?.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" || event.isComposing) return;
      event.preventDefault();
      return submitTaterTest();
    });
    root.querySelector('[data-action="save-tater"]')?.addEventListener("click", () => {
      const settings = clone(this._taterDraft);
      Object.keys(settings).filter((key) => key.endsWith("_set") || key.startsWith("vision_")).forEach((key) => delete settings[key]);
      this.run(async () => {
        const result = await this.api("POST", "tater/settings", { settings });
        this._data.tater_assistant.settings = result.settings;
        this._taterDraft = clone(result.settings);
      }, "Tater assistant settings saved.", ["tater"]);
    });
    root.querySelector('[data-action="reset-tater-draft"]')?.addEventListener("click", () => {
      this.clearDirty("tater");
      this._taterDraft = clone(this._data.tater_assistant?.settings || {});
      this.render();
    });
    root.querySelector('[data-action="test-tater"]')?.addEventListener("click", submitTaterTest);
    root.querySelector('[data-action="clear-hydra-ledger"]')?.addEventListener("click", () => {
      this.confirmAction("Clear Hydra ledger?", "Remove all stored mini-Tater execution records?", "Clear ledger", () => this.run(
        () => this.api("POST", "tater/hydra/clear", { ledger: true, conversations: false }),
        "Hydra ledger cleared.",
      ));
    });
    root.querySelector('[data-action="clear-hydra-conversations"]')?.addEventListener("click", () => {
      this.confirmAction("Clear Tater conversations?", "Remove all stored follow-up context and test messages?", "Clear conversations", () => this.run(
        () => this.api("POST", "tater/hydra/clear", { ledger: false, conversations: true }),
        "Tater conversation data cleared.",
      ));
    });
    for (const [action, dialog] of [["server", "server"], ["new-stereo", "stereo"], ["grouping-help", "groups"]]) {
      root.querySelectorAll(`[data-action="${action}"]`).forEach((button) => button.addEventListener("click", () => {
        this._dialogFocus = button;
        this._dialog = dialog;
        this.render();
      }));
    }
    root.querySelectorAll('[data-action="close-dialog"]').forEach((button) => button.addEventListener("click", () => this.closeDialog()));
    root.querySelector('[data-action="confirm-dialog"]')?.addEventListener("click", () => {
      const action = this._confirmation?.action;
      this._confirmation = null;
      action?.();
    });
    root.querySelector('[data-action="discard-stereo"]')?.addEventListener("click", () => {
      this._stereoDraft = {};
      this.clearDirty("stereo");
      this.render();
    });
    root.querySelector("[data-dialog-backdrop]")?.addEventListener("click", (event) => {
      if (event.target === event.currentTarget) this.closeDialog();
    });
    root.querySelectorAll("[data-pick-setting]").forEach((button) => button.addEventListener("click", () => {
      this._dialogFocus = button;
      this._picker = { key: button.dataset.pickSetting, scope: button.dataset.pickScope };
      this._pickerQuery = "";
      this._dialog = "picker";
      this.render();
    }));
    root.querySelector("[data-picker-search]")?.addEventListener("input", (event) => {
      this._pickerQuery = event.target.value;
      root.querySelectorAll("[data-picker-text]").forEach((option) => { option.hidden = !option.dataset.pickerText.includes(this._pickerQuery.toLowerCase()); });
      const empty = root.querySelector("[data-picker-empty]");
      if (empty) empty.hidden = [...root.querySelectorAll("[data-picker-text]")].some((option) => !option.hidden);
    });
    for (const [attribute, key] of [["name", "name"], ["left", "left"], ["right", "right"], ["left-volume", "leftVolume"], ["right-volume", "rightVolume"], ["left-delay", "leftDelay"], ["right-delay", "rightDelay"]]) {
      root.querySelector(`[data-stereo-${attribute}]`)?.addEventListener("input", (event) => {
        this._stereoDraft[key] = event.target.value;
        this.markDirty("stereo");
      });
    }
    root.querySelectorAll('[data-action="refresh"]').forEach((button) =>
      button.addEventListener("click", () => this.load()),
    );
    root.querySelectorAll('[data-action="pair"]').forEach((button) =>
      button.addEventListener("click", () => {
        this._dialogFocus = button;
        this._dialog = "pairing";
        this.run(async () => {
          const pairing = await this.api("POST", "pairing", {});
          this._data.pairing = pairing;
        }, "Pairing mode started. Enter the code during satellite setup.");
      }),
    );
    root.querySelectorAll('[data-action="bluetooth-pair"]').forEach((button) =>
      button.addEventListener("click", () => {
        const card = button.closest("[data-bluetooth-device]");
        const pin = String(card?.querySelector("[data-bluetooth-pin]")?.value || "").replace(/\D/g, "");
        const satelliteId = String(card?.querySelector("[data-bluetooth-satellite]")?.value || "");
        if (pin.length !== 6) {
          this._error = "Enter the Bluetooth device’s six-digit PIN.";
          this.render();
          return;
        }
        this.run(
          () => this.api("POST", "bluetooth/pair", {
            address: button.dataset.address,
            satellite_id: satelliteId,
            pin,
          }),
          "Bluetooth pairing completed. Home Assistant can now use this satellite for the device.",
        );
      }),
    );
    root.querySelector('[data-action="bluetooth-scan"]')?.addEventListener("click", () => this.run(
      () => this.api("POST", "bluetooth/scan", { duration_s: 15 }), "Discovery started for 15 seconds.",
    ));
    root.querySelector('[data-action="bluetooth-stop"]')?.addEventListener("click", () => this.run(
      () => this.api("POST", "bluetooth/scan", { stop: true }), "Discovery stopped. Active connections are preserved.",
    ));
    root.querySelectorAll('[data-action="bluetooth-unpair"]').forEach((button) =>
      button.addEventListener("click", () => {
        this.confirmAction("Unpair Bluetooth device?", `Remove ${button.dataset.address} from this satellite?`, "Unpair device", () => this.run(
          () => this.api("POST", "bluetooth/unpair", {
            address: button.dataset.address,
            satellite_id: button.dataset.satelliteId,
          }),
          "Bluetooth device unpaired.",
        ));
      }),
    );
    root.querySelector('[data-action="save-stereo"]')?.addEventListener("click", () => {
      const value = (selector) => root.querySelector(selector)?.value ?? "";
      const name = String(value("[data-stereo-name]")).trim();
      const left = String(value("[data-stereo-left]"));
      const right = String(value("[data-stereo-right]"));
      if (!name || !left || !right) {
        this._error = "Enter a pair name and choose both satellites.";
        this.render();
        return;
      }
      if (left === right) {
        this._error = "Left and right satellites must be different.";
        this.render();
        return;
      }
      this.run(
        async () => { await this.api("POST", "stereo-pairs", {
          pair: {
            name,
            left_device_id: left,
            right_device_id: right,
            left_volume_percent: Number(value("[data-stereo-left-volume]") || 100),
            right_volume_percent: Number(value("[data-stereo-right-volume]") || 100),
            left_delay_ms: Number(value("[data-stereo-left-delay]") || 0),
            right_delay_ms: Number(value("[data-stereo-right-delay]") || 0),
          },
        }); this._dialog = ""; this._stereoDraft = {}; },
        "Stereo pair created. Its media player is ready in Home Assistant.",
        ["stereo"],
      );
    });
    root.querySelectorAll("[data-remove-stereo]").forEach((button) =>
      button.addEventListener("click", () => {
        this.confirmAction("Delete stereo pair?", "The physical satellite media players remain available.", "Delete pair", () => this.run(
          () => this.api("DELETE", `stereo-pairs/${encodeURIComponent(button.dataset.removeStereo)}`),
          "Stereo pair deleted.",
        ));
      }),
    );
    root.querySelectorAll("[data-device-volume]").forEach((input) => {
      const updateVisual = () => {
        const value = Math.max(0, Math.min(100, Math.round(Number(input.value || 0))));
        const wrap = input.closest(".device-volume");
        const output = wrap?.querySelector("[data-volume-output]");
        wrap?.style.setProperty("--device-volume-progress", `${value}%`);
        if (output) output.textContent = `${value}%`;
      };
      input.addEventListener("input", updateVisual);
      input.addEventListener("change", () => this.saveDeviceVolume(input));
      updateVisual();
    });
    root.querySelectorAll('[data-action="trainer-pair"]').forEach((button) =>
      button.addEventListener("click", () =>
        this.run(async () => {
          const pairing = await this.api("POST", "trainer/pairing", {});
          this._data.trainer_link = {
            ...(this._data.trainer_link || {}),
            pairing,
          };
        }, "Trainer pairing mode started. Enter the code in the trainer’s Auto tab."),
      ),
    );
    root.querySelectorAll('[data-action="trainer-unlink"]').forEach((button) =>
      button.addEventListener("click", () => {
        this.confirmAction("Unlink Wake Word Trainer?", "Publishing stops until the trainer is linked again.", "Unlink trainer", () => this.run(
          () => this.api("POST", "trainer/manage/unlink", {}),
          "Wake Word Trainer unlinked.",
        ));
      }),
    );
    root.querySelectorAll("[data-copy-trainer-code]").forEach((button) =>
      button.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(button.dataset.copyTrainerCode || "");
          this._notice = "Trainer pairing code copied.";
        } catch (_error) {
          this._error = "Could not copy the pairing code. Select and copy it manually.";
        }
        this.render();
      }),
    );
    root.querySelectorAll("[data-copy-trainer-url]").forEach((button) =>
      button.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(button.dataset.copyTrainerUrl || "");
          this._notice = "Home Assistant address copied.";
        } catch (_error) {
          this._error = "Could not copy the address. Select and copy it manually.";
        }
        this.render();
      }),
    );
    root.querySelectorAll("[data-copy-pairing-code]").forEach((button) => button.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(button.dataset.copyPairingCode || ""); this._notice = "Pairing code copied."; }
      catch { this._error = "Could not copy the pairing code. Select and copy it manually."; }
      this.render();
    }));
    root.querySelectorAll("[data-configure]").forEach((button) =>
      button.addEventListener("click", () => {
        this.prepareDeviceDraft(button.dataset.configure);
        this._deviceSection = "overview";
        this.render();
      }),
    );
    root.querySelectorAll("[data-identify]").forEach((button) =>
      button.addEventListener("click", () =>
        this.run(
          () => this.api("POST", `command/${button.dataset.identify}/identify`, {}),
          "Identification message played.",
        ),
      ),
    );
    root.querySelectorAll("[data-forget]").forEach((button) =>
      button.addEventListener("click", () => {
        this.confirmAction("Forget satellite?", "This revokes the saved credential. The satellite must pair again before it can reconnect.", "Forget satellite", () => this.run(
          () => this.api("DELETE", `device/${button.dataset.forget}`),
          "Satellite forgotten. Use a new pairing code to add it again.",
          [`device:${button.dataset.forget}`, `identity:${button.dataset.forget}`],
        ));
      }),
    );
    root.querySelectorAll("[data-ota]").forEach((button) =>
      button.addEventListener("click", () => {
        this.confirmAction("Install satellite firmware?", "The board-matched firmware will be installed wirelessly. The satellite restarts after flashing; Wi-Fi and pairing are kept.", "Install firmware", () => this.run(
          () => this.api("POST", `firmware/install/${button.dataset.ota}`, {}),
          "OTA update started. The satellite will reconnect after flashing.",
        ));
      }),
    );
    root.querySelectorAll("[data-sync-settings]").forEach((button) =>
      button.addEventListener("click", () =>
        this.run(
          () => this.api("POST", `command/${button.dataset.syncSettings}/sync-settings`, {}),
          "Live settings sent. Wake-model downloads continue in the background.",
        ),
      ),
    );
    const wakeSource = root.querySelector("[data-wake-model-source]");
    const wakeUrl = root.querySelector("[data-wake-model-url]");
    const checkModel = root.querySelector("[data-check-wake-model]");
    wakeSource?.addEventListener("change", () => {
      const source = wakeSource.value;
      const url = source === "catalog" ? this.wakeModelCatalog("")[0]?.value || "" : "";
      this.setWakeModelSelection(source, url);
      this.alignWakeDetector();
      if (url) void this.checkWakeModel();
      else this.render();
    });
    root.querySelector("[data-wake-model-catalog]")?.addEventListener("change", (event) => {
      this.setWakeModelSelection("catalog", event.target.value);
      void this.checkWakeModel();
    });
    wakeUrl?.addEventListener("input", () => {
      this.setWakeModelSelection("custom_url", wakeUrl.value.trim());
      if (checkModel) checkModel.disabled = !wakeUrl.value.trim();
      const details = root.querySelector("[data-wake-model-details]");
      if (details) details.hidden = true;
    });
    wakeUrl?.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && wakeUrl.value.trim()) {
        event.preventDefault();
        void this.checkWakeModel();
      }
    });
    checkModel?.addEventListener("click", () => void this.checkWakeModel());
    root.querySelector("[data-wake-mww-fallback]")?.addEventListener("click", () => {
      const { source, url } = this.wakeModelSelection(this._wakeDraft);
      this.setWakeModelSelection(source, url);
      this._wakeDraft.wake_detector_mode = "mww";
      this.render();
    });
    if (wakeSource && !this.isScopeDirty("wake")) {
      const { url } = this.wakeModelSelection(this._wakeDraft);
      if (url && this._wakeModelPreview?.url !== url) queueMicrotask(() => {
        if (wakeSource.isConnected && this.hassReady() && this.wakeModelSelection(this._wakeDraft).url === url && this._wakeModelPreview?.url !== url) {
          void this.checkWakeModel();
        }
      });
    }
    root.querySelector("[data-wake-mode]")?.addEventListener("change", (event) => {
      const { source, url } = this.wakeModelSelection(this._wakeDraft);
      this.setWakeModelSelection(source, url);
      this._wakeDraft.wake_detector_mode = event.target.value;
      this.alignWakeDetector();
      this.render();
    });
    root.querySelector("[data-wake-architecture]")?.addEventListener("change", (event) => {
      this._wakeDraft.nww_architecture = event.target.value;
      this.markDirty("wake");
      this.render();
    });
    root.querySelectorAll("[data-setting-list]").forEach((input) =>
      input.addEventListener("change", () => {
        const target = {
          global: this._globalDraft,
          wake: this._wakeDraft,
        }[input.dataset.scope] || this._deviceDraft;
        const key = input.dataset.settingList;
        target[key] = [...root.querySelectorAll("[data-setting-list]")]
          .filter((item) => item.dataset.settingList === key && item.checked)
          .map((item) => item.value)
          .join(",");
        this.markDirty(input.dataset.scope, key);
        this.render();
      }),
    );
    root.querySelectorAll("[data-reset-setting]").forEach((button) =>
      button.addEventListener("click", () => {
        const target = {
          global: this._globalDraft,
          wake: this._wakeDraft,
          arbitration: this._arbitrationDraft,
        }[button.dataset.resetScope] || this._deviceDraft;
        target[button.dataset.resetSetting] = Number(button.dataset.resetValue);
        this.markDirty(button.dataset.resetScope, button.dataset.resetSetting);
        this.render();
      }),
    );
    root.querySelectorAll("[data-setting]").forEach((input) => {
      if (input.type === "range") {
        input.addEventListener("input", () => {
          const output = input.closest(".percentage-range-field")?.querySelector("output");
          const valueText = input.dataset.rangeFormat === "milliseconds"
            ? `${Math.round(Number(input.value))} ms`
            : `${Math.round(Number(input.value) * 100)}%`;
          if (output) output.textContent = valueText;
          input.setAttribute("aria-valuetext", valueText);
        });
      }
      input.addEventListener("change", () => {
        const target = {
          global: this._globalDraft,
          wake: this._wakeDraft,
          arbitration: this._arbitrationDraft,
        }[input.dataset.scope] || this._deviceDraft;
        let value = input.type === "checkbox" ? input.checked : input.value;
        if (input.type === "number" || input.type === "range") value = Number(value);
        target[input.dataset.setting] = value;
        if (input.dataset.setting === "eq_preset") {
          const field = (this._data.settings_schema || []).flatMap(section => section.fields || []).find(field => field.key === "eq_preset");
          const bands = field?.presets?.[value];
          if (Array.isArray(bands)) {
            (field.band_keys || []).forEach((key, index) => {
              target[key] = bands[index];
              this.markDirty(input.dataset.scope, key);
            });
            target.eq_loudness = false;
            this.markDirty(input.dataset.scope, "eq_loudness");
          }
        } else if (input.dataset.setting.startsWith("eq_band_") || input.dataset.setting === "eq_loudness") {
          target.eq_preset = "manual";
          this.markDirty(input.dataset.scope, "eq_preset");
        }
        if (input.dataset.scope === "wake" && input.dataset.setting === "wake_model_asset_id") this.alignWakeDetector();
        this.markDirty(input.dataset.scope, input.dataset.setting);
        if (input.type === "radio" && this._dialog === "picker") { this.closeDialog(); return; }
        if (input.dataset.setting === "wake_engine" && value === "micro_wake_word" &&
            this.wakeModelSelection(target).url && !this.wakeModelDetails(target)) {
          void this.checkWakeModel();
          return;
        }
        const controlsConditionalFields = (this._data.settings_schema || []).some(
          (section) =>
            (section.fields || []).some(
              (field) => field.show_when?.key === input.dataset.setting,
            ),
        );
        if (
          input.dataset.setting.startsWith("eq_") ||
          controlsConditionalFields ||
          ["wake_engine", "wake_model_asset_id", "mww_tuning_override_enabled", "oww_tuning_override_enabled", "nww_tuning_override_enabled", "wake_sound", "aec_enabled", "wake_verifier_mode", "wake_verifier_threshold", "wake_verifier_window_ms", "wake_verifier_timeout_ms"].includes(
            input.dataset.setting,
          )
        ) {
          this.render();
        }
      });
    });
    root.querySelector('[data-special="pipeline"]')?.addEventListener("change", (event) => {
      this._pipelineDraft = event.target.value;
      this.markDirty("device");
    });
    root.querySelectorAll("[data-upload-kind]").forEach((button) =>
      button.addEventListener("click", () => this.uploadAsset(button)),
    );
    root.querySelector('[data-action="save-global"]')?.addEventListener("click", () =>
      this.run(
        () => this.api("POST", "settings/global", {
          settings: pickSettings(this._globalDraft, VOICE_DEFAULT_SETTING_KEYS),
        }),
        "Shared satellite settings saved and pushed live.",
        ["global"],
      ),
    );
    root.querySelector('[data-action="save-bluetooth-settings"]')?.addEventListener("click", () =>
      this.run(
        () => this.api("POST", "settings/global", {
          settings: pickSettings(this._globalDraft, BLUETOOTH_SETTING_KEYS),
        }),
        "Bluetooth settings saved and pushed live.",
        ["bluetooth"],
      ),
    );
    root.querySelector('[data-action="save-trainer"]')?.addEventListener("click", () =>
      this.run(
        () => this.api("POST", "settings/trainer", {
          settings: pickSettings(this._globalDraft, TRAINER_SETTING_KEYS),
        }),
        "Trainer settings saved and pushed live.",
        ["trainer"],
      ),
    );
    root.querySelector('[data-action="save-arbitration"]')?.addEventListener("click", () =>
      this.run(
        () => this.api("POST", "settings/arbitration", { settings: clone(this._arbitrationDraft) }),
        "Wake arbitration saved. Applies to new wakes in both assistant modes.",
        ["arbitration"],
      ),
    );
    root.querySelectorAll("button[data-verifier-mode]").forEach((button) =>
      button.addEventListener("click", () => this.run(
        () => this.api("POST", "settings/verifier", {
          kind: button.dataset.verifierKind, mode: button.dataset.verifierMode,
        }),
        "Wake verifier mode applied to all satellites.",
      )),
    );
    root.querySelectorAll("select[data-verifier-device]").forEach((select) =>
      select.addEventListener("change", () => this.run(
        () => this.api("POST", "settings/verifier", {
          kind: select.dataset.verifierKind, mode: select.value, device_id: select.dataset.verifierDevice,
        }),
        "Wake verifier mode saved for this satellite.",
      )),
    );
    root.querySelector('[data-action="save-verifier"]')?.addEventListener("click", () =>
      this.run(
        () => this.api("POST", "settings/verifier", {
          settings: pickSettings(this._globalDraft, WAKE_VERIFIER_SETTING_KEYS),
        }),
        "STT tuning saved.",
        ["verifier"],
      ),
    );
    root.querySelector('[data-action="reset-verifier-stats"]')?.addEventListener("click", () =>
      this.confirmAction(
        "Reset STT statistics?",
        "Clear the bridge’s STT counts and last STT results for all satellites.",
        "Reset STT statistics",
        () => this.run(
          () => this.api("POST", "settings/verifier", { action: "reset_statistics" }),
          "STT statistics reset.",
        ),
      ),
    );
    root.querySelector("[data-save-shared-wake]")?.addEventListener("click", () =>
      this.run(
        () => this.saveSharedWake(),
        "Wake settings saved and pushed to all satellites.",
        ["wake"],
      ),
    );
    root.querySelector("[data-reset-shared-wake]")?.addEventListener("click", () => {
      const values =
        this._data.shared_wake_settings ||
        this._data.wake_family_settings?.echo ||
        this._data.wake_family_settings?.mww ||
        {};
      this._wakeDraft = this.prepareSettingsDraft(values);
      this.clearDirty("wake");
      this.render();
    });
    root.querySelector('[data-action="reset-draft"]')?.addEventListener("click", () => {
      const scope = { trainer: "trainer", verifier: "verifier", arbitration: "arbitration", bluetooth: "bluetooth" }[this._tab] || "global";
      this.clearDirty(scope);
      this.syncDrafts(this._data);
      this.render();
    });
    root.querySelector('[data-action="save-device"]')?.addEventListener("click", () => {
      const changes = {};
      Object.entries(this._deviceDraft || {}).forEach(([key, value]) => {
        if (JSON.stringify(value) !== JSON.stringify(this._deviceOriginal?.[key])) changes[key] = value;
      });
      this.run(
        () =>
          this.api("POST", `settings/device/${this._selectedDeviceId}`, {
            settings: changes,
            pipeline_id: this._pipelineDraft,
          }),
        "Satellite overrides saved and pushed live.",
        ["device"],
      );
    });
    root.querySelectorAll("[data-identity]").forEach((input) => {
      input.addEventListener("input", () => {
        const draft = this._identityDrafts.get(this._selectedDeviceId);
        if (!draft) return;
        draft[input.dataset.identity] = input.value;
        this.markDirty("identity");
        const save = root.querySelector("[data-save-identity]");
        if (save) save.disabled = this._loading;
      });
    });
    root.querySelector("[data-save-identity]")?.addEventListener("click", () => {
      const deviceId = this._selectedDeviceId;
      const values = clone(this._identityDrafts.get(deviceId));
      this.run(() => this.api("POST", `settings/device/${deviceId}/identity`, values), "Satellite confirmed its new name and room.", ["identity"]);
    });
    root.querySelector('[data-action="reset-device"]')?.addEventListener("click", () => {
      this.confirmAction("Use all shared defaults?", "Remove all firmware setting overrides from this satellite?", "Use shared defaults", () => this.run(
        () => this.api("POST", `settings/device/${this._selectedDeviceId}/reset`, {}),
        "Satellite now follows all shared defaults.",
        ["device"],
      ));
    });
    root.querySelector('[data-action="back"]')?.addEventListener("click", () => {
      this.navigate("satellites");
    });
    root.querySelector('[data-action="refresh-firmware"]')?.addEventListener("click", () =>
      this.run(
        () => this.api("POST", "firmware/refresh", {}),
        "Firmware catalog refreshed.",
      ),
    );
    const recoveryBoard = root.querySelector("[data-recovery-board]");
    recoveryBoard?.addEventListener("change", () => {
      this._recoveryBoard = recoveryBoard.value;
      if (this._recovery && this._recovery.board !== this._recoveryBoard) {
        if (this._recovery.blobUrl) URL.revokeObjectURL(this._recovery.blobUrl);
        this._recovery = null;
      }
      this.render();
    });
    root.querySelectorAll("[data-recovery-kind]").forEach((button) => {
      button.addEventListener("click", () => {
        if (button.disabled) return;
        const flashKind = button.dataset.recoveryKind === "ota" ? "ota" : "factory";
        this._recoveryFlashKind = flashKind;
        if (this._recovery && this._recovery.flashKind !== flashKind) {
          if (this._recovery.blobUrl) URL.revokeObjectURL(this._recovery.blobUrl);
          this._recovery = null;
        }
        this.render();
      });
    });
    root.querySelector('[data-action="prepare-recovery"]')?.addEventListener("click", () =>
      this.prepareRecovery(),
    );
  }

  async uploadAsset(button) {
    const kind = button.dataset.uploadKind;
    const settingKey = button.dataset.uploadKey;
    const scope = button.dataset.uploadScope || (this._tab === "defaults" ? "global" : "device");
    const accept = kind === "wake_model" ? ".tflite,application/octet-stream" : ".wav,audio/wav";
    const picker = document.createElement("input");
    picker.type = "file";
    picker.accept = accept;
    picker.addEventListener("change", async () => {
      const file = picker.files?.[0];
      if (!file) return;
      const label = prompt("Name this wake asset", file.name.replace(/\.[^.]+$/, "")) || "";
      if (!label) return;
      const scopeKey = this.settingScope(scope, settingKey);
      const deviceId = this._selectedDeviceId;
      this.markDirty(scope, settingKey);
      this._error = "";
      this._notice = "";
      this._loading = true;
      this.render();
      try {
        const result = await this.api("POST", "assets", {
          kind,
          filename: file.name,
          label,
          data_b64: await fileToBase64(file),
        });
        this._loading = false;
        await this.load(true);
        const targets = scope === "device"
          ? [deviceId === this._selectedDeviceId ? this._deviceDraft : null, this._deviceDrafts.get(deviceId)?.draft]
          : [{ wake: this._wakeDraft, global: this._globalDraft }[scope]];
        targets.filter(Boolean).forEach((target) => {
          target[settingKey] = result.asset.id;
          if (kind === "wake_model") target.wake_word = "custom_url";
          if (kind === "wake_sound") target.wake_sound = "custom";
        });
        if (kind === "wake_model" && scope === "wake") this.alignWakeDetector();
        this._dirtyScopes.add(scopeKey);
        this._dirty = true;
        this._notice = `${label} uploaded. Save settings to publish it to satellites.`;
        this.render();
      } catch (error) {
        this._error = formatApiError(error);
        this._loading = false;
        this.render();
      }
    });
    picker.click();
  }

  async prepareRecovery() {
    const board = this.shadowRoot.querySelector("[data-recovery-board]")?.value;
    if (!board) return;
    this._recoveryBoard = board;
    const flashKind = this._recoveryFlashKind === "ota" ? "ota" : "factory";
    await this.run(async () => {
      const capability = browserUsbCapability();
      if (!capability.available) throw new Error(capability.message);
      const result = await this.api("POST", `firmware/recovery/${encodeURIComponent(board)}`, {
        flash_kind: flashKind,
      });
      if (this._recovery?.blobUrl) URL.revokeObjectURL(this._recovery.blobUrl);
      const blob = new Blob([JSON.stringify(result.manifest)], { type: "application/json" });
      this._recovery = { board, flashKind, blobUrl: URL.createObjectURL(blob) };
      const sources = [
        "https://unpkg.com/esp-web-tools@10/dist/web/install-button.js?module",
        "https://cdn.jsdelivr.net/npm/esp-web-tools@10/dist/web/install-button.js",
      ];
      let loaded = customElements.get("esp-web-install-button");
      for (const source of sources) {
        if (loaded) break;
        try {
          await import(source);
          loaded = customElements.get("esp-web-install-button");
        } catch (_error) {
          // Try the next CDN.
        }
      }
      if (!loaded) throw new Error("The browser USB installer could not be loaded.");
    }, flashKind === "ota"
      ? "Verified OTA firmware is ready for a USB update that keeps settings."
      : "Verified factory firmware is ready for browser USB recovery.");
  }
}

if (!customElements.get(PANEL_ELEMENT_NAME)) {
  customElements.define(PANEL_ELEMENT_NAME, TaterSatellitePanel);
}
