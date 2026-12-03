import { deepEqual } from "node:assert/strict";
import { test } from "node:test";
import { nextBlindDeck, rankBlindMatches } from "../src/duo-blind.ts";

const candidate = (id, genres = "Драма") => ({ movie: { id, genres } });
const ids = (deck) => deck.map(({ movie }) => movie.id);

test("blind match ranks by joint willingness and keeps the original order of ties", () => {
  const deck = [1, 2, 3, 4, 5, 6, 7].map((id) => candidate(id));
  const first = { 1: "okay", 2: "want", 3: "want", 4: "want", 5: "skip", 6: "want" };
  const second = { 1: "okay", 2: "okay", 3: "want", 4: "want", 5: "want", 6: "skip", 7: "want" };
  deepEqual(ids(rankBlindMatches(deck, first, second)), [3, 4, 2, 1]);
  deepEqual(ids(rankBlindMatches(deck, second, first)), [3, 4, 2, 1]);
});

test("no joint consent yields an empty result and available unseen films can start a new round", () => {
  const shown = [candidate(1, "Триллер"), candidate(2, "Комедия"), candidate(3, "Криминал")];
  const reserve = [candidate(1, "Триллер"), candidate(4, "Триллер"), candidate(5, "Комедия"), candidate(6, "Триллер|Криминал"), candidate(7, "Драма")];
  const first = { 1: "skip", 2: "want", 3: "skip" };
  const second = { 1: "want", 2: "skip", 3: "want" };
  deepEqual(rankBlindMatches(shown, first, second), []);
  // An unseen genre has neutral affinity, ahead of suggestions that one viewer opposed.
  deepEqual(ids(nextBlindDeck(reserve, shown, first, second)), [7, 4, 5]);
  deepEqual(nextBlindDeck([], shown, first, second), []);
});
