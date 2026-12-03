export type BlindVote = "want" | "okay" | "skip";
export type BlindVotes = Partial<Record<number, BlindVote>>;

type Candidate = { movie: { id: number; genres: string } };

const willingness = { want: 2, okay: 1, skip: 0 } as const;

export function rankBlindMatches<T extends Candidate>(deck: readonly T[], first: BlindVotes, second: BlindVotes) {
  return deck
    .map((candidate) => {
      const a = first[candidate.movie.id];
      const b = second[candidate.movie.id];
      return { candidate, score: a && b && a !== "skip" && b !== "skip" ? willingness[a] + willingness[b] : 0 };
    })
    .filter(({ score }) => score > 0)
    .sort((a, b) => b.score - a.score)
    .map(({ candidate }) => candidate);
}

function genres(candidate: Candidate) {
  return new Set((candidate.movie.genres || "").split("|").map((genre) => genre.trim().toLowerCase()).filter(Boolean));
}

function reserveAffinity(candidate: Candidate, previous: readonly Candidate[], votes: BlindVotes) {
  const candidateGenres = genres(candidate);
  let signal = 0;
  let overlaps = 0;
  for (const item of previous) {
    const vote = votes[item.movie.id];
    if (!vote || ![...genres(item)].some((genre) => candidateGenres.has(genre))) continue;
    signal += willingness[vote] - 1;
    overlaps += 1;
  }
  return signal / (overlaps + 2);
}

export function nextBlindDeck<T extends Candidate>(reserve: readonly T[], previous: readonly T[], first: BlindVotes, second: BlindVotes) {
  const shown = new Set(previous.map(({ movie }) => movie.id));
  return reserve
    .filter(({ movie }) => !shown.has(movie.id))
    .map((candidate) => {
      const a = reserveAffinity(candidate, previous, first);
      const b = reserveAffinity(candidate, previous, second);
      return { candidate, minimum: Math.min(a, b), sum: a + b };
    })
    .sort((a, b) => b.minimum - a.minimum || b.sum - a.sum)
    .slice(0, 3)
    .map(({ candidate }) => candidate);
}
