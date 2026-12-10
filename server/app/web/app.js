import { setGithubButtonVisible } from "./github-access.js";

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

const TOKEN_KEY = "versus.token";
const DEVICE_KEY = "versus.device";
const MODEL_KEY = "versus.model";
const THEME_KEY = "versus.theme";
const THEMES = new Set(["system", "light", "dark"]);

function resolveTheme(value) {
  if (value === "light" || value === "dark") return value;
  return matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

function applyTheme(value) {
  const theme = THEMES.has(value) ? value : "system";
  if (theme === "system") document.documentElement.removeAttribute("data-theme");
  else document.documentElement.dataset.theme = theme;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = resolveTheme(theme) === "light" ? "#f6f7f9" : "#0f1115";
}

applyTheme(localStorage.getItem(THEME_KEY) || "system");
matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => {
  if (!document.documentElement.dataset.theme) applyTheme("system");
});

function baseUrl() {
  const path = location.pathname;
  if (path.endsWith("/")) return new URL("./", location.origin + path);
  if (path.endsWith(".html")) return new URL("./", location.origin + path);
  return new URL(path + "/", location.origin);
}

const BASE = baseUrl();

const MODEL_LABELS = {
  "nvidia/nemotron-3-ultra-550b-a55b": "Ultra 550B",
  "nvidia/nemotron-3.5-super-vl-120b-a12b": "Super VL 120B",
  "nvidia/nemotron-3.5-bolt-e4b": "Bolt E4B",
  "poolside/laguna-xs-2.1": "Laguna XS 2.1",
  "qwen/qwen3.8-27b": "Qwen 3.8 27B (Groq)",
  "nvidia/nemotron-3.5-lightning-30b-a3b": "Lightning 30B",
  "qwen3.5:4b": "Qwen 3.5 4B",
  "qwen3.5:0.8b": "Qwen 3.5 0.8B",
};

const state = {
  token: localStorage.getItem(TOKEN_KEY) || "",
  deviceId: localStorage.getItem(DEVICE_KEY) || "",
  meta: null,
  settings: null,
  conversations: [],
  conversationQuery: "",
  messages: [],
  currentId: null,
  currentTitle: "Nowa rozmowa",
  streaming: false,
  controller: null,
  preservedPrompt: "",
  renderQueued: false,
  attachment: null,
  github: { repos: [], repo: "", path: "", entries: [], selected: null },
};

const els = {
  pairing: $("#pairing"),
  app: $("#app"),
  skip: $("#skip-link"),
  sidebar: $("#sidebar"),
  scrim: $("#scrim"),
  messages: $("#messages"),
  main: $(".main"),
  welcome: $("#welcome"),
  chatTitle: $("#chat-title"),
  model: $("#model-select"),
  statusText: $("#status-text"),
  provider: $("#provider-label"),
  welcomeProvider: $("#welcome-provider"),
  welcomeModel: $("#welcome-model"),
  conversations: $("#conversations"),
  convSearch: $("#conv-search"),
  input: $("#input"),
  form: $("#chat-form"),
  send: $("#send"),
  stop: $("#stop"),
  attach: $("#attach"),
  imageInput: $("#image-input"),
  attachment: $("#attachment"),
  attachmentPreview: $("#attachment-preview"),
  attachmentName: $("#attachment-name"),
  attachmentSize: $("#attachment-size"),
  removeAttachment: $("#remove-attachment"),
  githubButton: $("#open-github"),
  githubDialog: $("#github-dialog"),
  githubRepo: $("#github-repo"),
  githubRefresh: $("#github-refresh"),
  githubPath: $("#github-path"),
  githubUp: $("#github-up"),
  githubList: $("#github-list"),
  githubPreview: $("#github-preview"),
  githubPreviewName: $("#github-preview-name"),
  githubPreviewText: $("#github-preview-text"),
  githubInsert: $("#github-insert"),
  githubNote: $("#github-note"),
  toast: $("#toast"),
  live: $("#live-region"),
  settings: $("#settings"),
  tutorial: $("#tutorial"),
  tutorialToggle: $("#open-tutorial"),
  tutorialBadge: $("#tutorial-badge"),
  tutorialHide: $("#tutorial-hide"),
  tutorialCount: $("#tutorial-count"),
  tutorialList: $("#tutorial-steps"),
  tutorialComplete: $("#tutorial-complete"),
  tutorialClose: $("#tutorial-close"),
  tutorialReset: $("#tutorial-reset"),
  tutorialStatus: $("#tutorial-status"),
};

/* ---------- tutorial (ładowany leniwie) ---------- */

let tutorialApi = null;
let tutorialLoading = null;
const tutorialEvents = new Set();
let tutorialGithubAllowed = null;
const tutorialForceOpen = new URLSearchParams(location.search).get("samouczek") === "1";

function loadTutorial() {
  if (!tutorialLoading) {
    tutorialLoading = import("./tutorial/tutorial.js")
      .then(async (module) => {
        tutorialApi = module;
        await module.initTutorial({
          events: [...tutorialEvents],
          githubAllowed: tutorialGithubAllowed,
        });
        return module;
      })
      .catch(() => {
        tutorialLoading = null;
        return null;
      });
  }
  return tutorialLoading;
}

function tutorialComplete(id) {
  tutorialEvents.add(id);
  tutorialApi?.completeTutorial(id);
}

function tutorialSetGithubAllowed(value) {
  tutorialGithubAllowed = value;
  tutorialApi?.setGithubAllowed(value);
}

function tutorialToggle() {
  loadTutorial().then((module) => module?.toggleTutorial());
}

function initTutorialEntry() {
  if (!els.tutorialToggle || els.tutorialToggle.dataset.bound) return;
  els.tutorialToggle.dataset.bound = "1";
  els.tutorialToggle.addEventListener("click", tutorialToggle);
}

function showApp() {
  initTutorialEntry();
  els.pairing.hidden = true;
  els.app.hidden = false;
  if (els.skip) els.skip.hidden = false;
}

/* ---------- small helpers ---------- */

function toast(message, kind = "") {
  els.toast.textContent = message;
  els.toast.className = `toast show ${kind}`.trim();
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => {
    els.toast.className = "toast";
  }, 4200);
}

function announce(message) {
  // Osobny region: czytnik dostaje jedną sensowną informację, nie każdy chunk.
  if (!els.live || !message) return;
  els.live.textContent = "";
  requestAnimationFrame(() => {
    els.live.textContent = message;
  });
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    try {
      const area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.append(area);
      area.select();
      const ok = document.execCommand("copy");
      area.remove();
      return ok;
    } catch {
      return false;
    }
  }
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function safeUrl(value) {
  try {
    const url = new URL(value, location.origin);
    return ["http:", "https:", "mailto:"].includes(url.protocol) ? url.href : "";
  } catch {
    return "";
  }
}

function modelLabel(id) {
  if (!id || id === "auto") return "Auto";
  return MODEL_LABELS[id] || id.split("/").pop().replaceAll("-", " ");
}

function updateWelcomeModel() {
  if (!els.welcomeModel) return;
  const selected = els.model.value;
  els.welcomeModel.textContent =
    selected === "auto" ? "Auto — router" : modelLabel(selected);
}

function formatDuration(ms) {
  if (!Number.isFinite(ms) || ms <= 0) return "";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  if (ms < 10000) return `${(ms / 1000).toFixed(1).replace(".", ",")} s`;
  return `${Math.round(ms / 1000)} s`;
}

function shortModel(id) {
  return modelLabel(id).replace(/\s+\d+B$/, "");
}

function formatDate(epoch) {
  if (!epoch) return "";
  return new Intl.DateTimeFormat("pl", { day: "numeric", month: "short" }).format(new Date(epoch * 1000));
}

function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes <= 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** History may contain string content or an OpenAI-style parts array. */
function normalizeContent(content) {
  if (typeof content === "string") {
    const trimmed = content.trim();
    if (trimmed.startsWith("[") || trimmed.startsWith("{")) {
      try {
        const parsed = JSON.parse(trimmed);
        if (Array.isArray(parsed)) {
          return parsed
            .filter((part) => part && part.type === "text" && typeof part.text === "string")
            .map((part) => part.text)
            .join("\n");
        }
      } catch {
        // zwykły tekst zaczynający się od [ lub {
      }
    }
    return content;
  }
  if (Array.isArray(content)) {
    return content
      .filter((part) => part && part.type === "text" && typeof part.text === "string")
      .map((part) => part.text)
      .join("\n");
  }
  if (content == null) return "";
  return String(content);
}

function apiContent(message) {
  if (!message.images?.length) return message.content;
  const parts = [];
  if (message.content) parts.push({ type: "text", text: message.content });
  for (const url of message.images) {
    parts.push({ type: "image_url", image_url: { url } });
  }
  return parts;
}

function displayText(message) {
  const raw = message.displayContent ?? message.content ?? "";
  if (message.role === "user" && raw.length > 2400) {
    return `${raw.slice(0, 1600)}\n\n… [pełna treść wysłana do modelu]`;
  }
  return raw;
}

/* ---------- images ---------- */

const IMAGE_MAX_BYTES = 5 * 1024 * 1024;
const DOC_MAX_BYTES = 8 * 1024 * 1024;
const IMAGE_MAX_EDGE = 1600;
const IMAGE_TYPES = new Set(["image/png", "image/jpeg", "image/webp"]);
const DOC_EXT = new Set([".txt", ".md", ".csv", ".json", ".log", ".tsv", ".pdf", ".xlsx", ".xlsm"]);
const DOC_ICON = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="12" fill="#17211d"/><path d="M20 10h16l10 10v34H20z" fill="none" stroke="#7ef0c0" stroke-width="3"/><path d="M36 10v12h10M26 34h16M26 42h16" fill="none" stroke="#7ef0c0" stroke-width="3"/></svg>',
)}`;

function setAttachment(attachment) {
  state.attachment = attachment;
  if (!attachment) {
    els.attachment.hidden = true;
    els.attachmentPreview.removeAttribute("src");
    els.attachmentPreview.alt = "Podgląd załącznika";
    els.attachmentName.textContent = "";
    els.attachmentSize.textContent = "";
    els.imageInput.value = "";
    return;
  }
  const isDocument = attachment.kind === "document";
  els.attachmentPreview.src = isDocument ? DOC_ICON : attachment.dataUrl;
  els.attachmentPreview.alt = isDocument ? "Załączony dokument" : "Podgląd załączonego obrazu";
  els.attachmentName.textContent = attachment.name;
  els.attachmentSize.textContent = isDocument
    ? `${formatBytes(attachment.size)} · ${attachment.chars.toLocaleString("pl")} znaków`
    : `${formatBytes(attachment.size)} · gotowy do wysłania`;
  els.attachment.hidden = false;
}

function readFileAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("Nie udało się odczytać pliku."));
    reader.readAsDataURL(file);
  });
}

function loadImageElement(src) {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("To nie jest poprawny obraz."));
    image.src = src;
  });
}

async function prepareImage(file) {
  if (file.type && !IMAGE_TYPES.has(file.type)) {
    throw new Error("Dodaj PNG, JPEG albo WebP.");
  }
  if (file.size > IMAGE_MAX_BYTES) {
    throw new Error("Obraz może mieć maksymalnie 5 MB.");
  }
  const original = await readFileAsDataUrl(file);
  const image = await loadImageElement(original);
  const edge = Math.max(image.naturalWidth, image.naturalHeight);
  const scale = edge > IMAGE_MAX_EDGE ? IMAGE_MAX_EDGE / edge : 1;
  const width = Math.max(1, Math.round(image.naturalWidth * scale));
  const height = Math.max(1, Math.round(image.naturalHeight * scale));
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Przeglądarka nie może przetworzyć obrazu.");
  // Białe tło: JPEG nie ma kanału alfa, a czarne tło psułoby jasne grafiki.
  context.fillStyle = "#ffffff";
  context.fillRect(0, 0, width, height);
  context.drawImage(image, 0, 0, width, height);
  const dataUrl = canvas.toDataURL("image/jpeg", 0.86);
  if (dataUrl.length > 7_500_000) {
    throw new Error("Obraz jest zbyt duży po kompresji.");
  }
  const encoded = Math.round((dataUrl.length - dataUrl.indexOf(",") - 1) * 0.75);
  return {
    kind: "image",
    dataUrl,
    name: (file.name || "obraz").replace(/\.[^.]+$/, "") + ".jpg",
    size: encoded,
    width,
    height,
  };
}

async function uploadDocument(file) {
  if (file.size > DOC_MAX_BYTES) {
    throw new Error("Dokument może mieć maksymalnie 8 MB.");
  }
  const data = await file.arrayBuffer();
  const response = await api(`v1/extract?name=${encodeURIComponent(file.name)}`, {
    method: "POST",
    rawBody: data,
    contentType: file.type || "application/octet-stream",
  });
  const payload = await response.json();
  return {
    kind: "document",
    name: payload.name,
    size: file.size,
    text: payload.text,
    chars: payload.chars,
  };
}

async function attachFile(file) {
  if (!file) return;
  try {
    els.attach.disabled = true;
    const lower = file.name.toLowerCase();
    const suffix = lower.includes(".") ? lower.slice(lower.lastIndexOf(".")) : "";
    let attachment;
    if (IMAGE_TYPES.has(file.type) || [".png", ".jpg", ".jpeg", ".webp"].includes(suffix)) {
      attachment = await prepareImage(file);
    } else if (DOC_EXT.has(suffix)) {
      attachment = await uploadDocument(file);
    } else {
      throw new Error("Dodaj obraz (PNG/JPEG/WebP) albo dokument (TXT, MD, CSV, JSON, PDF, XLSX).");
    }
    setAttachment(attachment);
    toast(attachment.kind === "document" ? "Dokument gotowy. Możesz go wysłać." : "Obraz gotowy. Możesz go wysłać.");
  } catch (error) {
    toast(error.message, "error");
  } finally {
    els.attach.disabled = state.streaming;
    els.imageInput.value = "";
  }
}

/* ---------- markdown (safe, bez zewnętrznych bibliotek) ---------- */

function renderMarkdown(text) {
  let source = escapeHtml(text || "");
  const blocks = [];
  const inline = [];

  source = source.replace(/```([\w+#.-]*)\n?([\s\S]*?)```/g, (_, lang, code) => {
    const label = lang ? lang.slice(0, 24) : "kod";
    const cls = lang ? ` class="language-${lang}"` : "";
    blocks.push(
      `<div class="code-block"><div class="code-head">` +
        `<span class="code-lang">${label}</span>` +
        `<button type="button" class="code-copy" data-copy-code aria-label="Kopiuj kod (${label})">Kopiuj</button>` +
        `</div><pre tabindex="0" role="group" aria-label="Kod: ${label}"><code${cls}>${code.replace(/\n$/, "")}</code></pre></div>`,
    );
    return `\u0000B${blocks.length - 1}\u0000`;
  });

  source = source.replace(/`([^`\n]+)`/g, (_, code) => {
    inline.push(`<code>${code}</code>`);
    return `\u0000I${inline.length - 1}\u0000`;
  });

  source = source.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
  source = source.replace(/(^|[\s(])\*([^*\n]+)\*(?=[\s).,!?:;]|$)/g, "$1<em>$2</em>");
  source = source.replace(/\[([^\]\n]+)\]\(([^)\s]+)\)/g, (_, label, href) => {
    const url = safeUrl(href);
    return url ? `<a href="${escapeHtml(url)}" rel="noopener noreferrer" target="_blank">${label}</a>` : label;
  });

  const lines = source.split("\n");
  let html = "";
  let list = null;
  let paragraph = [];

  const flushParagraph = () => {
    if (!paragraph.length) return;
    if (paragraph.length === 1 && /^\u0000B\d+\u0000$/.test(paragraph[0])) {
      html += paragraph[0];
    } else {
      html += `<p>${paragraph.join("<br>")}</p>`;
    }
    paragraph = [];
  };
  const flushList = () => {
    if (!list) return;
    html += `</${list}>`;
    list = null;
  };

  const isTableRow = (value) => value.startsWith("|") && value.endsWith("|") && value.split("|").length >= 3;
  const isTableRule = (value) => /^\|(\s*:?-{2,}:?\s*\|)+$/.test(value);
  const tableCells = (value) => value.slice(1, -1).split("|").map((cell) => cell.trim());

  let index = 0;
  while (index < lines.length) {
    const trimmed = lines[index].trim();
    const heading = trimmed.match(/^(#{1,3})\s+(.+)$/);
    const bullet = trimmed.match(/^[-*]\s+(.+)$/);
    const numbered = trimmed.match(/^\d+[.)]\s+(.+)$/);

    if (!trimmed) {
      flushParagraph();
      flushList();
      index += 1;
      continue;
    }

    if (
      isTableRow(trimmed) &&
      index + 1 < lines.length &&
      isTableRule(lines[index + 1].trim())
    ) {
      flushParagraph();
      flushList();
      const head = tableCells(trimmed);
      index += 2;
      const rows = [];
      while (index < lines.length && isTableRow(lines[index].trim())) {
        rows.push(tableCells(lines[index].trim()));
        index += 1;
      }
      const headHtml = head.map((cell) => `<th>${cell}</th>`).join("");
      const bodyHtml = rows
        .map((row) => `<tr>${row.map((cell) => `<td>${cell}</td>`).join("")}</tr>`)
        .join("");
      html += `<div class="table-wrap"><table><thead><tr>${headHtml}</tr></thead><tbody>${bodyHtml}</tbody></table></div>`;
      continue;
    }

    if (heading) {
      flushParagraph();
      flushList();
      const level = Math.min(3, heading[1].length);
      html += `<h${level}>${heading[2]}</h${level}>`;
      index += 1;
      continue;
    }
    if (bullet || numbered) {
      flushParagraph();
      const kind = bullet ? "ul" : "ol";
      if (list !== kind) {
        flushList();
        list = kind;
        html += `<${kind}>`;
      }
      html += `<li>${(bullet || numbered)[1]}</li>`;
      index += 1;
      continue;
    }
    if (list) {
      // dalsza linia tego samego punktu
      html = html.replace(/<\/li>$/, `<br>${trimmed}</li>`);
      index += 1;
      continue;
    }
    paragraph.push(trimmed);
    index += 1;
  }
  flushParagraph();
  flushList();

  html = html
    .replace(/\u0000B(\d+)\u0000/g, (_, index) => blocks[Number(index)])
    .replace(/\u0000I(\d+)\u0000/g, (_, index) => inline[Number(index)]);
  return html || "<p></p>";
}

/* ---------- API ---------- */

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  let body;
  if (options.rawBody !== undefined) {
    headers["Content-Type"] = options.contentType || "application/octet-stream";
    body = options.rawBody;
  } else if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }
  const response = await fetch(new URL(path, BASE), {
    method: options.method || "GET",
    headers,
    body,
    signal: options.signal,
    cache: "no-store",
  }).catch((error) => {
    if (error.name === "AbortError") throw error;
    throw new Error("Brak połączenia z serwerem. Sprawdź sieć i adres.");
  });
  if (response.status === 401) {
    const error = new Error("Sesja wygasła. Połącz urządzenie ponownie.");
    error.status = 401;
    error.code = "expired";
    signOut(true);
    throw error;
  }
  if (!response.ok) {
    let message = `Błąd ${response.status}`;
    let code = "";
    try {
      const data = await response.json();
      message = data.error || data.detail || message;
      code = data.code || "";
    } catch {
      // odpowiedź nie jest JSON-em
    }
    const error = new Error(message);
    error.status = response.status;
    error.code = code;
    error.retryAfter = response.headers.get("Retry-After");
    throw error;
  }
  return response;
}

/* ---------- pairing / session ---------- */

function showPairing() {
  els.pairing.hidden = false;
  els.app.hidden = true;
  // Na ekranie parowania nie ma czatu, więc link pomijania prowadziłby do ukrytego pola.
  if (els.skip) els.skip.hidden = true;
  els.pairing.querySelector("input")?.focus();
}

async function signOut(expired = false) {
  if (state.token && !expired) {
    try {
      await api("v1/devices/me", { method: "DELETE" });
    } catch {
      // token mógł już wygasnąć
    }
  }
  if (expired) {
    const lastUser = [...state.messages].reverse().find((message) => message.role === "user");
    const pending = (lastUser?.retryText || els.input.value || "").trim();
    if (pending) state.preservedPrompt = pending;
  }
  state.token = "";
  state.deviceId = "";
  state.meta = null;
  state.settings = null;
  state.conversations = [];
  state.messages = [];
  state.currentId = null;
  setAttachment(null);
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(DEVICE_KEY);
  showPairing();
  if (expired) {
    const box = $("#pair-error");
    if (box) {
      box.hidden = false;
      box.textContent = state.preservedPrompt
        ? "Sesja wygasła. Połącz urządzenie ponownie. Wpisana wiadomość została zachowana."
        : "Sesja wygasła. Połącz urządzenie ponownie.";
    }
    toast("Token wygasł. Połącz urządzenie ponownie.", "error");
  }
}

async function useToken(token, deviceId = "") {
  state.token = token.trim();
  state.deviceId = deviceId;
  localStorage.setItem(TOKEN_KEY, state.token);
  if (deviceId) localStorage.setItem(DEVICE_KEY, deviceId);
  await bootstrap();
}

async function bootstrap() {
  if (tutorialForceOpen) await loadTutorial();
  showApp();
  if (tutorialForceOpen) tutorialApi?.openTutorial();
  newChat();
  setConnection("loading", "Łączenie…");
  // Lista rozmów startuje równolegle z metadanymi: jest potrzebna wcześniej
  // niż wynik /ready, a jej błąd obsługuje ten sam catch.
  const conversationsPromise = loadConversations();
  conversationsPromise.catch(() => {});
  try {
    const [metaResponse, settingsResponse, readyResponse] = await Promise.all([
      api("v1/meta"),
      api("v1/settings"),
      fetch(new URL("ready", BASE), { cache: "no-store" }),
    ]);
    state.meta = await metaResponse.json();
    state.settings = await settingsResponse.json();
    const ready = await readyResponse.json();
    applyReady(ready);
    buildModelOptions();
    await conversationsPromise;
    await refreshGithubAccess();
    const pairError = $("#pair-error");
    if (pairError) pairError.hidden = true;
    if (state.preservedPrompt) {
      els.input.value = state.preservedPrompt;
      state.preservedPrompt = "";
      resizeInput();
      announce("Wpisana wiadomość została przywrócona.");
    }
    if (!state.token) showPairing();
  } catch (error) {
    setConnection("error", error.status === 429 ? "Limit zapytań" : "Brak połączenia");
    if (!state.token || error.status === 401) {
      showPairing();
      const box = $("#pair-error");
      box.hidden = false;
      box.textContent = error.message;
      return;
    }
    // Token jest ważny, ale odświeżenie danych nie wyszło. Nie wyrzucaj z aplikacji.
    showApp();
    toast(error.message || "Nie udało się odświeżyć danych.", "error");
  }
}

function applyReady(ready) {
  if (ready.status === "ok" && ready.configured !== false) {
    setConnection("ok", "Online");
  } else {
    setConnection("error", "Klucz API nieaktywny");
  }
  const names = { nvidia: "NVIDIA NIM", ollama: "Ollama (lokalnie)" };
  const providerName = names[ready.provider] || ready.provider;
  if (els.provider) {
    els.provider.textContent = `${providerName} · ${shortModel(ready.models?.main || state.meta?.models?.main)}`;
  }
  if (els.welcomeProvider) els.welcomeProvider.textContent = providerName;
}

function setConnection(kind, text) {
  els.statusText.dataset.state = kind;
  els.statusText.parentElement.dataset.state = kind;
  els.statusText.textContent = text;
}

/* ---------- models ---------- */

function buildModelOptions() {
  const models = state.meta?.models || {};
  const seen = new Set();
  const options = [{ value: "auto", label: "Automatyczny dobór" }];

  const add = (value, label) => {
    if (!value || seen.has(value)) return;
    seen.add(value);
    options.push({ value, label });
  };

  add(models.main, modelLabel(models.main));
  add(models.vision, modelLabel(models.vision));
  add(models.alt, modelLabel(models.alt));
  add(models.router, modelLabel(models.router));
  if (models.code) add(models.code, modelLabel(models.code));
  if (models.groq) add(models.groq, modelLabel(models.groq));

  els.model.innerHTML = "";
  for (const option of options) {
    const node = document.createElement("option");
    node.value = option.value;
    node.textContent = option.label;
    els.model.append(node);
  }
  const saved = localStorage.getItem(MODEL_KEY);
  els.model.value = options.some((o) => o.value === saved) ? saved : "auto";
  els.model.onchange = () => {
    localStorage.setItem(MODEL_KEY, els.model.value);
    updateWelcomeModel();
    if (
      state.messages.some(
        (message) =>
          message.role === "assistant" && message.content && !message.pending && !message.error,
      )
    ) {
      tutorialComplete("answer-source");
    }
  };
  updateWelcomeModel();

  const supportsThinking = (state.meta?.thinking_models || []).length > 0;
  $("#setting-thinking").disabled = !supportsThinking;
  $("#thinking-note").hidden = supportsThinking;

  $("#meta-provider").textContent = state.meta?.provider || "—";
  $("#meta-router").textContent = models.router || "—";
  $("#meta-main").textContent = models.main || "—";
  $("#meta-vision").textContent = models.vision || "—";
  $("#meta-code").textContent = models.code || "—";
}

/* ---------- conversations ---------- */

async function loadConversations() {
  const response = await api("v1/conversations");
  const data = await response.json();
  state.conversations = data.data || [];
  renderConversations();
}

function renderConversations() {
  els.conversations.innerHTML = "";
  const query = state.conversationQuery.trim().toLowerCase();
  const conversations = query
    ? state.conversations.filter((conversation) => (conversation.title || "").toLowerCase().includes(query))
    : state.conversations;
  if (!conversations.length) {
    const empty = document.createElement("p");
    empty.className = "empty-conv";
    empty.textContent = query ? "Brak wyników." : "Historia pojawi się po pierwszej rozmowie.";
    els.conversations.append(empty);
    return;
  }
  for (const conversation of conversations) {
    const row = document.createElement("div");
    row.className = "conv-item";

    const open = document.createElement("button");
    open.className = "conv";
    open.type = "button";
    open.setAttribute("aria-current", String(conversation.id === state.currentId));
    open.dataset.id = conversation.id;
    open.title = conversation.title || "Rozmowa";

    const title = document.createElement("span");
    title.className = "conv-title";
    title.textContent = conversation.title || "Rozmowa";

    const remove = document.createElement("button");
    remove.className = "conv-del";
    remove.type = "button";
    remove.dataset.delete = conversation.id;
    remove.setAttribute("aria-label", `Usuń rozmowę: ${conversation.title || ""}`);
    remove.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M9 7V5h6v2M7 7l1 13h8l1-13"/></svg>';

    const rename = document.createElement("button");
    rename.className = "conv-del conv-rename";
    rename.type = "button";
    rename.setAttribute("aria-label", `Zmień nazwę rozmowy: ${conversation.title || ""}`);
    rename.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20h4l11-11-4-4L4 16v4zM13 7l4 4"/></svg>';

    open.append(title);
    open.addEventListener("click", () => openConversation(conversation.id));
    rename.addEventListener("click", () => renameConversation(conversation.id, conversation.title || ""));
    remove.addEventListener("click", async () => {
      await deleteConversation(conversation.id);
    });
    row.append(open, rename, remove);
    els.conversations.append(row);
  }
}

async function deleteConversation(id) {
  if (!confirm("Usunąć tę rozmowę?")) return;
  try {
    await api(`v1/conversations/${encodeURIComponent(id)}`, { method: "DELETE" });
    if (state.currentId === id) newChat();
    await loadConversations();
    toast("Rozmowa usunięta.");
  } catch (error) {
    toast(error.message, "error");
  }
}

async function renameConversation(id, currentTitle) {
  const title = prompt("Nowa nazwa rozmowy:", currentTitle || "");
  if (title === null) return;
  const clean = title.trim();
  if (!clean || clean === currentTitle) return;
  try {
    const response = await api(`v1/conversations/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: { title: clean },
    });
    const payload = await response.json();
    if (state.currentId === id) {
      state.currentTitle = payload.title;
      els.chatTitle.textContent = payload.title;
    }
    await loadConversations();
    toast("Nazwa zmieniona.");
  } catch (error) {
    toast(error.message, "error");
  }
}

async function openConversation(id) {
  if (state.streaming) stopStreaming();
  if (!id) {
    newChat();
    return;
  }
  try {
    const response = await api(`v1/conversations/${encodeURIComponent(id)}`);
    const conversation = await response.json();
    state.currentId = conversation.id;
    state.currentTitle = conversation.title || "Rozmowa";
    state.messages = (conversation.messages || []).map((message) => ({
      role: message.role,
      content: normalizeContent(message.content),
      images: [],
      model: message.model || null,
    }));
    els.chatTitle.textContent = state.currentTitle;
    renderThread();
    renderConversations();
    closeSidebar();
  } catch (error) {
    toast(error.message, "error");
  }
}

function newChat() {
  if (state.streaming) stopStreaming();
  state.currentId = null;
  state.currentTitle = "Nowa rozmowa";
  state.messages = [];
  els.chatTitle.textContent = state.currentTitle;
  els.messages.innerHTML = "";
  els.messages.append(els.welcome);
  els.welcome.hidden = false;
  els.main.classList.add("is-empty");
  setAttachment(null);
  renderConversations();
  closeSidebar();
  els.input.focus();
}

async function exportConversation() {
  if (!state.messages.length) {
    toast("Brak wiadomości do eksportu.", "error");
    return;
  }
  const lines = [`# ${state.currentTitle}`, ""];
  for (const message of state.messages) {
    if (message.pending || message.error) continue;
    lines.push(`## ${message.role === "user" ? "Ty" : "Versus"}${message.model ? ` (${modelLabel(message.model)})` : ""}`);
    lines.push(displayText(message));
    if (message.images?.length) lines.push("_[załączony obraz]_");
    lines.push("");
  }
  const markdown = lines.join("\n");
  if (navigator.userAgent.includes("Versus/")) {
    const copied = await copyText(markdown);
    toast(copied ? "Rozmowa skopiowana jako Markdown." : "Nie udało się skopiować.", copied ? "" : "error");
    return;
  }
  const slug = (state.currentTitle || "rozmowa")
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 48) || "rozmowa";
  const blob = new Blob([markdown], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${slug}.md`;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast("Eksport .md gotowy.");
}

/* ---------- messages ---------- */

function hideWelcome() {
  if (els.welcome.parentElement === els.messages) els.welcome.hidden = true;
  els.main.classList.remove("is-empty");
}

function renderThread() {
  els.messages.innerHTML = "";
  hideWelcome();
  if (!state.messages.length) {
    els.messages.append(els.welcome);
    els.welcome.hidden = false;
    els.main.classList.add("is-empty");
    return;
  }
  const thread = document.createElement("div");
  thread.className = "thread";
  for (const message of state.messages) {
    thread.append(messageElement(message));
  }
  els.messages.append(thread);
  scrollToBottom();
}

function metaChip(className, text, title) {
  const chip = document.createElement("span");
  chip.className = className;
  chip.textContent = text;
  if (title) chip.title = title;
  return chip;
}

function errorBox(message) {
  const box = document.createElement("div");
  box.className = "msg-error-box";
  box.setAttribute("role", "alert");

  const title = document.createElement("strong");
  title.textContent = message.errorTitle || "Brak odpowiedzi";
  const detail = document.createElement("p");
  detail.textContent = message.content || "Nie udało się uzyskać odpowiedzi.";
  box.append(title, detail);

  if (message.errorHint) {
    const hint = document.createElement("p");
    hint.className = "msg-error-hint";
    hint.textContent = message.errorHint;
    box.append(hint);
  }

  if (message.retryable) {
    const actions = document.createElement("div");
    actions.className = "msg-error-actions";
    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "msg-retry";
    retry.setAttribute("aria-label", "Ponów odpowiedź");
    retry.innerHTML =
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11a8 8 0 10-2.3 5.7M20 4v7h-7"/></svg> Ponów';
    retry.addEventListener("click", () => retryLastResponse());
    actions.append(retry);
    box.append(actions);
  }
  return box;
}

function messageElement(message) {
  const article = document.createElement("article");
  article.className = `msg ${message.role}`;
  article.dataset.role = message.role;

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.setAttribute("aria-hidden", "true");
  avatar.textContent = message.role === "user" ? "Ty" : "V";

  const body = document.createElement("div");
  body.className = "msg-body";

  const meta = document.createElement("div");
  meta.className = "msg-meta";
  const author = document.createElement("strong");
  author.textContent = message.role === "user" ? "Ty" : "Versus";
  meta.append(author);
  if (message.model) {
    meta.append(metaChip("msg-model", modelLabel(message.model), message.model));
  }
  if (message.route) {
    meta.append(metaChip("msg-route", `router: ${message.route}`, "Trasa wybrana przez router"));
  }
  if (message.usage?.total_tokens) {
    const usage = message.usage;
    meta.append(
      metaChip(
        "msg-stat",
        `${usage.total_tokens.toLocaleString("pl")} tok.`,
        `Prompt: ${usage.prompt_tokens || 0}, odpowiedź: ${usage.completion_tokens || 0}`,
      ),
    );
  }
  if (message.durationMs) {
    meta.append(metaChip("msg-stat", formatDuration(message.durationMs), "Czas odpowiedzi"));
  }
  if (message.pending) {
    meta.append(metaChip("msg-stat", "strumień", "Odpowiedź jest generowana"));
  }

  const gallery = document.createElement("div");
  gallery.className = "msg-images";
  for (const url of message.images || []) {
    const image = document.createElement("img");
    image.src = url;
    image.alt = "Załączony obraz";
    image.width = 320;
    image.height = 220;
    image.loading = "lazy";
    gallery.append(image);
  }

  const text = document.createElement("div");
  text.className = "msg-text";
  if (message.error) {
    text.append(errorBox(message));
  } else if (message.content) {
    text.innerHTML = renderMarkdown(displayText(message));
  } else if (message.pending) {
    text.innerHTML = '<span class="typing" role="status" aria-label="Model pisze">Pisze…</span>';
  } else if (!gallery.childElementCount) {
    text.innerHTML = '<span class="typing" role="status">Pisze…</span>';
  }

  body.append(meta);
  if (gallery.childElementCount) body.append(gallery);
  body.append(text);

  if (message.role === "assistant" && message.content && !message.pending && !message.error) {
    const actions = document.createElement("div");
    actions.className = "msg-actions";
    const copy = document.createElement("button");
    copy.type = "button";
    copy.className = "msg-action";
    copy.setAttribute("aria-label", "Kopiuj odpowiedź");
    copy.innerHTML =
      '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5h10"/></svg> Kopiuj';
    copy.addEventListener("click", async () => {
      const ok = await copyText(message.content);
      toast(ok ? "Skopiowane." : "Nie udało się skopiować.", ok ? "" : "error");
    });
    actions.append(copy);
    body.append(actions);
  }

  article.append(avatar, body);
  return article;
}

function appendMessage(message) {
  hideWelcome();
  let thread = els.messages.querySelector(".thread");
  if (!thread) {
    els.messages.innerHTML = "";
    thread = document.createElement("div");
    thread.className = "thread";
    els.messages.append(thread);
  }
  if (!state.messages.length) thread.innerHTML = "";
  const node = messageElement(message);
  thread.append(node);
  scrollToBottom();
  return { node, text: node.querySelector(".msg-text") };
}

function scrollToBottom(force = false) {
  if (!state.messages.length) return;
  const distance = els.messages.scrollHeight - els.messages.scrollTop - els.messages.clientHeight;
  if (force || distance < 220) {
    els.messages.scrollTop = els.messages.scrollHeight;
    if (force) {
      // content-visibility szacuje wysokość offscreen; po dociągnięciu layoutu
      // kolejne ustawienia trafiają w rzeczywisty koniec historii.
      const target = () => {
        els.messages.scrollTop = els.messages.scrollHeight;
      };
      requestAnimationFrame(target);
      setTimeout(target, 100);
    }
  }
}

function updateStreamingNode(ref, content, pending = true) {
  if (!ref?.text) return;
  ref.text.innerHTML = renderMarkdown(content || "");
  if (pending) {
    const cursor = document.createElement("span");
    cursor.className = "cursor";
    ref.text.append(cursor);
  }
  scrollToBottom();
}

/* ---------- streaming ---------- */

function setStreaming(value) {
  state.streaming = value;
  els.send.disabled = value;
  els.stop.hidden = !value;
  els.input.disabled = value;
  els.attach.disabled = value;
  els.removeAttachment.disabled = value;
  els.messages.setAttribute("aria-busy", value ? "true" : "false");
  if (value) els.stop.focus();
  else els.input.focus();
}

function stopStreaming() {
  if (state.controller) state.controller.abort();
  state.controller = null;
  const last = state.messages[state.messages.length - 1];
  if (last?.pending) last.pending = false;
  // Reszta (treść częściowa albo „Zatrzymano”) jest w obsłudze AbortError
  // w streamReply — tutaj nie tworzymy karty błędu.
  setStreaming(false);
  announce("Zatrzymano generowanie.");
}

function parseSseBlock(raw) {
  const lines = raw.split("\n");
  const data = lines.filter((line) => line.startsWith("data:")).map((line) => line.slice(5).trimStart());
  if (!data.length) return null;
  return data.join("\n");
}

function titleFromPrompt(text, fallback) {
  const raw = (text || "").trim();
  if (!raw) return fallback;
  let source = raw;
  if (raw.includes("```")) {
    const parts = raw.split("```");
    const tail = parts.length % 2 === 1 ? parts[parts.length - 1].trim() : "";
    source = tail || parts.filter((_, index) => index % 2 === 0).join(" ");
  }
  const clean = source.replace(/^#{1,6}\s*/gm, "").replace(/\s+/g, " ").trim();
  return clean.slice(0, 70) || fallback;
}

async function sendMessage(text) {
  if (state.streaming) return;
  const prompt = (text ?? els.input.value).trim();
  const attachment = state.attachment;
  if (!prompt && !attachment) return;

  els.input.value = "";
  resizeInput();
  hideWelcome();

  let content = prompt || "Co jest na obrazie?";
  let displayContent = content;
  if (attachment?.kind === "document") {
    content = `Dokument "${attachment.name}":\n\n${attachment.text}\n\n---\n${prompt || "Streść ten dokument."}`;
    displayContent = `Dokument: ${attachment.name}\n${prompt || "Streść ten dokument."}`;
  }
  const user = {
    role: "user",
    content,
    displayContent,
    images: attachment?.kind === "image" ? [attachment.dataUrl] : [],
    retryText: prompt,
  };
  state.messages.push(user);
  appendMessage(user);
  tutorialComplete("ask-first");
  setAttachment(null);
  scrollToBottom(true);
  await streamReply();
}

function currentModel() {
  return els.model.value === "auto" ? state.meta?.models?.main : els.model.value;
}

function errorCopy(error) {
  const status = error.status;
  if (status === 429) {
    const retry = Number(error.retryAfter);
    return {
      title: "Limit zapytań",
      hint:
        Number.isFinite(retry) && retry > 0
          ? `Serwer prosi o ponowienie za ${retry} s. Treść wiadomości została w polu.`
          : "Odczekaj chwilę i ponów. Treść wiadomości została w polu.",
      retryable: true,
    };
  }
  if (status === 401) {
    return { title: "Sesja wygasła", hint: "Połącz urządzenie ponownie.", retryable: false };
  }
  if (status === 504 || error.code === "timeout") {
    return {
      title: "Przekroczono czas oczekiwania",
      hint: "Model nie odpowiedział na czas. Treść wiadomości została w polu.",
      retryable: true,
    };
  }
  if (!status) {
    return {
      title: "Brak połączenia",
      hint: "Sprawdź sieć i adres serwera. Treść wiadomości została w polu.",
      retryable: true,
    };
  }
  if (status >= 500) {
    return { title: "Model jest chwilowo niedostępny", hint: "Ponów za chwilę.", retryable: true };
  }
  return { title: "Nie udało się uzyskać odpowiedzi", hint: "", retryable: true };
}

function restorePrompt() {
  if (els.input.value.trim()) return;
  const lastUser = [...state.messages].reverse().find((message) => message.role === "user");
  if (!lastUser?.retryText) return;
  els.input.value = lastUser.retryText;
  resizeInput();
}

async function streamReply() {
  if (state.streaming) return;
  const lastUser = [...state.messages].reverse().find((message) => message.role === "user");
  const titleSeed = titleFromPrompt(lastUser?.retryText || lastUser?.displayContent || "", "Nowa rozmowa");
  const assistant = { role: "assistant", content: "", model: currentModel(), pending: true };
  state.messages.push(assistant);
  const ref = appendMessage(assistant);

  state.controller = new AbortController();
  setStreaming(true);
  announce("Generowanie odpowiedzi.");
  const started = performance.now();
  let streamed = "";
  let usage = null;
  let completed = false;
  let pendingRender = false;
  let route = "";

  const schedule = () => {
    if (pendingRender) return;
    pendingRender = true;
    requestAnimationFrame(() => {
      pendingRender = false;
      updateStreamingNode(ref, streamed, true);
    });
  };

  try {
    const payload = {
      model: els.model.value,
      stream: true,
      save: true,
      messages: state.messages
        .filter((m) => !m.error && !m.pending && (m.content || m.images?.length))
        .map((m) => ({ role: m.role, content: apiContent(m) })),
    };
    if (state.currentId) payload.conversation_id = state.currentId;

    const response = await api("v1/chat/completions", {
      method: "POST",
      body: payload,
      signal: state.controller.signal,
    });

    const conversation = response.headers.get("X-Versus-Conversation");
    if (conversation && conversation !== state.currentId) {
      state.currentId = conversation;
      renderConversations();
    }
    const usedModel = response.headers.get("X-Versus-Model");
    if (usedModel) {
      assistant.model = usedModel;
      const badge = ref.node.querySelector(".msg-model");
      if (badge) badge.textContent = modelLabel(usedModel);
    }
    route = response.headers.get("X-Versus-Route") || "";
    if (route) {
      assistant.route = route;
      const chip = metaChip("msg-route", `router: ${route}`, "Trasa wybrana przez router");
      ref.node.querySelector(".msg-meta")?.append(chip);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true }).replaceAll("\r\n", "\n");
      let boundary;
      while ((boundary = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const data = parseSseBlock(block);
        if (!data) continue;
        if (data === "[DONE]") {
          completed = true;
          continue;
        }
        let event;
        try {
          event = JSON.parse(data);
        } catch {
          continue;
        }
        if (event.error) throw new Error(event.error);
        if (event.usage && typeof event.usage.total_tokens === "number") usage = event.usage;
        const delta = event.choices?.[0]?.delta?.content;
        if (typeof delta === "string" && delta) {
          streamed += delta;
          schedule();
        }
      }
    }

    if (!completed) {
      assistant.pending = false;
      assistant.error = true;
      assistant.errorTitle = "Odpowiedź przerwana";
      assistant.errorHint = "Połączenie przerwane w trakcie odpowiedzi. Możesz ponowić.";
      assistant.retryable = true;
      assistant.content = streamed
        ? `${streamed}\n\n[odpowiedź przerwana]`
        : "Połączenie przerwane przed pierwszą treścią.";
      assistant.durationMs = performance.now() - started;
      ref.node.replaceWith(messageElement(assistant));
      restorePrompt();
      setStreaming(false);
      state.controller = null;
      toast("Odpowiedź przerwana", "error");
      announce("Odpowiedź przerwana. Możesz ponowić.");
      return;
    }

    if (!streamed) {
      assistant.pending = false;
      assistant.error = true;
      assistant.errorTitle = "Model nie zwrócił treści";
      assistant.errorHint = "Ponów pytanie albo wybierz inny model.";
      assistant.retryable = true;
      assistant.content = "Odpowiedź była pusta.";
      assistant.durationMs = performance.now() - started;
      ref.node.replaceWith(messageElement(assistant));
      restorePrompt();
      setStreaming(false);
      state.controller = null;
      announce("Model nie zwrócił treści. Spróbuj ponownie.");
      return;
    }

    assistant.content = streamed;
    assistant.pending = false;
    assistant.durationMs = performance.now() - started;
    if (usage) assistant.usage = usage;
    updateStreamingNode(ref, streamed, false);
    // Ostatnia aktualizacja z markdownem i akcjami.
    const lastNode = messageElement(assistant);
    ref.node.replaceWith(lastNode);
    setStreaming(false);
    state.controller = null;
    scrollToBottom(true);
    announce(streamed);
    await loadConversations();
    if (!state.currentTitle || state.currentTitle === "Nowa rozmowa") {
      state.currentTitle = titleSeed.slice(0, 70);
      els.chatTitle.textContent = state.currentTitle;
    }
  } catch (error) {
    assistant.pending = false;
    assistant.durationMs = performance.now() - started;
    if (error.name === "AbortError") {
      if (!streamed) {
        assistant.error = true;
        assistant.errorTitle = "Zatrzymano";
        assistant.errorHint = "Możesz wysłać pytanie ponownie.";
        assistant.retryable = true;
        assistant.content = "Generowanie przerwane przed pierwszą treścią.";
      } else {
        assistant.content = streamed;
      }
    } else {
      const copy = errorCopy(error);
      assistant.error = true;
      assistant.errorTitle = copy.title;
      assistant.errorHint = copy.hint;
      assistant.retryable = copy.retryable;
      assistant.content = error.message || "Nie udało się połączyć z modelem.";
      toast(assistant.errorTitle, "error");
      restorePrompt();
      announce(`${assistant.errorTitle}. ${assistant.errorHint}`);
    }
    ref.node.replaceWith(messageElement(assistant));
    setStreaming(false);
    state.controller = null;
  }
}

function retryLastResponse() {
  if (state.streaming) return;
  let index = -1;
  for (let i = state.messages.length - 1; i >= 0; i -= 1) {
    if (state.messages[i].error) {
      index = i;
      break;
    }
  }
  if (index < 0) return;
  const lastUser = [...state.messages].reverse().find((message) => message.role === "user");
  if (lastUser?.retryText && els.input.value.trim() === lastUser.retryText.trim()) {
    els.input.value = "";
    resizeInput();
  }
  state.messages.splice(index, 1);
  renderThread();
  streamReply();
}

/* ---------- composer ---------- */

function resizeInput() {
  els.input.style.height = "auto";
  els.input.style.height = `${Math.min(els.input.scrollHeight, 190)}px`;
}

els.input.addEventListener("input", resizeInput);
els.input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    els.form.requestSubmit();
  }
});
els.input.addEventListener("paste", (event) => {
  const item = [...(event.clipboardData?.items || [])].find((entry) => entry.type.startsWith("image/"));
  if (!item) return;
  event.preventDefault();
  attachFile(item.getAsFile());
});
els.attach.addEventListener("click", () => els.imageInput.click());
els.imageInput.addEventListener("change", () => attachFile(els.imageInput.files?.[0]));
els.removeAttachment.addEventListener("click", () => setAttachment(null));
els.form.addEventListener("dragover", (event) => {
  if (event.dataTransfer?.types?.includes("Files")) event.preventDefault();
});
els.form.addEventListener("drop", (event) => {
  const file = event.dataTransfer?.files?.[0];
  if (!file) return;
  event.preventDefault();
  attachFile(file);
});

els.form.addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage();
});

els.stop.addEventListener("click", stopStreaming);

els.messages.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy-code]");
  if (!button) return;
  const block = button.closest(".code-block");
  const code = block?.querySelector("code");
  if (!code) return;
  const ok = await copyText(code.textContent || "");
  if (!ok) {
    toast("Nie udało się skopiować.", "error");
    return;
  }
  button.dataset.copied = "true";
  button.textContent = "Skopiowano";
  clearTimeout(button.copyTimer);
  button.copyTimer = setTimeout(() => {
    button.dataset.copied = "false";
    button.textContent = "Kopiuj";
  }, 1800);
});

// Klawiatura ekranowa: trzymaj composer nad nią i nie przewijaj w bok.
function syncViewport() {
  const viewport = window.visualViewport;
  if (!viewport || window.innerWidth > 760) {
    document.documentElement.style.removeProperty("--vvh");
    return;
  }
  const hidden = window.innerHeight - viewport.height;
  if (hidden > 120) {
    document.documentElement.style.setProperty("--vvh", `${Math.round(viewport.height)}px`);
  } else {
    document.documentElement.style.removeProperty("--vvh");
  }
}
if (window.visualViewport) {
  window.visualViewport.addEventListener("resize", syncViewport);
  window.visualViewport.addEventListener("scroll", syncViewport);
  syncViewport();
}
els.input.addEventListener("focus", () => {
  if (!state.messages.length) return;
  setTimeout(() => scrollToBottom(true), 260);
});

$$("[data-prompt]").forEach((button) => {
  button.addEventListener("click", () => {
    els.input.value = button.dataset.prompt || "";
    resizeInput();
    els.input.focus();
    els.form.requestSubmit();
  });
});

/* ---------- GitHub browser ---------- */

async function refreshGithubAccess() {
  // Bez tokenu nie ma po co pytać; przy 403 po prostu chowamy wejście.
  if (!state.token) {
    setGithubButtonVisible(els.githubButton, null);
    tutorialSetGithubAllowed(false);
    return;
  }
  try {
    const response = await api("v1/github/status");
    const allowed = setGithubButtonVisible(els.githubButton, await response.json());
    tutorialSetGithubAllowed(allowed);
  } catch {
    setGithubButtonVisible(els.githubButton, null);
    tutorialSetGithubAllowed(false);
  }
}

function githubRepoParts() {
  const [owner, repo] = (state.github.repo || "").split("/");
  return owner && repo ? { owner, repo } : null;
}

async function openGithub() {
  if (!els.githubButton || els.githubButton.hidden) return;
  els.githubDialog.showModal();
  if (!state.github.repos.length) {
    await loadGithubRepos();
  } else {
    renderGithubTree();
  }
}

async function loadGithubRepos() {
  els.githubList.innerHTML = '<p class="github-empty">Ładowanie repozytoriów…</p>';
  try {
    const [statusResponse, reposResponse] = await Promise.all([
      api("v1/github/status"),
      api("v1/github/repos?limit=50"),
    ]);
    const status = await statusResponse.json();
    const data = await reposResponse.json();
    state.github.repos = data.data || [];
    els.githubNote.textContent = status.authenticated
      ? `Tryb tokena GitHub (${status.user}). Odczyt plików i katalogów; bez zapisu.`
      : `Tryb publiczny (${status.user}). Prywatne repozytoria wymagają GITHUB_TOKEN.`;
    els.githubRepo.innerHTML = "";
    for (const repo of state.github.repos) {
      const option = document.createElement("option");
      option.value = repo.full_name;
      option.textContent = `${repo.full_name}${repo.private ? " · private" : ""}`;
      els.githubRepo.append(option);
    }
    if (!state.github.repos.length) {
      els.githubList.innerHTML = '<p class="github-empty">Brak repozytoriów do wyświetlenia.</p>';
      return;
    }
    const saved = localStorage.getItem("versus.github.repo");
    state.github.repo = state.github.repos.some((repo) => repo.full_name === saved)
      ? saved
      : state.github.repos[0].full_name;
    els.githubRepo.value = state.github.repo;
    state.github.path = "";
    await loadGithubTree("");
  } catch (error) {
    if (error.status === 403) {
      els.githubList.innerHTML =
        '<p class="github-empty">Repozytoria są dostępne tylko dla właściciela. Ten telefon nie ma zakresu repos.</p>';
      els.githubNote.textContent = "Brak zakresu repos — to nie błąd aplikacji.";
      return;
    }
    els.githubList.innerHTML = `<p class="github-empty">${escapeHtml(error.message)}</p>`;
    els.githubNote.textContent = "Nie udało się pobrać listy repozytoriów.";
  }
}

async function loadGithubTree(path) {
  const parts = githubRepoParts();
  if (!parts) return;
  state.github.path = path;
  state.github.selected = null;
  els.githubPreview.hidden = true;
  els.githubPath.textContent = `/${path}`;
  els.githubList.innerHTML = '<p class="github-empty">Ładowanie…</p>';
  try {
    const response = await api(
      `v1/github/repos/${encodeURIComponent(parts.owner)}/${encodeURIComponent(parts.repo)}/tree?path=${encodeURIComponent(path)}`,
    );
    const data = await response.json();
    state.github.entries = data.entries || [];
    renderGithubTree();
    tutorialComplete("open-repo");
  } catch (error) {
    els.githubList.innerHTML = `<p class="github-empty">${escapeHtml(error.message)}</p>`;
  }
}

function renderGithubTree() {
  els.githubPath.textContent = `/${state.github.path}`;
  els.githubUp.disabled = !state.github.path;
  els.githubList.innerHTML = "";
  if (!state.github.entries.length) {
    els.githubList.innerHTML = '<p class="github-empty">Katalog jest pusty.</p>';
    return;
  }
  for (const entry of state.github.entries) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "github-entry";
    button.dataset.type = entry.type === "dir" ? "dir" : "file";
    const kind = document.createElement("span");
    kind.className = "github-kind";
    kind.textContent = entry.type === "dir" ? "DIR" : "FILE";
    const name = document.createElement("span");
    name.className = "github-entry-name";
    name.textContent = entry.name || entry.path;
    const size = document.createElement("span");
    size.className = "github-entry-size";
    size.textContent = entry.type === "file" && entry.size ? formatBytes(entry.size) : "";
    button.append(kind, name, size);
    button.addEventListener("click", () => {
      if (entry.type === "dir") {
        loadGithubTree(entry.path);
      } else {
        loadGithubFile(entry.path);
      }
    });
    els.githubList.append(button);
  }
}

async function loadGithubFile(path) {
  const parts = githubRepoParts();
  if (!parts) return;
  els.githubPreview.hidden = false;
  els.githubPreviewName.textContent = path;
  els.githubPreviewText.textContent = "Ładowanie…";
  try {
    const response = await api(
      `v1/github/repos/${encodeURIComponent(parts.owner)}/${encodeURIComponent(parts.repo)}/file?path=${encodeURIComponent(path)}`,
    );
    const data = await response.json();
    state.github.selected = data;
    els.githubPreviewName.textContent = `${data.path}${data.truncated ? " · skrócono" : ""}`;
    els.githubPreviewText.textContent = data.text || "(pusty plik)";
  } catch (error) {
    state.github.selected = null;
    els.githubPreviewText.textContent = error.message;
  }
}

function insertGithubFile() {
  const file = state.github.selected;
  if (!file?.text) {
    toast("Najpierw wybierz plik.", "error");
    return;
  }
  const text = file.text.length > 20_000 ? `${file.text.slice(0, 20_000)}\n\n[skrócono]` : file.text;
  const block = `\n\nPlik ${file.path}:\n\n\`\`\`\n${text}\n\`\`\`\n`;
  els.input.value = `${els.input.value.trimEnd()}${block}`.trimStart();
  els.input.dispatchEvent(new Event("input", { bubbles: true }));
  els.githubDialog.close();
  els.input.focus();
  toast("Plik wstawiony do czatu.");
}

/* ---------- navigation ---------- */

function openSidebar() {
  els.sidebar.classList.add("open");
  els.scrim.hidden = false;
  $("#open-sidebar").setAttribute("aria-expanded", "true");
}
function closeSidebar() {
  els.sidebar.classList.remove("open");
  els.scrim.hidden = true;
  $("#open-sidebar").setAttribute("aria-expanded", "false");
}

$("#new-chat").addEventListener("click", newChat);
$("#open-github").addEventListener("click", openGithub);
els.githubRefresh.addEventListener("click", loadGithubRepos);
els.githubRepo.addEventListener("change", () => {
  state.github.repo = els.githubRepo.value;
  localStorage.setItem("versus.github.repo", state.github.repo);
  state.github.path = "";
  loadGithubTree("");
});
els.githubUp.addEventListener("click", () => {
  const parts = state.github.path.split("/").filter(Boolean);
  parts.pop();
  loadGithubTree(parts.join("/"));
});
els.githubInsert.addEventListener("click", insertGithubFile);
$("#export-chat").addEventListener("click", exportConversation);
els.convSearch.addEventListener("input", () => {
  state.conversationQuery = els.convSearch.value;
  renderConversations();
});
document.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    newChat();
  }
  if (event.key === "Escape") {
    if (state.streaming) {
      event.preventDefault();
      stopStreaming();
      return;
    }
    closeSidebar();
  }
});
$("#open-sidebar").addEventListener("click", openSidebar);
$("#close-sidebar").addEventListener("click", closeSidebar);
els.scrim.addEventListener("click", closeSidebar);
$("#logout").addEventListener("click", () => signOut(false));

$("#open-settings").addEventListener("click", async () => {
  if (state.settings) {
    $("#setting-language").value = state.settings.language || "pl";
    $("#setting-thinking").value = state.settings.thinking || "off";
    $("#setting-prefer-alt").checked = state.settings.chat_model === "bielik";
  }
  const savedTheme = localStorage.getItem(THEME_KEY) || "system";
  $("#setting-theme").value = THEMES.has(savedTheme) ? savedTheme : "system";
  buildModelOptions();
  els.settings.showModal();
});

$("#save-settings").addEventListener("click", async (event) => {
  event.preventDefault();
  const previousTheme = localStorage.getItem(THEME_KEY) || "system";
  const theme = $("#setting-theme").value;
  localStorage.setItem(THEME_KEY, THEMES.has(theme) ? theme : "system");
  applyTheme(theme);
  if (theme !== previousTheme) tutorialComplete("change-theme");
  try {
    const response = await api("v1/settings", {
      method: "PATCH",
      body: {
        language: $("#setting-language").value,
        thinking: $("#setting-thinking").value,
        chat_model: $("#setting-prefer-alt").checked ? "bielik" : "qwen",
      },
    });
    state.settings = await response.json();
    els.settings.close();
    toast("Ustawienia zapisane.");
  } catch (error) {
    toast(error.message, "error");
  }
});

/* ---------- pairing events ---------- */

$("#pair-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const code = $("#pair-code").value.trim();
  const name = $("#pair-name").value.trim() || "Telefon";
  const errorBox = $("#pair-error");
  errorBox.hidden = true;
  if (!code) {
    errorBox.hidden = false;
    errorBox.textContent = "Wpisz kod parowania.";
    return;
  }
  try {
    const response = await fetch(new URL("v1/pair", BASE), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code, device_name: name }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || data.detail || "Nie udało się sparować.");
    await useToken(data.token, data.device_id);
    toast("Urządzenie połączone.");
  } catch (error) {
    errorBox.hidden = false;
    errorBox.textContent = error.message;
  }
});

$("#token-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const token = $("#token-value").value.trim();
  if (!token) return;
  try {
    await useToken(token);
  } catch (error) {
    toast(error.message, "error");
  }
});

/* ---------- boot ---------- */

window.addEventListener("online", () => checkReady());
window.addEventListener("offline", () => setConnection("error", "Offline"));
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") checkReady();
});

async function checkReady() {
  try {
    const response = await fetch(new URL("ready", BASE), { cache: "no-store" });
    applyReady(await response.json());
  } catch {
    setConnection("error", "Brak połączenia");
  }
}

if (state.token) {
  bootstrap().catch((error) => {
    showPairing();
    const box = $("#pair-error");
    box.hidden = false;
    box.textContent = error.message;
  });
} else {
  showPairing();
}

// Mostek dla natywnego mikrofonu APK (SpeechRecognizer).
window.versusInsertText = (text) => {
  if (!text) return;
  const input = els.input;
  input.value = `${input.value.trim()} ${String(text).trim()}`.trim();
  input.dispatchEvent(new Event("input", { bubbles: true }));
  input.focus();
};

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("./sw.js").catch(() => {
      // HTTP bez secure context (np. test w WebView) — PWA po prostu nie działa.
    });
  });
}
