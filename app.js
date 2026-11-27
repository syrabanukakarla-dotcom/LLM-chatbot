const fileInput = document.querySelector("#file-input");
const documentList = document.querySelector("#document-list");
const emptyLibrary = document.querySelector("#empty-library");
const docCount = document.querySelector("#doc-count");
const modelStatus = document.querySelector("#model-status");
const chatScroll = document.querySelector("#chat-scroll");
const welcome = document.querySelector("#welcome");
const messages = document.querySelector("#messages");
const chatForm = document.querySelector("#chat-form");
const questionInput = document.querySelector("#question-input");
const sendButton = document.querySelector("#send-button");
const toastRegion = document.querySelector("#toast-region");

let documents = [];
let busy = false;
let pollTimer;

function showToast(message) {
  const toast = document.createElement("div");
  toast.className = "toast";
  toast.textContent = message;
  toastRegion.append(toast);
  window.setTimeout(() => toast.remove(), 6000);
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || `Request failed (${response.status}).`);
  }
  return data;
}

function setModelStatus(status) {
  const dot = document.createElement("span");
  dot.className = `status-dot${status.available && status.chat_model_ready && status.embedding_model_ready ? " ready" : status.available ? "" : " error"}`;
  const text = document.createElement("span");
  if (!status.available) {
    text.textContent = "Ollama is not running";
  } else if (!status.chat_model_ready) {
    text.textContent = `${status.chat_model} is missing`;
  } else if (!status.embedding_model_ready) {
    text.textContent = `${status.embedding_model} needed · ollama pull ${status.embedding_model}`;
  } else {
    text.textContent = `${status.chat_model} · local`;
  }
  modelStatus.replaceChildren(dot, text);
  modelStatus.title = status.error || "";
}

async function loadHealth() {
  try {
    setModelStatus(await api("/api/health"));
  } catch (error) {
    setModelStatus({ available: false, error: error.message });
  }
}

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function renderDocuments() {
  documentList.replaceChildren();
  emptyLibrary.hidden = documents.length > 0;
  docCount.textContent = String(documents.length);

  for (const item of documents) {
    const card = document.createElement("div");
    card.className = "document-card";
    const fileIcon = document.createElement("span");
    fileIcon.className = "file-icon";
    fileIcon.textContent = item.filename.split(".").pop().slice(0, 4);

    const info = document.createElement("div");
    info.className = "document-info";
    const name = document.createElement("div");
    name.className = "document-name";
    name.title = item.filename;
    name.textContent = item.filename;
    const sub = document.createElement("div");
    sub.className = "document-sub";
    const state = document.createElement("span");
    state.className = `doc-state${item.status === "processing" ? " processing" : item.status === "error" ? " error" : ""}`;
    const statusText = item.status === "ready"
      ? `${item.chunk_count} chunks · ${formatSize(item.size)}`
      : item.status === "error"
        ? "Indexing failed"
        : `${item.stage || "queued"}…`;
    sub.append(state, document.createTextNode(statusText));
    if (item.error) card.title = item.error;
    info.append(name, sub);

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "remove-document";
    remove.textContent = "×";
    remove.title = `Remove ${item.filename}`;
    remove.setAttribute("aria-label", `Remove ${item.filename}`);
    remove.addEventListener("click", () => removeDocument(item.id));
    card.append(fileIcon, info, remove);
    documentList.append(card);
  }
}

async function loadDocuments() {
  documents = await api("/api/documents");
  renderDocuments();
  const processing = documents.some((document) => document.status === "processing");
  if (processing && !pollTimer) {
    pollTimer = window.setInterval(async () => {
      try {
        await loadDocuments();
      } catch (error) {
        showToast(error.message);
      }
    }, 1400);
  } else if (!processing && pollTimer) {
    window.clearInterval(pollTimer);
    pollTimer = undefined;
  }
  if (documents.some((document) => document.status === "ready")) {
    welcome.classList.add("hidden");
  }
}

async function uploadFiles(files) {
  if (!files.length) return;
  const body = new FormData();
  for (const file of files) body.append("files", file);
  try {
    await api("/api/documents", { method: "POST", body });
    await loadDocuments();
    fileInput.value = "";
  } catch (error) {
    showToast(error.message);
    fileInput.value = "";
  }
}

async function removeDocument(id) {
  try {
    await api(`/api/documents/${encodeURIComponent(id)}`, { method: "DELETE" });
    await loadDocuments();
    if (!documents.some((document) => document.status === "ready")) {
      welcome.classList.remove("hidden");
    }
  } catch (error) {
    showToast(error.message);
  }
}

function scrollToBottom() {
  requestAnimationFrame(() => { chatScroll.scrollTop = chatScroll.scrollHeight; });
}

function addUserMessage(content) {
  welcome.classList.add("hidden");
  const row = document.createElement("div");
  row.className = "message user";
  const bubble = document.createElement("div");
  bubble.className = "message-content";
  bubble.textContent = content;
  row.append(bubble);
  messages.append(row);
  scrollToBottom();
}

function addAssistantMessage(content, sources = []) {
  const row = document.createElement("div");
  row.className = "message assistant";
  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = "L";
  const body = document.createElement("div");
  body.className = "message-content";
  body.textContent = content;

  if (sources.length) {
    const sourceList = document.createElement("div");
    sourceList.className = "sources";
    const heading = document.createElement("div");
    heading.className = "sources-heading";
    heading.textContent = "Sources";
    sourceList.append(heading);
    for (const source of sources) {
      const card = document.createElement("div");
      card.className = "source-card";
      const label = document.createElement("strong");
      label.textContent = `[${source.label}]`;
      const file = document.createElement("span");
      file.textContent = `${source.filename}${source.page ? ` · p. ${source.page}` : ""}`;
      card.append(label, file);
      const excerpt = document.createElement("div");
      excerpt.className = "source-excerpt";
      excerpt.textContent = source.text;
      sourceList.append(card, excerpt);
    }
    body.append(sourceList);
  }

  row.append(avatar, body);
  messages.append(row);
  scrollToBottom();
}

function addTyping() {
  const row = document.createElement("div");
  row.className = "message assistant";
  row.id = "typing-message";
  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = "L";
  const typing = document.createElement("div");
  typing.className = "typing";
  for (let index = 0; index < 3; index += 1) typing.append(document.createElement("span"));
  row.append(avatar, typing);
  messages.append(row);
  scrollToBottom();
}

function renderHistory(history) {
  messages.replaceChildren();
  if (!history.length) {
    welcome.classList.toggle(
      "hidden",
      documents.some((document) => document.status === "ready"),
    );
    return;
  }
  welcome.classList.add("hidden");
  for (let index = 0; index < history.length; index += 1) {
    const item = history[index];
    if (item.role === "user") addUserMessage(item.content);
    else if (item.role === "assistant") addAssistantMessage(item.content, item.sources || []);
  }
}

async function submitQuestion(question) {
  const value = question.trim();
  if (!value || busy) return;
  busy = true;
  sendButton.disabled = true;
  questionInput.value = "";
  questionInput.style.height = "auto";
  addUserMessage(value);
  addTyping();
  try {
    const answer = await api("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: value }),
    });
    document.querySelector("#typing-message")?.remove();
    addAssistantMessage(answer.content, answer.sources || []);
  } catch (error) {
    document.querySelector("#typing-message")?.remove();
    addAssistantMessage(error.message);
  } finally {
    busy = false;
    sendButton.disabled = false;
    questionInput.focus();
  }
}

fileInput.addEventListener("change", () => uploadFiles([...fileInput.files]));
document.querySelector("#welcome-upload").addEventListener("click", () => fileInput.click());
document.querySelector(".upload-button").addEventListener("keydown", (event) => {
  if (event.key === "Enter" || event.key === " ") fileInput.click();
});
document.querySelectorAll("[data-question]").forEach((button) => {
  button.addEventListener("click", () => {
    questionInput.value = button.dataset.question;
    questionInput.focus();
  });
});
chatForm.addEventListener("submit", (event) => {
  event.preventDefault();
  submitQuestion(questionInput.value);
});
questionInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    chatForm.requestSubmit();
  }
});
questionInput.addEventListener("input", () => {
  questionInput.style.height = "auto";
  questionInput.style.height = `${Math.min(questionInput.scrollHeight, 150)}px`;
});
document.querySelector("#clear-chat").addEventListener("click", async () => {
  try {
    await api("/api/history", { method: "DELETE" });
    renderHistory([]);
  } catch (error) {
    showToast(error.message);
  }
});

Promise.all([loadHealth(), loadDocuments(), api("/api/history").then(renderHistory)])
  .catch((error) => showToast(error.message));
