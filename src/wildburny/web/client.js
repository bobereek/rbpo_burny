const errors = {
  401: "Сессия истекла. Войдите снова.",
  403: "У вас нет прав на это действие.",
  404: "Заявка недоступна.",
  409: "Заявка уже изменилась. Обновите данные.",
  422: "Проверьте значения полей.",
  503: "Сервис временно недоступен. Попробуйте позже.",
};

async function send(path, body, token, signal) {
  const headers = { Accept: "application/json" };
  const options = {
    headers, cache: "no-store", redirect: "error", credentials: "omit",
    signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
  };
  if (token) headers.Authorization = "Bearer " + token;
  if (body !== undefined) {
    options.method = "POST";
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch("/api" + path, options);
    if (response.ok) return await response.json();
  } catch {
    signal.throwIfAborted();
    if (body !== undefined && path !== "/login") {
      const target = path === "/requests" ? "список заявок" : "карточку заявки";
      throw new Error("Ответ не получен. Перед повторной отправкой обновите " + target + ".");
    }
    throw new Error("Сервер не отвечает. Проверьте соединение и обновите данные.");
  }
  const message = path === "/login" && response.status === 401
    ? "Неверный логин или пароль."
    : errors[response.status] || "Не удалось выполнить запрос. Попробуйте ещё раз.";
  throw Object.assign(new Error(message), { status: response.status });
}

export function createSession(onExpire) {
  const controller = new AbortController();
  const { signal } = controller;
  let token;
  let timer;

  function close() {
    clearTimeout(timer);
    controller.abort();
    token = undefined;
  }

  function expire() {
    if (signal.aborted) return;
    close();
    onExpire(errors[401]);
  }

  async function login(username, password) {
    signal.throwIfAborted();
    const result = await send("/login", { username, password }, undefined, signal);
    signal.throwIfAborted();
    token = result.access_token;
    timer = setTimeout(expire, 15 * 60 * 1000);
    return result.user;
  }

  async function api(path, body) {
    signal.throwIfAborted();
    try {
      const result = await send(path, body, token, signal);
      signal.throwIfAborted();
      return result;
    } catch (error) {
      if (error.status === 401) expire();
      throw error;
    }
  }

  return { login, api, close, signal };
}
