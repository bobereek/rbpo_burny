import { el, icon } from "./ui.js";

function availableAction(row, user) {
  if (user.role === "manager" && row.status === "SUBMITTED"
      && user.department_id != null && user.department_id === row.department_id) {
    return "approve";
  }
  if (user.role === "buyer" && row.status === "APPROVED") return "order";
  if (user.role === "buyer" && row.status === "ORDERED") return "complete";
  return null;
}

const captions = {
  approve: "Одобрить",
  reject: "Подтвердить отклонение",
  order: "Оформить заказ",
  complete: "Завершить закупку",
};

export function actionPanel(row, user, submit) {
  let command = availableAction(row, user);
  if (!command) return null;

  const form = el("form", "workflow");
  form.noValidate = true;
  const actions = el("div", "workflow-actions");
  const error = el("p", "error");
  error.setAttribute("role", "alert");
  error.id = "workflow-error";
  let input;
  let locked = false;

  function render() {
    input = null;
    error.textContent = "";
    form.replaceChildren();
    if (command === "reject" || command === "order") {
      const rejecting = command === "reject";
      const field = el("label", "field");
      const title = el("span", "", rejecting ? "Причина отклонения" : "Номер заказа");
      input = el(rejecting ? "textarea" : "input");
      input.name = rejecting ? "reason" : "order_number";
      input.maxLength = rejecting ? 1000 : 128;
      input.required = true;
      input.setAttribute("aria-describedby", error.id);
      input.addEventListener("input", () => {
        if (input.hasAttribute("aria-invalid")) {
          input.removeAttribute("aria-invalid");
          error.textContent = "";
        }
      });
      title.append(el("small", "muted", "до " + input.maxLength + " символов"));
      field.append(title, input);
      form.append(field);
    }

    const primary = el("button", command === "reject" ? "btn danger" : "btn primary", captions[command]);
    primary.type = "submit";
    if (command !== "reject") primary.prepend(icon(command === "order" ? "box" : "check", 18));
    actions.replaceChildren(primary);
    if (command === "approve" || command === "reject") {
      const toggle = el("button", "btn", command === "approve" ? "Отклонить" : "Отмена");
      toggle.type = "button";
      toggle.addEventListener("click", () => {
        command = command === "approve" ? "reject" : "approve";
        render();
        (input || actions.lastElementChild).focus();
      });
      actions.append(toggle);
    }
    form.append(error, actions);
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (locked) return;
    const body = {};
    if (input) {
      const value = input.value.trim();
      if (!value || value.length > input.maxLength) {
        error.textContent = value
          ? "Введите не более " + input.maxLength + " символов."
          : command === "reject" ? "Укажите причину отклонения." : "Введите номер заказа.";
        input.setAttribute("aria-invalid", "true");
        input.focus();
        return;
      }
      body[input.name] = value;
    }
    locked = true;
    error.textContent = "";
    form.setAttribute("aria-busy", "true");
    for (const control of form.elements) control.disabled = true;
    try {
      await submit(command, body);
    } catch (failure) {
      locked = failure.status === 409;
      for (const control of form.elements) control.disabled = locked;
      form.removeAttribute("aria-busy");
      error.textContent = failure.message;
      if (failure.status === 422 && input) {
        input.setAttribute("aria-invalid", "true");
        input.focus();
      }
    }
  });

  render();
  return form;
}
