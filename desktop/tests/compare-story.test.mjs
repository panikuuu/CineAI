import assert from "node:assert/strict";
import { test } from "node:test";
import { axisDifference, questions, quizDecision } from "../src/compare-story.ts";

function signal(score, confidence = 0.88, uncertainty = 0.09) {
  return { score, confidence, uncertainty, evidence: [] };
}

function profile(id, scores, confidence) {
  return {
    id,
    facets: [],
    metrics: Object.fromEntries(questions.map(({ id: metric }, i) => [metric, signal(scores[i], confidence)])),
  };
}

test("unilateral, weak or close evidence does not tilt a scale", () => {
  assert.equal(axisDifference(signal(0.8), undefined), null);
  assert.equal(axisDifference(signal(0.12, 0.22), signal(0.8)), null);
  assert.equal(axisDifference(signal(0.32), signal(0.41, 0.75, 0.23)), 0);
  assert(axisDifference(signal(0.12), signal(0.8)) > 0);
  assert(axisDifference(signal(0.8), signal(0.12)) < 0);
});

test("a film is scored by closeness to a neutral preference", () => {
  const first = profile(1, [0.35, 0.7, 0.8, 0.5]);
  const second = profile(2, [0.75, 0.75, 0.7, 0.55]);
  assert.equal(quizDecision(first, second, [2, null, null, null]).winner, 2);
  assert.equal(quizDecision(first, second, [0, null, null, null]).winner, 1);
  assert.equal(quizDecision(first, second, [null, 2, null, null]).winner, undefined);
  assert.equal(quizDecision(second, first, [2, null, null, null]).winner, 2);
});

test("a pair with missing evidence stays undecided even with a strong single profile", () => {
  const first = profile(1, [0.9, 0.9, 0.9, 0.9]);
  const weak = profile(2, [0.1, 0.1, 0.1, 0.1], 0.3);
  assert.deepEqual(quizDecision(first, undefined, [2, 2, 2, 2]), { winner: undefined, compared: 0, reasons: [] });
  assert.deepEqual(quizDecision(first, weak, [2, 2, 2, 2]), { winner: undefined, compared: 0, reasons: [] });
  assert.deepEqual(quizDecision(first, weak, [null, null, null, null]), { winner: undefined, compared: 0, reasons: [] });
});
