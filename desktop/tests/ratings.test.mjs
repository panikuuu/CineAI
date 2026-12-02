import assert from "node:assert/strict";
import test from "node:test";
import { isCompleteRating, personalScore, ratingTotal } from "../src/ratings.ts";

const scores = (story, acting, direction, visual_sound, atmosphere) => ({
  story, acting, direction, visual_sound, atmosphere,
});

test("personal rating shows the arithmetic mean of all five criteria", () => {
  const examples = [
    [[5, 5, 5, 1, 5], 4.2],
    [[8, 7, 9, 6, 8], 7.6],
    [[10, 10, 10, 10, 1], 8.2],
    [[10, 10, 10, 10, 10], 10],
    [[1, 1, 1, 1, 1], 1],
  ];
  for (const [values, expected] of examples) assert.equal(ratingTotal(scores(...values)), expected);
  assert.equal(personalScore(ratingTotal(scores(8, 7, 9, 6, 8))), "7.6 / 10");
});

test("preview waits for five explicitly chosen integers", () => {
  const complete = scores(8, 7, 9, 6, 8);
  assert.equal(isCompleteRating(complete), true);
  for (const invalid of [undefined, "8", true, 7.5, 0, 11]) {
    assert.equal(isCompleteRating({ ...complete, atmosphere: invalid }), false);
  }
});
