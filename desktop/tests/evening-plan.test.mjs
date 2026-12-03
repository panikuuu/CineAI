import assert from "node:assert/strict";
import test from "node:test";
import { changeEvening, emptyEvening, localDay, readEvening } from "../src/evening-plan.ts";

const evening = localDay(new Date(2026, 10, 29, 23, 59));
const tomorrow = localDay(new Date(2026, 10, 30));
const movie = (id) => ({ id, title: `Фильм ${id}` });
const add = (plan, id) => changeEvening(plan, { type: "toggle", movie: movie(id) });

test("chooses and replaces one of at most three distinct films", () => {
  let plan = [1, 2, 3].reduce(add, emptyEvening(evening));
  assert.equal(add(plan, 4), plan);
  assert.equal(changeEvening(plan, { type: "choose", id: 4 }), plan);
  plan = changeEvening(plan, { type: "choose", id: 1 });
  plan = changeEvening(plan, { type: "choose", id: 2 });
  assert.equal(plan.chosen, 2);
  plan = add(plan, 2);
  assert.equal(plan.chosen, null);
  assert.deepEqual(plan.films.map((item) => item.id), [1, 3]);
});

test("keeps an evening after reopening and clears it at the next local day", () => {
  const plan = changeEvening(add(emptyEvening(evening), 1), { type: "choose", id: 1 });
  const saved = JSON.stringify(plan);
  assert.deepEqual(readEvening(saved, evening), plan);
  assert.deepEqual(readEvening(saved, tomorrow), emptyEvening(tomorrow));
  assert.deepEqual(readEvening("{invalid", evening), emptyEvening(evening));
});

test("selects a match from outside the queue and requires a replacement when full", () => {
  const pick = (plan, id, replaceId) => changeEvening(plan, { type: "chooseNew", movie: movie(id), replaceId });
  const chosen = pick(emptyEvening(evening), 1);
  assert.equal(chosen.chosen, 1);
  const full = [2, 3].reduce(add, chosen);
  assert.equal(pick(full, 4), full);
  assert.equal(pick(full, 4, 99), full);
  const replaced = pick(full, 4, 1);
  assert.equal(replaced.chosen, 4);
  assert.deepEqual(replaced.films.map((item) => item.id), [2, 3, 4]);
  assert.equal(pick(replaced, 3).chosen, 3);
});
