import assert from "node:assert/strict";
import test from "node:test";
import { parseKopecks, readRequest } from "../src/wildburny/web/requests.js";

test("Точный перевод рублей в копейки", () => {
  for (const [input, expected] of [
    ["12", 1200], ["1,2", 120], ["0.29", 29], ["0,01", 1], ["90071992547409,91", Number.MAX_SAFE_INTEGER],
  ]) assert.equal(parseKopecks(input), expected);
  for (const input of ["", "0", "0,00", "-1", "1.005", "1e2", "1,", "90071992547409.92"]) {
    assert.equal(parseKopecks(input), null);
  }
});

const path = "/requests/1";
const row = { id: "1", version: 2, status: "APPROVED", order_number: null };
const events = [
  { request_id: "1", to_status: "SUBMITTED", order_number: null },
  { request_id: "1", to_status: "APPROVED", order_number: null },
];

test("Повторное чтение после одобрения между запросами", async () => {
  const history = [events.slice(0, 1), events];
  const api = async url => url === path ? row : history.shift();
  assert.deepEqual(await readRequest(api, path), { row, events });
});

test("После двух расхождений карточка не отображается", async () => {
  let reads = 0;
  const api = async url => {
    reads++;
    return url === path ? { ...row, status: "REJECTED" } : events;
  };
  await assert.rejects(readRequest(api, path), /Обновите заявку/);
  assert.equal(reads, 4);
});
