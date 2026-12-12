import { el, brand } from "./ui.js";
import { renderLogin, identity } from "./auth.js";
import { createSession } from "./client.js";
import { mountWorkspace } from "./requests.js";

const root = document.querySelector("#app");
const toast = document.querySelector("#toast");
let session;
let dismiss;

function showLogin(message = "") {
  session?.close();
  clearTimeout(dismiss);
  toast.replaceChildren();
  root.replaceChildren();
  document.title = "Вход · WildBurny";
  const current = createSession(showLogin);
  session = current;
  renderLogin(root, async (username, password) => {
    const user = await current.login(username, password);
    if (!current.signal.aborted) showWorkspace(user, current);
  }, message);
}

function showWorkspace(user, current) {
  document.title = "Заявки на закупку · WildBurny";
  const header = el("header", "topbar");
  const inner = el("div", "topbar-inner");
  inner.append(brand(), identity(user, () => showLogin()));
  header.append(inner);
  const main = el("main", "workspace");
  root.replaceChildren(header, main);

  const notify = (message) => {
    if (current.signal.aborted) return;
    clearTimeout(dismiss);
    toast.textContent = message;
    dismiss = setTimeout(() => toast.replaceChildren(), 3600);
  };
  mountWorkspace(main, { user, api: current.api, signal: current.signal, notify });
}

window.addEventListener("pagehide", () => session?.close());
window.addEventListener("pageshow", (event) => {
  if (event.persisted) showLogin();
});
showLogin();
