import { brand, el, icon } from "./ui.js";

const roles = { employee: "Сотрудник", manager: "Руководитель", buyer: "Закупщик" };

export function identity(user, onLogout) {
  const account = el("div", "auth-account");
  const avatar = el("span", "auth-avatar");
  avatar.append(icon("user", 18));

  const details = el("div", "auth-details");
  const role = roles[user.role];
  details.append(el("strong", "", user.display_name));
  if (role && user.display_name !== role) details.append(el("span", "muted", role));

  const logout = el("button", "btn ghost auth-logout");
  logout.type = "button";
  logout.setAttribute("aria-label", "Выйти");
  logout.append(icon("logout", 18), el("span", "", "Выйти"));
  logout.addEventListener("click", onLogout);
  account.append(avatar, details, logout);
  return account;
}

function intro() {
  const panel = el("div", "auth-intro");
  const title = el("p", "auth-title", "Заявки ");
  title.append(el("span", "", "на закупку"));
  const image = el("img", "auth-parcels");
  image.src = "/assets/parcels.svg";
  image.alt = "";
  panel.append(brand(), title, image);
  return panel;
}

function field(name, text) {
  const secret = name === "password";
  const group = el("div", "field");
  const label = el("label", "", text);
  const control = el("div", "auth-control");
  const input = el("input");
  label.htmlFor = input.id = "auth-" + name;
  input.name = name;
  input.type = secret ? "password" : "text";
  input.autocomplete = secret ? "current-password" : "username";
  input.maxLength = secret ? 1024 : 128;
  input.autocapitalize = "none";
  input.spellcheck = false;
  input.required = true;
  control.append(icon(secret ? "lock" : "user"), input);
  group.append(label, control);
  return { group, control, input };
}

function passwordToggle(input) {
  const toggle = el("button", "icon-btn auth-toggle");
  toggle.type = "button";
  toggle.setAttribute("aria-controls", input.id);
  function reveal(visible) {
    input.type = visible ? "text" : "password";
    toggle.setAttribute("aria-label", visible ? "Скрыть пароль" : "Показать пароль");
    toggle.replaceChildren(icon(visible ? "eyeOff" : "eye"));
  }
  reveal(false);
  toggle.addEventListener("click", () => reveal(input.type === "password"));
  return toggle;
}

export function renderLogin(root, onLogin, message = "") {
  const screen = el("div", "auth-screen");
  const form = el("form", "auth-form");
  form.method = "post";
  const heading = el("h1", "", "Вход в систему");
  const username = field("username", "Логин");
  const password = field("password", "Пароль");
  password.control.append(passwordToggle(password.input));

  const error = el("p", "error", message);
  error.id = "auth-error";
  error.setAttribute("role", "alert");
  form.setAttribute("aria-describedby", error.id);
  const submit = el("button", "btn primary auth-submit");
  submit.type = "submit";
  const caption = el("span", "", "Войти");
  submit.append(caption, icon("arrow"));
  form.append(heading, username.group, password.group, error, submit);

  form.addEventListener("input", () => {
    error.textContent = "";
  });
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (submit.disabled) return;
    const login = username.input.value.trim();
    if (!login) {
      error.textContent = "Введите логин.";
      username.input.focus();
      return;
    }
    error.textContent = "";
    submit.disabled = true;
    caption.textContent = "Входим…";
    try {
      await onLogin(login, password.input.value);
      password.input.value = "";
    } catch (failure) {
      submit.disabled = false;
      caption.textContent = "Войти";
      error.textContent = failure.message;
      if (failure.status === 401) {
        password.input.focus();
        password.input.select();
      }
    }
  });

  screen.append(intro(), form);
  root.replaceChildren(screen);
}
