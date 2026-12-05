import assert from "node:assert/strict";
import { test } from "node:test";
import { axisDifference, comparisonQuestions, quizDecision, storyAxes } from "../src/compare-story.ts";

function signal(score, confidence = 0.88, uncertainty = 0.09) {
  return { score, confidence, uncertainty, evidence: [] };
}

function film(id, genres = "Драма") {
  return { id, genres };
}

function facet(key, criterion, confidence = 0.88) {
  return { key, criterion, confidence, label: key };
}

function profile(id, scores = [], confidence, cinematic_facets = []) {
  return {
    id,
    facets: [],
    cinematic_facets,
    metrics: Object.fromEntries(storyAxes.map(({ id: metric }, i) => [metric, signal(scores[i], confidence)])),
  };
}

test("unilateral, weak or close evidence does not tilt a scale", () => {
  assert.equal(axisDifference(signal(0.8), undefined), null);
  assert.equal(axisDifference(signal(0.12, 0.22), signal(0.8)), null);
  assert.equal(axisDifference(signal(0.32), signal(0.41, 0.75, 0.23)), 0);
  assert(axisDifference(signal(0.12), signal(0.8)) > 0);
  assert(axisDifference(signal(0.8), signal(0.12)) < 0);
});

test("only clearly differing, supported scales generate quantitative questions", () => {
  const first = profile(1, [0.35, 0.7, 0.8, 0.5]);
  const second = profile(2, [0.75, 0.75, 0.7, 0.55]);
  const questions = comparisonQuestions([film(1), film(2)], [first, second]);
  assert.deepEqual(questions.map(({ id }) => id), ["depth"]);
  assert.equal(quizDecision([1, 2], questions, [1]).winner, 2);
  assert.equal(quizDecision([1, 2], questions, [0]).winner, 1);
  assert.equal(quizDecision([1, 2], questions, [null]).winner, undefined);
  assert.equal(quizDecision([2, 1], comparisonQuestions([film(2), film(1)], [second, first]), [1]).winner, 2);
  assert.deepEqual(comparisonQuestions([film(1, "Фантастика"), film(2, "Криминал")], [first, second]).map(({ id }) => id),
    ["genre", "depth"]);
});

test("a pair with missing evidence stays undecided even with a strong single profile", () => {
  const first = profile(1, [0.9, 0.9, 0.9, 0.9]);
  const weak = profile(2, [0.1, 0.1, 0.1, 0.1], 0.3);
  assert.deepEqual(comparisonQuestions([film(1), film(2)], [first, undefined]), []);
  assert.deepEqual(comparisonQuestions([film(1), film(2)], [first, weak]), []);
  assert.deepEqual(quizDecision([1, 2], [], [0]), { winner: undefined, compared: 0, reasons: [] });
});

test("two distinct pairs generate different evidence-backed themes and keep choices stable under reversal", () => {
  const first = profile(1, [], undefined, [facet("heist_story", "story"), facet("tense", "atmosphere"), facet("turns", "story", 0.99)]);
  const second = profile(2, [], undefined, [facet("road_story", "story"), facet("warm", "atmosphere")]);
  const unrelated = profile(3, [], undefined, [facet("animation_style", "visual_sound"), facet("chamber", "direction")]);
  const fourth = profile(4, [], undefined, [facet("music_in_story", "visual_sound"), facet("long_takes", "direction")]);
  const pair = comparisonQuestions([film(1), film(2)], [first, second]);
  assert.deepEqual(pair.map(({ id }) => id), ["story", "atmosphere"]);
  const labels = ({ options }) => options.map(({ label }) => label);
  assert.deepEqual(labels(pair[0]), ["Подготовка ограбления", "Путешествие в дороге"]);
  assert.deepEqual(comparisonQuestions([film(3), film(4)], [unrelated, fourth]).map(({ id }) => id), ["direction", "visual_sound"]);
  const reverse = comparisonQuestions([film(2), film(1)], [second, first]);
  assert.deepEqual(pair.map(labels), reverse.map(labels));
  assert.equal(quizDecision([1, 2], pair, [0]).winner, 1);
  assert.equal(quizDecision([2, 1], reverse, [0]).winner, 1);
  const opposite = labels(pair[1]).indexOf("В тёплое, жизнеутверждающее настроение");
  assert.equal(quizDecision([1, 2], pair, [0, opposite]).winner, undefined);
});

test("shared traits, credits and weak cues cannot decide a question; genres provide a known contrast", () => {
  const first = profile(1, [], undefined, [facet("melancholy", "atmosphere"), facet("cast:actor a", "acting"), facet("warm", "atmosphere", 0.5),
    { ...facet("horror_mood", "atmosphere", 0.74), sources: ["plot_tag"] }]);
  const second = profile(2, [], undefined, [facet("melancholy", "atmosphere"), facet("cast:actor b", "acting"), facet("tense", "atmosphere")]);
  const firstFilm = film(1, "Драма|Фантастика");
  const secondFilm = film(2, "Драма|Криминал");
  const [genre] = comparisonQuestions([firstFilm, secondFilm], [first, second]);
  assert.equal(genre.id, "genre");
  assert.deepEqual(genre.options.map(({ label }) => label), ["Криминал", "Фантастика"]);
  assert.deepEqual(comparisonQuestions([film(1), film(2)], [first, second]), []);
});
