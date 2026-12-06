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
  assert.deepEqual(quizDecision([1, 2], [], [0]), { winner: undefined, compared: 0, reasons: [], priorities: undefined });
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
  const close = quizDecision([1, 2], pair, [0, opposite]);
  assert.equal(close.winner, undefined);
  assert.deepEqual(close.priorities.map(({ id }) => id), ["story", "atmosphere"]);
  assert.deepEqual(quizDecision([2, 1], reverse, [0, opposite]).priorities.map(({ id }) => id), ["atmosphere", "story"]);
});

test("keeps distinct narrative and subject questions and adds factual choices, capped at seven", () => {
  const a = { ...film(1, "Криминал"), year: 1996, runtime: 95, director: "Режиссёр А", votes: 800 };
  const b = { ...film(2, "Фантастика"), year: 2020, runtime: 128, director: "Режиссёр Б", votes: 3000 };
  const first = profile(1, [], undefined, [facet("heist_story", "story"), facet("time", "story"),
    facet("fast_pace", "direction"), facet("tense", "atmosphere")]);
  const second = profile(2, [], undefined, [facet("road_story", "story"), facet("archive", "direction"),
    facet("chamber", "direction"), facet("warm", "atmosphere")]);
  const questions = comparisonQuestions([a, b], [first, second]);
  assert.deepEqual(questions.map(({ id }) => id), ["story", "narrative", "direction", "atmosphere", "genre", "runtime", "year"]);
  const runtime = questions.find(({ id }) => id === "runtime");
  assert.deepEqual(runtime.options.map(({ label }) => label), ["1 ч 35 мин", "2 ч 8 мин"]);
  assert.equal(quizDecision([1, 2], [runtime], [1]).winner, 2);
  const reverse = comparisonQuestions([b, a], [second, first]);
  assert.deepEqual(reverse.map((q) => q.options.map((o) => o.label)), questions.map((q) => q.options.map((o) => o.label)));
});

test("sparse story data still yields five questions when catalog facts differ", () => {
  const a = { ...film(1, "Криминал"), year: 2000, runtime: 105, director: "Режиссёр А", cast: "Общий актёр|Актриса А", votes: 900 };
  const b = { ...film(2, "Фантастика"), year: 2020, runtime: 142, director: "Режиссёр Б", cast: "Общий актёр|Актёр Б", votes: 1100 };
  const questions = comparisonQuestions([a, b], [undefined, undefined]);
  assert.deepEqual(questions.map(({ id }) => id), ["genre", "runtime", "year", "director", "cast"]);
  assert(questions.at(-1).options.every(({ label }) => label !== "Общий актёр"));
  const equal = comparisonQuestions([a, { ...a, id: 2, year: 2002, runtime: 109 }], [undefined, undefined]);
  assert.deepEqual(equal, []);
});

test("closely related films can be distinguished by their opening premise and supporting cast", () => {
  const shared = "Первый актёр|Вторая актриса|Третий актёр";
  const a = { ...film(1), runtime: 152, overview: "Герой впервые находит школу волшебников. Развязка остаётся вне теста.",
    cast: `${shared}|Алан Рикман (Alan Rickman)|Том Фелтон (Tom Felton)` };
  const b = { ...film(2), runtime: 161, overview: "Школьник возвращается в школу волшебников после каникул. Развязка остаётся вне теста.",
    cast: `${shared}|Alan Rickman|Кеннет Брана (Kenneth Branagh)` };
  const questions = comparisonQuestions([a, b], [undefined, undefined]);
  assert.deepEqual(questions.map(({ id }) => id), ["premise", "runtime", "cast"]);
  assert(questions[0].options.every(({ label }) => !label.includes("Развязка")));
  assert.deepEqual(questions[2].options.map(({ label }) => label), ["Кеннет Брана", "Том Фелтон"]);
  const spoilery = { ...b, overview: "В финале фильма главный герой погибает после битвы." };
  assert(!comparisonQuestions([a, spoilery], [undefined, undefined]).some(({ id }) => id === "premise"));
});

test("unique catalog keywords distinguish concrete details even when genres match", () => {
  const a = { ...film(1, "Фэнтези"), tags: "tournament|journey|orcs" };
  const b = { ...film(2, "Фэнтези"), tags: "tournament|siege|orcs" };
  const [detail] = comparisonQuestions([a, b], [undefined, undefined]);
  assert.equal(detail.id, "setting");
  assert.deepEqual(detail.options.map(({ label }) => label), ["Осаду крепости", "Путешествие через незнакомые места"]);
  assert.equal(quizDecision([1, 2], [detail], [0]).winner, 2);
  assert.equal(quizDecision([1, 2], [detail], [1]).winner, 1);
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
