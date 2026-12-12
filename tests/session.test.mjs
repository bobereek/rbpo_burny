import assert from "node:assert/strict";
import test from "node:test";

import { createSession } from "../src/wildburny/web/client.js";

function session(t, onExpire = assert.fail) {
  const current = createSession(onExpire);
  t.after(current.close);
  return current;
}

function signedIn(role) {
  return Response.json({ user: { role }, access_token: role + "-token" });
}

test("logout aborts a pending request and discards a late response after a role change", async t => {
  let finish;
  let signal;
  t.mock.method(globalThis, "fetch", (path, options) => {
    if (path === "/api/login") return signedIn(JSON.parse(options.body).username);
    if (signal) {
      assert.equal(options.headers.Authorization, "Bearer buyer-token");
      return Response.json([]);
    }
    assert.equal(options.headers.Authorization, "Bearer employee-token");
    signal = options.signal;
    return new Promise(resolve => { finish = resolve; });
  });
  const employee = session(t);
  await employee.login("employee", "password");
  const pending = employee.api("/requests");
  assert.equal(signal.aborted, false);
  employee.close();
  assert.equal(signal.aborted, true);

  const buyer = session(t);
  await buyer.login("buyer", "password");
  finish(Response.json([{ status: "SUBMITTED" }]));
  await assert.rejects(pending, { name: "AbortError" });
  assert.deepEqual(await buyer.api("/requests"), []);
});

test("concurrent protected 401 responses expire the session once", async t => {
  t.mock.method(globalThis, "fetch", path =>
    path === "/api/login" ? signedIn("employee") : new Response(null, { status: 401 })
  );
  const expired = t.mock.fn();
  const current = session(t, expired);
  await current.login("employee", "password");
  await Promise.all([
    assert.rejects(current.api("/requests"), { status: 401 }),
    assert.rejects(current.api("/me"), { status: 401 }),
  ]);
  assert.equal(current.signal.aborted, true);
  assert.equal(expired.mock.callCount(), 1);
});

test("a login 401 allows another attempt", async t => {
  const fetch = t.mock.method(globalThis, "fetch", () => signedIn("manager"));
  fetch.mock.mockImplementationOnce(() => new Response(null, { status: 401 }));
  const current = session(t);
  await assert.rejects(current.login("manager", "wrong"), { status: 401 });
  assert.equal(current.signal.aborted, false);
  assert.deepEqual(await current.login("manager", "password"), { role: "manager" });
});

test("closed sessions never call fetch", async t => {
  const fetch = t.mock.method(globalThis, "fetch", () => signedIn("employee"));
  const current = session(t);
  current.close();
  await assert.rejects(current.api("/requests"), { name: "AbortError" });
  await assert.rejects(current.login("employee", "password"), { name: "AbortError" });
  assert.equal(fetch.mock.callCount(), 0);
});
