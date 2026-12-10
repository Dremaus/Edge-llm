/*
 * Statyczne demo Versus. Odpowiedzi i historia są w tym pliku.
 * Ten moduł nie wykonuje żadnych żądań sieciowych.
 */

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

const THEME_KEY = "versus.demo.theme";
const MODEL_KEY = "versus.demo.model";
const THEMES = new Set(["system", "light", "dark"]);

const MODELS = {
  auto: { label: "Automatyczny dobór", short: "Auto" },
  ultra: { label: "Ultra 550B", short: "Ultra 550B" },
  super: { label: "Super VL 120B", short: "Super VL 120B" },
  bolt: { label: "Bolt E4B", short: "Bolt E4B" },
};

const HISTORY = [
  {
    id: "demo-edge",
    title: "Edge computing w pięciu punktach",
    model: "ultra",
    messages: [
      {
        role: "user",
        content: "Wyjaśnij w pięciu punktach, czym jest edge computing i kiedy ma sens.",
      },
      {
        role: "assistant",
        model: "ultra",
        route: "rozmowa",
        content:
          "Edge computing przenosi część obliczeń blisko źródła danych.\n\n" +
          "**Pięć punktów:**\n" +
          "- **Mniejsze opóźnienie.** Odpowiedź nie musi krążyć przez centrum danych.\n" +
          "- **Mniej ruchu.** Urządzenie wysyła wynik albo skrót, nie cały strumień danych.\n" +
          "- **Praca bez stałego łącza.** Lokalny węzeł może działać, gdy internet zawodzi.\n" +
          "- **Prywatność.** Wrażliwe dane można przetworzyć na miejscu.\n" +
          "- **Koszt i złożoność.** Trzeba utrzymać więcej urządzeń i aktualizacji.\n\n" +
          "Ma sens tam, gdzie liczy się czas reakcji, praca offline albo ilość przesyłanych danych. " +
          "Nie warto go wdrażać tylko dlatego, że brzmi nowocześnie.",
      },
    ],
  },
  {
    id: "demo-code",
    title: "Testy funkcji dzielącej listę",
    model: "bolt",
    messages: [
      {
        role: "user",
        content: "Napisz w Pythonie funkcję, która dzieli listę na paczki po n elementów. Dodaj testy.",
      },
      {
        role: "assistant",
        model: "bolt",
        route: "kod",
        content:
          "Najprostsza wersja korzysta z krojenia listy:\n\n" +
          "```python\n" +
          "def chunks(items, size):\n" +
          "    if size <= 0:\n" +
          "        raise ValueError(\"size musi być większe od zera\")\n" +
          "    return [items[i:i + size] for i in range(0, len(items), size)]\n" +
          "```\n\n" +
          "Testy granic:\n\n" +
          "```python\n" +
          "def test_chunks():\n" +
          "    assert chunks([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]\n" +
          "    assert chunks([], 3) == []\n" +
          "    assert chunks([1], 3) == [[1]]\n" +
          "```\n\n" +
          "Pamiętaj o osobnym teście dla `size <= 0`, jeśli funkcja ma zgłaszać błąd.",
      },
    ],
  },
  {
    id: "demo-tunnel",
    title: "Tailscale czy Cloudflare Tunnel?",
    model: "super",
    messages: [
      {
        role: "user",
        content: "Porównaj Tailscale i Cloudflare Tunnel do wystawienia lokalnego API. Podaj trzy różnice.",
      },
      {
        role: "assistant",
        model: "super",
        route: "rozmowa",
        content:
          "**Trzy różnice:**\n" +
          "- **Model dostępu.** Tailscale buduje prywatną sieć między urządzeniami. Cloudflare Tunnel wystawia usługę przez publiczny adres i własne reguły dostępu.\n" +
          "- **Konfiguracja.** Tailscale jest prostszy, gdy wszyscy użytkownicy mają klienta. Cloudflare wymaga konta, strefy DNS i reguł w panelu.\n" +
          "- **Kontrola i koszt.** Tailscale daje mniejszą powierzchnię publiczną, ale wymaga klienta. Cloudflare jest wygodniejszy dla publicznych stron, ale zależy od zewnętrznego dostawcy.\n\n" +
          "Do prywatnego API dla kilku osób wybrałbym Tailscale. Do publicznej strony z logowaniem - Cloudflare Tunnel.",
      },
    ],
  },
];

const REPO_TREE = {
  "": [
    { name: "README.md", type: "file", size: 1240 },
    { name: "server", type: "dir" },
  ],
  server: [
    { name: "app.py", type: "file", size: 860 },
    { name: "web", type: "dir" },
  ],
  "server/web": [{ name: "index.html", type: "file", size: 420 }],
};

const REPO_FILES = {
  "README.md":
    "# Versus (demo)\n\n" +
    "To przykładowe repozytorium w statycznym demo.\n\n" +
    "Nic nie jest pobierane z GitHuba ani wysyłane na serwer.\n",
  "server/app.py":
    "from fastapi import FastAPI\n\n" +
    "app = FastAPI()\n\n" +
    "@app.get(\"/health\")\n" +
    "def health():\n" +
    "    return {\"status\": \"ok\"}\n",
  "server/web/index.html":
    "<!doctype html>\n<html lang=\"pl\">\n  <title>Demo</title>\n</html>\n",
};

const state = {
  messages: [],
  currentId: null,
  currentTitle: "Nowa rozmowa",
  streaming: false,
  timer: 0,
  generatedAnswers: 0,
  repoPath: "",
  selectedFile: null,
  theme: "system",
};

const els = {
  app: $("#app"),
  sidebar: $("#sidebar"),
  scrim: $("#scrim"),
  openSidebar: $("#open-sidebar"),
  closeSidebar: $("#close-sidebar"),
  newChat: $("#new-chat"),
  conversations: $("#conversations"),
  convSearch: $("#conv-search"),
  chatTitle: $("#chat-title"),
  statusText: $("#status-text"),
  messages: $("#messages"),
  welcome: $("#welcome"),
  main: $(".main"),
  form: $("#chat-form"),
  input: $("#input"),
  send: $("#send"),
  stop: $("#stop"),
  model: $("#model-select"),
  suggestions: $("#suggestions"),
  live: $("#live-region"),
  toast: $("#toast"),
  settings: $("#settings"),
  openSettings: $("#open-settings"),
  settingTheme: $("#setting-theme"),
  saveSettings: $("#save-settings"),
  githubDialog: $("#github-dialog"),
  openGithub: $("#open-github"),
  githubRepo: $("#github-repo"),
  githubRefresh: $("#github-refresh"),
  githubUp: $("#github-up"),
  githubPath: $("#github-path"),
  githubList: $("#github-list"),
  githubPreview: $("#github-preview"),
  githubPreviewName: $("#github-preview-name"),
  githubPreviewText: $("#github-preview-text"),
  githubInsert: $("#github-insert"),
  tutorialToggle: $("#open-tutorial"),
};

/* ---------- motyw ---------- */

function resolveTheme(value) {
  if (value === "light" || value === "dark") return value;
  return matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

function applyTheme(value) {
  const theme = THEMES.has(value) ? value : "system";
  state.theme = theme;
  if (theme === "system") document.documentElement.removeAttribute("data-theme");
  else document.documentElement.dataset.theme = theme;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = resolveTheme(theme) === "light" ? "#f6f7f9" : "#0f1115";
}

applyTheme(localStorage.getItem(THEME_KEY) || "system");
matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => {
  if (!document.documentElement.dataset.theme) applyTheme("system");
});

/* ---------- pomocnicze ---------- */

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function renderMarkdown(text) {
  let source = escapeHtml(text || "");
  const blocks = [];
  const inline = [];

  source = source.replace(/```([\w+#.-]*)\n?([\s\S]*?)```/g, (_match, lang, code) => {
    const label = lang ? `Kod: ${escapeHtml(lang)}` : "Kod";
    blocks.push(`<pre tabindex="0" role="group" aria-label="${label}"><code>${code.replace(/\n$/, "")}</code></pre>`);
    return `\u0000B${blocks.length - 1}\u0000`;
  });
  source = source.replace(/`([^`\n]+)`/g, (_match, code) => {
    inline.push(`<code>${code}</code>`);
    return `\u0000I${inline.length - 1}\u0000`;
  });
  source = source.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");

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

  for (const line of lines) {
    const trimmed = line.trim();
    const heading = trimmed.match(/^(#{1,3})\s+(.+)$/);
    const bullet = trimmed.match(/^[-*]\s+(.+)$/);
    const numbered = trimmed.match(/^\d+[.)]\s+(.+)$/);

    if (!trimmed) {
      flushParagraph();
      flushList();
      continue;
    }
    if (heading) {
      flushParagraph();
      flushList();
      html += `<h3>${heading[2]}</h3>`;
      continue;
    }
    if (bullet || numbered) {
      flushParagraph();
      const kind = bullet ? "ul" : "ol";
      if (list !== kind) {
        flushList();
        html += `<${kind}>`;
        list = kind;
      }
      html += `<li>${(bullet || numbered)[1]}</li>`;
      continue;
    }
    paragraph.push(trimmed);
  }
  flushParagraph();
  flushList();

  html = html.replace(/\u0000B(\d+)\u0000/g, (_match, index) => blocks[Number(index)]);
  html = html.replace(/\u0000I(\d+)\u0000/g, (_match, index) => inline[Number(index)]);
  return html;
}

function announce(message) {
  if (!message) return;
  els.live.textContent = "";
  requestAnimationFrame(() => {
    els.live.textContent = message;
  });
}

function toast(message, kind = "") {
  els.toast.textContent = message;
  els.toast.className = `toast show ${kind}`.trim();
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => {
    els.toast.className = "toast";
  }, 3600);
}

function setStatus(text, kind = "ready") {
  if (!els.statusText) return;
  els.statusText.dataset.state = kind;
  els.statusText.parentElement.dataset.state = kind;
  els.statusText.textContent = text;
}

function modelLabel(value) {
  return MODELS[value]?.label || MODELS.auto.label;
}

function resizeInput() {
  els.input.style.height = "auto";
  els.input.style.height = `${Math.min(els.input.scrollHeight, 190)}px`;
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    try {
      const area = document.createElement("textarea");
      area.value = text;
      area.className = "demo-copy-area";
      area.setAttribute("readonly", "");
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

/* ---------- samouczek (ładowany leniwie) ---------- */

let tutorialApi = null;
let tutorialLoading = null;
const tutorialEvents = new Set();
const tutorialForceOpen = new URLSearchParams(location.search).get("samouczek") === "1";

function loadTutorial() {
  if (!tutorialLoading) {
    tutorialLoading = import("../tutorial/tutorial.js")
      .then(async (module) => {
        tutorialApi = module;
        await module.initTutorial({
          events: [...tutorialEvents],
          githubAllowed: true,
          demo: true,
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

function initTutorialEntry() {
  if (!els.tutorialToggle || els.tutorialToggle.dataset.bound) return;
  els.tutorialToggle.dataset.bound = "1";
  els.tutorialToggle.addEventListener("click", () => {
    loadTutorial().then((module) => module?.toggleTutorial());
  });
  if (tutorialForceOpen) {
    loadTutorial().then((module) => module?.openTutorial());
  }
}

/* ---------- historia ---------- */

function conversationButton(item) {
  const wrap = document.createElement("div");
  wrap.className = "conv-item";
  const button = document.createElement("button");
  button.type = "button";
  button.className = "conv";
  button.setAttribute("aria-current", item.id === state.currentId ? "true" : "false");
  const title = document.createElement("span");
  title.className = "conv-title";
  title.textContent = item.title;
  button.append(title);
  button.addEventListener("click", () => loadConversation(item.id));
  wrap.append(button);
  return wrap;
}

function renderHistory() {
  els.conversations.textContent = "";
  const query = els.convSearch.value.trim().toLowerCase();
  const items = query
    ? HISTORY.filter((item) => item.title.toLowerCase().includes(query))
    : HISTORY;
  if (!items.length) {
    const empty = document.createElement("p");
    empty.className = "empty-conv";
    empty.textContent = "Brak wyników.";
    els.conversations.append(empty);
    return;
  }
  for (const item of items) els.conversations.append(conversationButton(item));
}

function loadConversation(id) {
  const item = HISTORY.find((entry) => entry.id === id);
  if (!item) return;
  stopStreaming();
  state.currentId = item.id;
  state.currentTitle = item.title;
  state.messages = item.messages.map((message) => ({ ...message }));
  state.generatedAnswers = 0;
  els.chatTitle.textContent = item.title;
  renderThread();
  renderHistory();
  closeSidebar();
  setStatus("Demo", "ready");
}

function newChat() {
  stopStreaming();
  state.currentId = null;
  state.currentTitle = "Nowa rozmowa";
  state.messages = [];
  state.generatedAnswers = 0;
  els.chatTitle.textContent = state.currentTitle;
  renderThread();
  renderHistory();
  closeSidebar();
  setStatus("Demo", "ready");
  els.input.focus();
}

/* ---------- wiadomości ---------- */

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
    const chip = document.createElement("span");
    chip.className = "msg-model";
    chip.textContent = modelLabel(message.model);
    chip.title = "Model demonstracyjny";
    meta.append(chip);
  }
  if (message.route) {
    const chip = document.createElement("span");
    chip.className = "msg-route";
    chip.textContent = `demo: ${message.route}`;
    chip.title = "Trasa demonstracyjna";
    meta.append(chip);
  }
  if (message.pending) {
    const chip = document.createElement("span");
    chip.className = "msg-stat";
    chip.dataset.pending = "1";
    chip.textContent = "strumień";
    meta.append(chip);
  }

  const text = document.createElement("div");
  text.className = "msg-text";
  if (message.content) {
    text.innerHTML = renderMarkdown(message.content);
  } else if (message.pending) {
    text.innerHTML = '<span class="typing" role="status" aria-label="Odpowiedź jest przygotowywana">Pisze…</span>';
  }

  body.append(meta, text);

  if (message.role === "assistant" && message.content && !message.pending) {
    const actions = document.createElement("div");
    actions.className = "msg-actions";
    const copy = document.createElement("button");
    copy.type = "button";
    copy.className = "msg-action";
    copy.setAttribute("aria-label", "Kopiuj odpowiedź demo");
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

function renderThread() {
  els.messages.textContent = "";
  if (!state.messages.length) {
    els.messages.append(els.welcome);
    els.welcome.hidden = false;
    els.main.classList.add("is-empty");
    return;
  }
  els.main.classList.remove("is-empty");
  const thread = document.createElement("div");
  thread.className = "thread";
  for (const message of state.messages) thread.append(messageElement(message));
  els.messages.append(thread);
  scrollToBottom(true);
}

function appendMessage(message) {
  els.welcome.hidden = true;
  els.main.classList.remove("is-empty");
  let thread = els.messages.querySelector(".thread");
  if (!thread) {
    els.messages.textContent = "";
    thread = document.createElement("div");
    thread.className = "thread";
    els.messages.append(thread);
  }
  const node = messageElement(message);
  thread.append(node);
  scrollToBottom(true);
  return node;
}

function scrollToBottom(force = false) {
  if (!state.messages.length) return;
  const distance = els.messages.scrollHeight - els.messages.scrollTop - els.messages.clientHeight;
  if (force || distance < 220) {
    els.messages.scrollTop = els.messages.scrollHeight;
  }
}

/* ---------- odpowiedzi demo ---------- */

function resolveModel(selected) {
  if (selected !== "auto") return selected;
  return state.messages.at(-1)?.content?.toLowerCase().includes("python") ? "bolt" : "ultra";
}

function answerFor(prompt, model) {
  const text = prompt.toLowerCase();
  const intro = `Odpowiedź przygotowana dla modelu **${modelLabel(model)}**.`;

  if (text.includes("python") || text.includes("kod") || text.includes("funkcj")) {
    return (
      `${intro}\n\n` +
      "Oto wersja z walidacją i testami:\n\n" +
      "```python\n" +
      "def chunks(items, size):\n" +
      "    if size <= 0:\n" +
      "        raise ValueError(\"size musi być większe od zera\")\n" +
      "    return [items[i:i + size] for i in range(0, len(items), size)]\n" +
      "```\n\n" +
      "```python\n" +
      "def test_chunks():\n" +
      "    assert chunks([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]\n" +
      "    assert chunks([], 3) == []\n" +
      "    assert chunks([1], 3) == [[1]]\n" +
      "```\n\n" +
      "W demo nie uruchamiam kodu. Przed użyciem sprawdź funkcję na własnych danych."
    );
  }

  if (text.includes("edge")) {
    return (
      `${intro}\n\n` +
      "Edge computing przenosi obliczenia blisko źródła danych.\n\n" +
      "**Kiedy ma sens:**\n" +
      "- gdy opóźnienie jest ważniejsze niż koszt sprzętu,\n" +
      "- gdy danych jest zbyt dużo, aby wysyłać je w całości,\n" +
      "- gdy system musi działać bez stałego internetu,\n" +
      "- gdy wrażliwe dane mają zostać na miejscu.\n\n" +
      "**Kiedy nie ma sensu:** przy małym ruchu, prostym CRUD i braku zespołu do utrzymania urządzeń."
    );
  }

  if (text.includes("tailscale") || text.includes("cloudflare") || text.includes("tunel")) {
    return (
      `${intro}\n\n` +
      "**Trzy różnice:**\n" +
      "- **Prywatność.** Tailscale daje prywatną sieć między urządzeniami. Cloudflare Tunnel wystawia usługę publicznie.\n" +
      "- **Konfiguracja.** Tailscale wymaga klienta u każdego użytkownika. Cloudflare wymaga konta i reguł w panelu.\n" +
      "- **Zależność.** Oba rozwiązania zależą od dostawcy, ale Cloudflare ma większą powierzchnię publiczną.\n\n" +
      "Do prywatnego API dla kilku osób wybierz Tailscale. Do publicznej strony z logowaniem - Cloudflare Tunnel."
    );
  }

  if (text.includes("stre") || text.includes("podsum") || text.includes("pomysł")) {
    return (
      `${intro}\n\n` +
      "**W trzech zdaniach:** Lokalny asystent AI dla małej firmy zbiera wiedzę z dokumentów i odpowiada na pytania pracowników. " +
      "Działa na prywatnym serwerze, więc dane nie muszą opuszczać firmy. " +
      "Największe ryzyko to koszt utrzymania i jakość źródeł - bez aktualnych dokumentów odpowiedzi będą niepełne.\n\n" +
      "**Największe ryzyko:** zespół może zaufać odpowiedzi bez sprawdzenia źródła. Warto pokazywać cytaty i pozwalać oznaczyć odpowiedź jako niepewną."
    );
  }

  return (
    `${intro}\n\n` +
    "To statyczne demo, więc odpowiedź jest przygotowana z góry. Możesz sprawdzić:\n" +
    "- wybór modelu i etykietę nad odpowiedzią,\n" +
    "- historię rozmów w panelu po lewej,\n" +
    "- samouczek z czterema zadaniami,\n" +
    "- przykładowe repozytorium i podgląd pliku.\n\n" +
    "W pełnej wersji to pytanie trafiłoby do wybranego modelu. Tutaj nic nie opuszcza przeglądarki."
  );
}

function finishStreaming(node, message, interrupted = false) {
  clearTimeout(state.timer);
  state.timer = 0;
  state.streaming = false;
  message.pending = false;
  if (interrupted && !message.content) message.content = "Odpowiedź przerwana.";
  const text = node.querySelector(".msg-text");
  if (text) text.innerHTML = renderMarkdown(message.content);
  node.querySelector('[data-pending="1"]')?.remove();

  const body = node.querySelector(".msg-body");
  if (body && !body.querySelector(".msg-actions") && message.content) {
    const actions = document.createElement("div");
    actions.className = "msg-actions";
    const copy = document.createElement("button");
    copy.type = "button";
    copy.className = "msg-action";
    copy.setAttribute("aria-label", "Kopiuj odpowiedź demo");
    copy.innerHTML =
      '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5h10"/></svg> Kopiuj';
    copy.addEventListener("click", async () => {
      const ok = await copyText(message.content);
      toast(ok ? "Skopiowane." : "Nie udało się skopiować.", ok ? "" : "error");
    });
    actions.append(copy);
    body.append(actions);
  }

  els.stop.hidden = true;
  els.send.hidden = false;
  setStatus(interrupted ? "Przerwano" : "Demo", "ready");
  state.generatedAnswers += 1;
  announce(interrupted ? "Odpowiedź przerwana." : "Odpowiedź demo gotowa.");
  scrollToBottom();
}

function streamAnswer(node, message, text) {
  const pieces = text.match(/[\s\S]{1,7}/g) || [text];
  let index = 0;
  state.streaming = true;
  els.stop.hidden = false;
  els.send.hidden = true;
  setStatus("Przygotowuję odpowiedź…", "loading");

  const tick = () => {
    if (!state.streaming) return;
    message.content += pieces[index] || "";
    index += 1;
    const target = node.querySelector(".msg-text");
    if (target) target.innerHTML = renderMarkdown(message.content);
    scrollToBottom();
    if (index >= pieces.length) {
      finishStreaming(node, message);
      return;
    }
    state.timer = setTimeout(tick, 18);
  };
  state.timer = setTimeout(tick, 120);
}

function stopStreaming() {
  if (!state.streaming) return;
  clearTimeout(state.timer);
  state.timer = 0;
  state.streaming = false;
  const last = state.messages.at(-1);
  const node = els.messages.querySelector('.msg.assistant:last-child');
  if (last?.role === "assistant" && node) {
    finishStreaming(node, last, true);
  } else {
    els.stop.hidden = true;
    els.send.hidden = false;
    setStatus("Demo", "ready");
  }
}

function sendMessage(prompt) {
  if (state.streaming || !prompt.trim()) return;
  const value = prompt.trim();
  state.currentId = null;
  state.currentTitle = value.length > 48 ? `${value.slice(0, 47)}…` : value;
  els.chatTitle.textContent = state.currentTitle;

  const user = { role: "user", content: value };
  state.messages.push(user);
  appendMessage(user);
  els.input.value = "";
  resizeInput();
  tutorialComplete("ask-first");

  const model = resolveModel(els.model.value);
  const assistant = {
    role: "assistant",
    content: "",
    model,
    route: model === "bolt" ? "kod" : "rozmowa",
    pending: true,
  };
  state.messages.push(assistant);
  const node = appendMessage(assistant);
  streamAnswer(node, assistant, answerFor(value, model));
}

/* ---------- ustawienia ---------- */

function openSettings() {
  if (els.settings.open) return;
  els.settingTheme.value = state.theme;
  els.settings.showModal();
  els.settingTheme.focus();
}

function saveSettings() {
  const next = els.settingTheme.value;
  const changed = next !== state.theme;
  applyTheme(next);
  localStorage.setItem(THEME_KEY, state.theme);
  if (changed) tutorialComplete("change-theme");
  els.settings.close();
  toast(changed ? "Motyw zapisany (demo)." : "Bez zmian.");
}

/* ---------- repozytorium demo ---------- */

function renderRepo(path = state.repoPath) {
  state.repoPath = path;
  els.githubPath.textContent = path ? `/${path}` : "/";
  els.githubUp.disabled = !path;
  els.githubList.textContent = "";
  const entries = REPO_TREE[path] || [];
  for (const entry of entries) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "github-entry";
    button.dataset.type = entry.type;
    const kind = document.createElement("span");
    kind.className = "github-kind";
    kind.textContent = entry.type === "dir" ? "katalog" : "plik";
    const name = document.createElement("span");
    name.className = "github-entry-name";
    name.textContent = entry.name;
    const size = document.createElement("span");
    size.className = "github-entry-size";
    size.textContent = entry.type === "dir" ? "" : `${entry.size} B`;
    button.append(kind, name, size);
    button.addEventListener("click", () => {
      if (entry.type === "dir") {
        els.githubPreview.hidden = true;
        renderRepo(path ? `${path}/${entry.name}` : entry.name);
        return;
      }
      const full = path ? `${path}/${entry.name}` : entry.name;
      state.selectedFile = full;
      els.githubPreviewName.textContent = full;
      els.githubPreviewText.textContent = REPO_FILES[full] || "Brak podglądu w demo.";
      els.githubPreview.hidden = false;
      els.githubInsert.focus();
    });
    els.githubList.append(button);
  }
  if (!entries.length) {
    const empty = document.createElement("p");
    empty.className = "github-empty";
    empty.textContent = "Ten katalog jest pusty w demo.";
    els.githubList.append(empty);
  }
}

function openRepo() {
  if (els.githubDialog.open) return;
  renderRepo("");
  els.githubPreview.hidden = true;
  els.githubDialog.showModal();
  tutorialComplete("open-repo");
  els.githubList.querySelector("button")?.focus();
}

function insertFile() {
  if (!state.selectedFile) return;
  const text = REPO_FILES[state.selectedFile] || "";
  els.input.value = els.input.value ? `${els.input.value}\n\n${text}` : text;
  resizeInput();
  els.githubDialog.close();
  els.input.focus();
  toast("Wstawiono plik demo do pola wiadomości.");
}

/* ---------- sidebar ---------- */

function openSidebar() {
  els.sidebar.classList.add("open");
  els.scrim.hidden = false;
  els.openSidebar.setAttribute("aria-expanded", "true");
  els.closeSidebar.focus();
}

function closeSidebar() {
  els.sidebar.classList.remove("open");
  els.scrim.hidden = true;
  els.openSidebar.setAttribute("aria-expanded", "false");
}

/* ---------- zdarzenia ---------- */

els.form.addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage(els.input.value);
});

els.input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    els.form.requestSubmit();
  }
});

els.input.addEventListener("input", resizeInput);
els.stop.addEventListener("click", stopStreaming);
els.newChat.addEventListener("click", newChat);
els.convSearch.addEventListener("input", renderHistory);
els.model.addEventListener("change", () => {
  localStorage.setItem(MODEL_KEY, els.model.value);
  setStatus(`Model: ${modelLabel(els.model.value)}`, "ready");
  if (state.generatedAnswers > 0) tutorialComplete("answer-source");
});
els.openSidebar.addEventListener("click", openSidebar);
els.closeSidebar.addEventListener("click", closeSidebar);
els.scrim.addEventListener("click", closeSidebar);

$$("[data-prompt]").forEach((button) => {
  button.addEventListener("click", () => {
    els.input.value = button.dataset.prompt || "";
    resizeInput();
    els.input.focus();
    els.form.requestSubmit();
  });
});

els.openSettings.addEventListener("click", openSettings);
els.saveSettings.addEventListener("click", saveSettings);

els.openGithub.addEventListener("click", openRepo);
els.githubRefresh.addEventListener("click", () => {
  els.githubPreview.hidden = true;
  renderRepo("");
});
els.githubUp.addEventListener("click", () => {
  const parts = state.repoPath.split("/").filter(Boolean);
  parts.pop();
  els.githubPreview.hidden = true;
  renderRepo(parts.join("/"));
});
els.githubInsert.addEventListener("click", insertFile);

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || els.scrim.hidden) return;
  if (document.querySelector("dialog[open]")) return;
  closeSidebar();
});

/* ---------- start ---------- */

const savedModel = localStorage.getItem(MODEL_KEY);
if (savedModel && MODELS[savedModel]) els.model.value = savedModel;
renderHistory();
renderThread();
initTutorialEntry();
setStatus("Demo", "ready");
if (window.matchMedia("(max-width: 980px)").matches) closeSidebar();
