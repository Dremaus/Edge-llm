/**
 * Samouczek Versus — ładowany leniwie po pierwszym użyciu.
 * Kroki i teksty: ./steps.js. Tu tylko zachowanie panelu i kotwic.
 */
import { TUTORIAL_STEPS, TUTORIAL_STORAGE_KEY } from "./steps.js";

const tutorial = {
  ready: false,
  open: false,
  expanded: false,
  githubAllowed: null,
  demo: false,
  done: new Set(),
  dismissed: false,
  highlight: null,
  highlightButton: null,
  highlightTimer: 0,
  highlightHandlers: null,
};
let els = null;
let stylesPromise = null;

function ensureStyles() {
  if (stylesPromise) return stylesPromise;
  stylesPromise = new Promise((resolve) => {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = new URL("./tutorial.css", import.meta.url).href;
    link.dataset.tutorialStyle = "1";
    link.addEventListener("load", resolve, { once: true });
    link.addEventListener("error", resolve, { once: true });
    document.head.append(link);
  });
  return stylesPromise;
}

function tutorialRead() {
  try {
    const raw = localStorage.getItem(TUTORIAL_STORAGE_KEY);
    if (!raw) return { done: [], dismissed: false };
    const data = JSON.parse(raw);
    return {
      done: Array.isArray(data.done) ? data.done.filter((id) => typeof id === "string") : [],
      dismissed: Boolean(data.dismissed),
    };
  } catch {
    return { done: [], dismissed: false };
  }
}

function tutorialWrite() {
  localStorage.setItem(
    TUTORIAL_STORAGE_KEY,
    JSON.stringify({ done: [...tutorial.done], dismissed: tutorial.dismissed }),
  );
}

function tutorialAvailableSteps() {
  return TUTORIAL_STEPS.filter(
    (step) => step.id !== "open-repo" || tutorial.githubAllowed !== false,
  );
}

function tutorialAnnounce(text) {
  if (!els?.status) return;
  els.status.textContent = "";
  requestAnimationFrame(() => {
    els.status.textContent = text;
  });
}

export async function initTutorial({ events = [], githubAllowed = null, demo = false } = {}) {
  if (tutorial.ready) return;
  await ensureStyles();
  els = {
    app: document.querySelector("#app"),
    panel: document.querySelector("#tutorial"),
    toggle: document.querySelector("#open-tutorial"),
    badge: document.querySelector("#tutorial-badge"),
    hide: document.querySelector("#tutorial-hide"),
    count: document.querySelector("#tutorial-count"),
    expand: document.querySelector("#tutorial-expand"),
    list: document.querySelector("#tutorial-steps"),
    complete: document.querySelector("#tutorial-complete"),
    close: document.querySelector("#tutorial-close"),
    reset: document.querySelector("#tutorial-reset"),
    status: document.querySelector("#tutorial-status"),
  };
  if (!els.panel || !els.toggle) return;

  const saved = tutorialRead();
  tutorial.done = new Set(saved.done);
  tutorial.dismissed = saved.dismissed;
  tutorial.githubAllowed = githubAllowed;
  tutorial.demo = Boolean(demo);
  tutorial.ready = true;

  els.hide?.addEventListener("click", () => {
    tutorialSetOpen(false);
    els.toggle.focus();
  });
  els.close?.addEventListener("click", () => {
    tutorialSetOpen(false);
    els.toggle.focus();
  });
  els.reset?.addEventListener("click", () => {
    tutorial.done.clear();
    tutorial.dismissed = false;
    tutorialWrite();
    tutorialRender();
    tutorialSetOpen(true, false);
    tutorialAnnounce("Samouczek zresetowany.");
  });
  els.expand?.addEventListener("click", () => {
    tutorialSetExpanded(!tutorial.expanded);
  });
  const narrow = matchMedia("(max-width: 1180px)");
  narrow.addEventListener("change", () => {
    if (!narrow.matches) tutorial.expanded = false;
    tutorialRender();
  });
  document.addEventListener(
    "keydown",
    (event) => {
      if (event.key !== "Escape" || !tutorial.highlight) return;
      event.preventDefault();
      event.stopPropagation();
      const dialog = tutorial.highlight.closest("dialog");
      if (dialog?.open) dialog.close();
      tutorialClearHighlight({ restoreFocus: true });
    },
    true,
  );

  tutorialSetOpen(false, false);
  tutorialRender();
  for (const id of events) completeTutorial(id);
}

function tutorialRender() {
  if (!tutorial.ready) return;
  const steps = tutorialAvailableSteps();
  const done = tutorial.done;
  const doneCount = steps.filter((step) => done.has(step.id)).length;
  const complete = steps.length > 0 && doneCount === steps.length;
  const narrow = matchMedia("(max-width: 1180px)").matches;
  const current = steps.find((step) => !done.has(step.id));
  const showAll = !narrow || tutorial.expanded;
  const visible = showAll ? steps : current ? [current] : [];

  if (els.expand) {
    els.expand.hidden = !narrow;
    els.expand.setAttribute("aria-expanded", String(Boolean(narrow && tutorial.expanded)));
    els.expand.textContent =
      narrow && tutorial.expanded ? "Pokaż tylko bieżące" : "Pokaż wszystkie zadania";
  }
  if (els.panel) {
    els.panel.classList.toggle("is-collapsed", narrow && !tutorial.expanded);
  }
  if (els.app) {
    els.app.classList.toggle("tutorial-expanded", Boolean(narrow && tutorial.expanded));
  }

  if (els.list) {
    els.list.textContent = "";
    for (const step of visible) {
      const isDone = done.has(step.id);
      const item = document.createElement("li");
      item.className = `tutorial-step${isDone ? " is-done" : ""}`;
      item.dataset.stepId = step.id;

      const head = document.createElement("div");
      head.className = "tutorial-step-head";
      const state = document.createElement("span");
      state.className = "tutorial-step-state";
      state.textContent = isDone ? "Zrobione:" : "Do zrobienia:";
      const title = document.createElement("strong");
      title.textContent = step.title;
      head.append(state, title);

      const why = document.createElement("p");
      why.className = "tutorial-step-why";
      why.textContent = tutorial.demo && step.demoWhy ? step.demoWhy : step.why;

      const show = document.createElement("button");
      show.type = "button";
      show.className = "text-btn tutorial-show";
      show.textContent = "Pokaż mi";
      show.dataset.tourShow = step.id;
      show.setAttribute("aria-label", `Pokaż mi: ${step.title}`);
      show.addEventListener("click", () => tutorialShow(step, show));

      item.append(head, why, show);
      els.list.append(item);
    }
  }

  if (els.count) els.count.textContent = `${doneCount} z ${steps.length}`;
  if (els.badge) els.badge.textContent = `${doneCount}/${steps.length}`;
  if (els.complete) els.complete.hidden = !complete;
  if (els.close) els.close.hidden = !complete;
  if (els.panel) els.panel.classList.toggle("is-complete", complete);
}

function tutorialClearHighlight({ restoreFocus = false } = {}) {
  const anchor = tutorial.highlight;
  const button = tutorial.highlightButton;
  if (anchor) {
    anchor.classList.remove("tour-highlight");
    for (const [name, handler] of tutorial.highlightHandlers || []) {
      anchor.removeEventListener(name, handler);
    }
  }
  clearTimeout(tutorial.highlightTimer);
  tutorial.highlight = null;
  tutorial.highlightButton = null;
  tutorial.highlightHandlers = null;
  tutorial.highlightTimer = 0;
  if (restoreFocus && button) button.focus();
}

function tutorialHighlightAnchor(anchor, button) {
  tutorialClearHighlight();
  tutorial.highlight = anchor;
  tutorial.highlightButton = button;
  anchor.classList.add("tour-highlight");

  const clear = () => tutorialClearHighlight();
  const onKey = (event) => {
    if (event.key !== "Escape") clear();
  };
  const handlers = [
    ["pointerdown", clear],
    ["input", clear],
    ["change", clear],
    ["keydown", onKey],
  ];
  for (const [name, handler] of handlers) anchor.addEventListener(name, handler);
  tutorial.highlightHandlers = handlers;
  tutorial.highlightTimer = setTimeout(clear, 8000);
}

async function tutorialShow(step, button) {
  const anchor = document.querySelector(`[data-tour="${step.anchor}"]`);
  if (!anchor) {
    tutorialAnnounce("Ten krok nie jest teraz dostępny.");
    return;
  }

  const sidebar = anchor.closest(".sidebar");
  const menu = document.querySelector("#open-sidebar");
  if (
    sidebar &&
    sidebar.getBoundingClientRect().right <= 1 &&
    menu &&
    menu.offsetParent !== null
  ) {
    menu.click();
    await new Promise((resolve) => setTimeout(resolve, 220));
  }

  const dialog = anchor.closest("dialog");
  if (dialog && !dialog.open) {
    if (dialog.id === "settings") {
      document.querySelector("#open-settings")?.click();
    } else if (dialog.id === "github-dialog") {
      document.querySelector("#open-github")?.click();
    } else {
      dialog.showModal();
    }
    await new Promise((resolve) => setTimeout(resolve, 80));
  }

  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  anchor.scrollIntoView({
    block: "center",
    inline: "nearest",
    behavior: reduce ? "auto" : "smooth",
  });
  anchor.focus({ preventScroll: true });
  tutorialHighlightAnchor(anchor, button);
  tutorialAnnounce(`Podświetlono: ${step.title}.`);
}

export function completeTutorial(id) {
  if (!tutorial.ready || tutorial.done.has(id)) return;
  const step = TUTORIAL_STEPS.find((item) => item.id === id);
  if (!step) return;
  tutorial.done.add(id);
  tutorialWrite();
  tutorialRender();
  const steps = tutorialAvailableSteps();
  const doneCount = steps.filter((item) => tutorial.done.has(item.id)).length;
  let message = `Zrobione: ${step.title}. ${doneCount} z ${steps.length}.`;
  if (steps.length > 0 && doneCount === steps.length) {
    message += " Samouczek ukończony.";
  }
  tutorialAnnounce(message);
  tutorialClearHighlight();
}

export function setGithubAllowed(value) {
  tutorial.githubAllowed = value;
  if (tutorial.ready) tutorialRender();
}

function tutorialSetExpanded(value) {
  tutorial.expanded = Boolean(value);
  tutorialRender();
}

function tutorialSetOpen(open, persist = true) {
  if (!tutorial.ready) return;
  tutorial.open = open;
  if (els.panel) els.panel.hidden = !open;
  if (els.app) els.app.classList.toggle("tutorial-open", open);
  if (els.toggle) els.toggle.setAttribute("aria-expanded", String(open));
  if (open) {
    tutorial.dismissed = false;
    if (persist) tutorialWrite();
    tutorialRender();
  } else {
    tutorial.expanded = false;
    if (els.app) els.app.classList.remove("tutorial-expanded");
    tutorialClearHighlight();
    tutorial.dismissed = true;
    if (persist) tutorialWrite();
  }
}

export function toggleTutorial() {
  if (!tutorial.ready) return;
  tutorialSetOpen(!tutorial.open);
}

export function openTutorial() {
  if (!tutorial.ready) return;
  tutorialSetOpen(true);
}
