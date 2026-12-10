const form = document.querySelector("#form");
const input = document.querySelector("#message");
const send = document.querySelector("#send");
const status = document.querySelector("#status");
const messages = document.querySelector("#messages");

const FALLBACK = "Asystent chwilowo niedostępny. Spróbuj ponownie za chwilę.";

function addMessage(role, text) {
  const article = document.createElement("article");
  article.className = `msg ${role}`;
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  const paragraph = document.createElement("p");
  paragraph.textContent = text;
  bubble.append(paragraph);
  article.append(bubble);
  messages.append(article);
  article.scrollIntoView({ block: "end", behavior: "smooth" });
}

function setBusy(busy) {
  send.disabled = busy;
  input.disabled = busy;
  send.textContent = busy ? "Czekam…" : "Wyślij";
}

function setStatus(text) {
  status.textContent = text;
}

async function ask(text) {
  const clean = text.trim();
  if (!clean) return;

  addMessage("user", clean);
  input.value = "";
  setStatus("");
  setBusy(true);

  try {
    const response = await fetch("/v1/demo/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: clean }),
    });
    if (!response.ok) {
      setStatus(FALLBACK);
      return;
    }
    const data = await response.json();
    if (typeof data.reply !== "string" || !data.reply.trim()) {
      setStatus(FALLBACK);
      return;
    }
    addMessage("assistant", data.reply);
  } catch {
    setStatus(FALLBACK);
  } finally {
    setBusy(false);
    input.focus();
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  ask(input.value);
});

input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    form.requestSubmit();
  }
});
