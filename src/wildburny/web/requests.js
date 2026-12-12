import { el, icon } from "./ui.js";
import { actionPanel } from "./workflow.js";

const statuses = {
  SUBMITTED: "На согласовании",
  APPROVED: "Одобрена",
  REJECTED: "Отклонена",
  ORDERED: "Заказана",
  COMPLETED: "Завершена",
};

const actions = {
  SUBMIT: "Заявка отправлена",
  APPROVE: "Заявка одобрена",
  REJECT: "Заявка отклонена",
  PLACE_ORDER: "Заказ оформлен",
  COMPLETE: "Закупка завершена",
};

const date = new Intl.DateTimeFormat("ru", { day: "numeric", month: "short", year: "numeric" });
const timestamp = new Intl.DateTimeFormat("ru", { dateStyle: "medium", timeStyle: "short" });

export function parseKopecks(value) {
  const parts = /^(\d+)(?:[.,](\d{1,2}))?$/.exec(value);
  if (!parts) return null;
  const amount = Number(parts[1] + (parts[2] || "").padEnd(2, "0"));
  return Number.isSafeInteger(amount) && amount > 0 ? amount : null;
}

function money(value) {
  const digits = String(value).padStart(3, "0");
  const fraction = digits.slice(-2);
  return Number(digits.slice(0, -2)).toLocaleString("ru") + (fraction === "00" ? "" : "," + fraction) + " ₽";
}

function button(label, name, click, classes = "btn") {
  const node = el("button", classes);
  node.type = "button";
  if (name) node.append(icon(name));
  if (classes === "icon-btn") {
    node.title = label;
    node.setAttribute("aria-label", label);
  } else node.append(label);
  node.onclick = click;
  return node;
}

function badge(status) {
  return el("span", "req-status " + status, statuses[status]);
}

function sheet(root, title) {
  const dialog = el("dialog", "req-sheet");
  dialog.setAttribute("aria-label", title);
  const header = el("header", "req-header");
  const close = button("Закрыть", "close", () => dialog.close(), "icon-btn");
  const content = el("div", "req-content");
  header.append(el("h2", "", title), close);
  dialog.append(header, content);
  dialog.onclose = () => dialog.remove();
  dialog.oncancel = event => {
    if (close.disabled) event.preventDefault();
  };
  root.append(dialog);
  return { dialog, header, close, content };
}

function createForm(root, api, saved) {
  const { dialog, content, close } = sheet(root, "Новая заявка");
  const form = el("form", "req-form");
  function field(name, label, placeholder, { multiline, maxLength, inputMode }) {
    const wrapper = el("label", inputMode ? "field req-number" : "field");
    const input = el(multiline ? "textarea" : "input");
    input.name = name;
    if (inputMode) input.inputMode = inputMode;
    input.required = true;
    input.placeholder = placeholder;
    if (maxLength) input.maxLength = maxLength;
    input.oninput = () => input.setCustomValidity("");
    wrapper.append(el("span", "", label), input);
    form.append(wrapper);
    return input;
  }
  const longText = { multiline: true, maxLength: 2000 };
  const title = field("title", "Название", "Например, офисные кресла", { maxLength: 160 });
  const description = field("description", "Описание", "Характеристики и требования к покупке", longText);
  const quantity = field("quantity", "Количество, шт.", "1", { inputMode: "numeric" });
  const amount = field("amount_kopecks", "Общая сумма, ₽", "12500,00", { inputMode: "decimal" });
  const justification = field("justification", "Обоснование", "Для чего нужна покупка", longText);
  const error = el("p", "error");
  error.setAttribute("role", "alert");
  const send = el("button", "btn primary", "Отправить на согласование");
  send.append(icon("arrow", 18));
  form.append(error, send);
  content.append(form);
  form.onsubmit = async event => {
    event.preventDefault();
    if (send.disabled) return;
    for (const input of [title, description, justification]) {
      if (!input.value.trim()) input.setCustomValidity("Заполните поле.");
    }
    const count = Number(quantity.value);
    if (!/^\d+$/.test(quantity.value) || !Number.isSafeInteger(count) || count < 1) {
      quantity.setCustomValidity("Укажите положительное целое количество.");
    }
    const kopecks = parseKopecks(amount.value);
    if (kopecks === null) {
      amount.setCustomValidity("Укажите сумму от 0,01 до 90 071 992 547 409,91 ₽.");
    }
    if (!form.reportValidity()) return;
    error.textContent = "";
    send.disabled = close.disabled = true;
    try {
      await api("/requests", {
        title: title.value.trim(), description: description.value.trim(),
        quantity: count, amount_kopecks: kopecks, justification: justification.value.trim(),
      });
    } catch (reason) {
      error.textContent = reason.message;
      send.disabled = close.disabled = false;
      return;
    }
    dialog.close();
    saved();
  };
  dialog.showModal();
  title.focus();
}

export async function readRequest(api, path) {
  for (let attempt = 0; attempt < 2; attempt++) {
    const [row, events] = await Promise.all([api(path), api(path + "/history")]);
    const last = events.at(-1);
    if (last && row.version === events.length && last.request_id === row.id
        && last.to_status === row.status && last.order_number === row.order_number) {
      return { row, events };
    }
  }
  throw new Error("Заявка изменилась во время загрузки. Обновите заявку.");
}

function details(row, events, user, submit) {
  const section = el("section", "req-details");
  const facts = el("dl");
  function fact(name, value) {
    const pair = el("div");
    pair.append(el("dt", "muted", name), el("dd", "", value));
    facts.append(pair);
  }
  fact("Общая сумма", money(row.amount_kopecks));
  fact("Количество", row.quantity.toLocaleString("ru") + " шт.");
  fact("Автор", row.author_id === user.id ? "Вы" : "Сотрудник №" + row.author_id);
  fact("Отдел", "№" + row.department_id);
  if (row.order_number) fact("Номер заказа", row.order_number);
  section.append(badge(row.status), el("h2", "", row.title), facts);
  for (const [label, value] of [["Описание", row.description], ["Обоснование", row.justification]]) {
    section.append(el("h3", "", label), el("p", "", value));
  }
  const panel = actionPanel(row, user, submit);
  if (panel) section.append(panel);
  const timeline = el("ol", "req-history");
  for (const event of events) {
    const item = el("li");
    const by = event.actor_id === user.id ? "Вы" : "Пользователь №" + event.actor_id;
    item.append(el("strong", "", actions[event.action]),
      el("div", "muted", timestamp.format(new Date(event.occurred_at)) + " · " + by));
    if (event.reason) item.append(el("p", "", "Причина отклонения — " + event.reason));
    if (event.order_number) item.append(el("p", "", "Заказ №" + event.order_number));
    timeline.append(item);
  }
  section.append(el("h3", "", "История заявки"), timeline);
  return section;
}

export function mountWorkspace(root, { user, api, signal, notify }) {
  const header = el("div", "req-header");
  const titles = { employee: "Мои заявки", manager: "Заявки отдела", buyer: "Закупки" };
  header.append(el("h1", "", titles[user.role]));
  const toolbar = el("div", "req-tools");
  const search = el("input");
  search.type = "search";
  search.placeholder = "Название или номер заказа";
  search.setAttribute("aria-label", "Поиск по названию или номеру заказа");
  const box = el("div", "req-search");
  box.append(icon("search"), search);
  const filter = el("select");
  filter.setAttribute("aria-label", "Статус заявки");
  filter.add(new Option("Все статусы", ""));
  for (const [value, name] of Object.entries(statuses)) {
    if (user.role !== "buyer" || !["SUBMITTED", "REJECTED"].includes(value)) {
      filter.add(new Option(name, value));
    }
  }
  const refresh = button("Обновить список", "refresh", reload, "icon-btn");
  toolbar.append(box, filter, refresh);
  const list = el("div", "req-list");
  const counter = el("span", "req-count");
  counter.setAttribute("role", "status");
  header.firstChild.append(counter);
  if (user.role === "employee") {
    header.append(button("Новая заявка", "plus", () => createForm(root, api, () => {
      search.value = filter.value = "";
      notify("Заявка отправлена на согласование");
      reload();
    }), "btn primary"));
  }
  root.append(header, toolbar, list);
  let rows;
  let revision = 0;

  function message(title, hint, glyph) {
    const state = el("div", "req-empty");
    state.append(icon(glyph, 32), el("h3", "", title), el("p", "muted", hint));
    list.replaceChildren(state);
    return state;
  }

  function render() {
    if (!rows) return;
    const term = search.value.toLowerCase().trim();
    const matches = rows.filter(row => (!filter.value || filter.value === row.status)
      && [row.title, row.order_number].some(text => text?.toLowerCase().includes(term)));
    counter.textContent = matches.length;
    if (!rows.length) {
      const hint = user.role === "employee" ? "Создайте первую заявку на закупку."
        : user.role === "buyer" ? "Здесь появятся одобренные заявки." : "Здесь появятся заявки сотрудников отдела.";
      message("Заявок пока нет", hint, "box");
      return;
    }
    if (!matches.length) {
      message("Ничего не найдено", "Попробуйте другое название или статус.", "search")
        .append(button("Сбросить фильтры", "", () => {
          search.value = filter.value = "";
          search.focus();
          render();
        }));
      return;
    }
    const labels = el("div", "req-grid req-labels");
    for (const name of ["Заявка", "Создана", "Статус", "Сумма"]) labels.append(el("span", "", name));
    list.replaceChildren(labels);
    for (const row of matches) {
      const item = button("", "", () => openRequest(row.id), "req-grid req-row");
      item.dataset.id = row.id;
      const summary = el("span", "req-summary");
      summary.append(el("strong", "", row.title), el("span", "muted",
        row.quantity.toLocaleString("ru") + " шт." + (row.order_number ? " · Заказ №" + row.order_number : "")));
      item.append(summary, el("span", "req-date muted", date.format(new Date(row.created_at))),
        badge(row.status), el("strong", "req-money", money(row.amount_kopecks)), icon("right", 17));
      list.append(item);
    }
  }

  async function reload() {
    const current = ++revision;
    rows = null;
    counter.textContent = "";
    message("Загружаем заявки…", "", "clock");
    try {
      const result = await api("/requests");
      if (current !== revision || signal.aborted) return;
      rows = result;
      render();
    } catch (error) {
      if (current === revision && !signal.aborted) message("Список недоступен", error.message, "file");
    }
  }

  function openRequest(id) {
    const path = "/requests/" + id;
    const { dialog, content, header, close } = sheet(root, "Карточка заявки");
    const update = button("Обновить заявку", "refresh", () => {
      load();
      reload();
    }, "icon-btn");
    dialog.addEventListener("close", () => {
      if (signal.aborted || document.activeElement !== document.body) return;
      const item = list.querySelector('[data-id="' + CSS.escape(id) + '"]');
      (item || refresh).focus();
    });
    header.insertBefore(update, close);
    dialog.showModal();

    async function submit(command, body) {
      close.disabled = update.disabled = true;
      try {
        await api(path + "/" + command, body);
      } catch (error) {
        close.disabled = update.disabled = false;
        if ([403, 404].includes(error.status)) {
          content.replaceChildren(el("p", "error", error.message));
          reload();
        }
        throw error;
      }
      close.disabled = false;
      await Promise.all([load("Изменения сохранены"), reload()]);
    }

    async function load(success) {
      update.disabled = true;
      close.focus();
      dialog.scrollTop = 0;
      content.replaceChildren(el("p", "muted", "Загружаем заявку…"));
      try {
        const { row, events } = await readRequest(api, path);
        if (!dialog.open || signal.aborted) return;
        content.replaceChildren(details(row, events, user, submit));
      } catch (error) {
        if (signal.aborted || !dialog.open) return;
        content.replaceChildren(el("p", "error", error.message));
        if ([403, 404].includes(error.status)) reload();
      } finally {
        if (success) {
          const notice = el("p", "req-success", success);
          notice.setAttribute("role", "status");
          content.prepend(notice);
        }
        update.disabled = false;
      }
    }
    load();
  }

  search.oninput = filter.onchange = render;
  reload();
}
