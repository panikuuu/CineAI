import assert from "node:assert/strict";
import { test } from "node:test";
import { compareStory, quizDecision } from "../src/compare-story.ts";

const first = {
  id: 27205,
  title: "Начало",
  year: 2010,
  tags: "dream world|memory|philosophy|virtual reality|heist",
  genres: "Боевик|Фантастика",
  director: "Кристофер Нолан",
};
const second = {
  id: 157336,
  title: "Интерстеллар",
  year: 2014,
  tags: "space|space travel|family relationships|time paradox|time manipulation",
  genres: "Драма|Фантастика",
  director: "Кристофер Нолан",
};

test("choices point to catalogue evidence, with one option per film", () => {
  const { questions, axes } = compareStory(first, second);
  assert.equal(questions.length, 4);
  assert.deepEqual(questions[0].options, [
    { filmId: first.id, label: "Память и личность" },
    { filmId: second.id, label: "Семейные отношения" },
  ]);
  const depth = axes.find((axis) => axis.id === "depth");
  assert.deepEqual(depth.left, ["Неоднозначная реальность", "Философские темы"]);
  assert.deepEqual(depth.right, ["Нелинейное время"]);
  for (const question of questions) {
    assert.deepEqual(question.options.map((option) => option.filmId), [first.id, second.id]);
  }
});

test("skips, ties and winners reflect the actual answers", () => {
  const { questions } = compareStory(first, second);
  assert.deepEqual(quizDecision(questions, [null, null, null, null]), { winner: undefined, answered: false });
  assert.deepEqual(quizDecision(questions, [first.id, second.id, null, null]), { winner: undefined, answered: true });
  const result = quizDecision(questions, [second.id, second.id, null, first.id]);
  assert.deepEqual(result.winner, [second.id, ["Семейные отношения", "Космос"]]);
});

test("missing or identical catalogue terms leave only a direct preference", () => {
  const blank = { tags: null, genres: "Драма", director: null, cast: null };
  const { axes, questions } = compareStory({ ...first, ...blank }, { ...second, ...blank });
  assert.equal(questions.length, 1);
  assert.equal(questions[0].id, "title");
  assert(axes.every((axis) => !axis.left.length && !axis.right.length));
});
