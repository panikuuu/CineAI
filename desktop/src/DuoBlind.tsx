import { useEffect, useRef, useState, type Ref } from "react";
import { ArrowLeft, ArrowRight, Clapperboard, UsersRound } from "lucide-react";
import type { Movie } from "./client";
import { Poster, duration, parts } from "./components";
import { nextBlindDeck, rankBlindMatches, type BlindVote, type BlindVotes } from "./duo-blind";

type Viewer = 0 | 1;
type BlindFilm = { movie: Movie };
type Phase = { kind: "handoff"; viewer: Viewer } | { kind: "vote"; viewer: Viewer; index: number } | { kind: "result" };
type Round = {
  deck: BlindFilm[];
  reserve: BlindFilm[];
  votes: [BlindVotes, BlindVotes];
  phase: Phase;
};

const actions = [
  { value: "want", label: "Хочу" },
  { value: "okay", label: "Можно" },
  { value: "skip", label: "Сегодня пропущу" },
] as const;

function newRound(deck: BlindFilm[], reserve: BlindFilm[]): Round {
  return { deck, reserve, votes: [{}, {}], phase: { kind: "handoff", viewer: 0 } };
}

function description(movie: Movie) {
  const overview = movie.overview?.trim() ?? "";
  const sentence = overview.match(/^.+?[.!?](?=\s|$)/)?.[0] ?? overview;
  return sentence.length > 200 ? `${sentence.slice(0, 199).trimEnd()}…` : sentence;
}

function FilmInfo({ movie, heading }: { movie: Movie; heading?: Ref<HTMLHeadingElement> }) {
  const summary = description(movie);
  return (
    <div className="duo-blind-film">
      <Poster movie={movie} eager />
      <div className="duo-blind-title">
        <h2 tabIndex={heading ? -1 : undefined} ref={heading}>{movie.title}</h2>
        <p className="duo-blind-meta">{[movie.year, duration(movie.runtime), ...parts(movie.genres).slice(0, 2)].filter(Boolean).join(" · ")}</p>
        {summary && <p className="duo-blind-overview">{summary}</p>}
      </div>
    </div>
  );
}

export default function DuoBlind({ candidates, exit, open, choose }: {
  candidates: BlindFilm[];
  exit: () => void;
  open: (movie: Movie) => void;
  choose?: (movie: Movie) => void;
}) {
  const [round, setRound] = useState(() => newRound(candidates.slice(0, 6), candidates.slice(6)));
  const heading = useRef<HTMLHeadingElement>(null);
  const { phase, deck, reserve, votes } = round;

  useEffect(() => { heading.current?.focus(); }, [phase]);

  function record({ viewer, index }: Extract<Phase, { kind: "vote" }>, value: BlindVote) {
    setRound((previous) => {
      const current = previous.phase;
      if (current.kind !== "vote" || current.viewer !== viewer || current.index !== index) return previous;
      const updated: Round["votes"] = [...previous.votes];
      updated[viewer] = { ...updated[viewer], [previous.deck[index].movie.id]: value };
      let next: Phase = { kind: "vote", viewer, index: index + 1 };
      if (index + 1 === previous.deck.length) next = viewer === 0 ? { kind: "handoff", viewer: 1 } : { kind: "result" };
      return { ...previous, votes: updated, phase: next };
    });
  }

  function showNext() {
    const next = nextBlindDeck(reserve, deck, ...votes);
    if (next.length) setRound(newRound(next, []));
  }

  const matches = phase.kind === "result" ? rankBlindMatches(deck, ...votes) : [];
  const winner = matches[0]?.movie;

  return (
    <section className="duo-blind" aria-label="Слепой матч">
      <header className="duo-blind-header">
        <button type="button" className="button" onClick={exit}><ArrowLeft size={16} aria-hidden="true" /> К настройкам</button>
        <h2>Слепой матч</h2>
      </header>
      {phase.kind === "handoff" && (
        <div className="duo-blind-handoff">
          <UsersRound size={32} aria-hidden="true" />
          <div>
            <h3 ref={heading} tabIndex={-1}>{phase.viewer === 0 ? "Зритель 1, ваш ход" : "Передайте управление зрителю 2"}</h3>
            <p>{phase.viewer === 0 ? "Посмотрите фильмы по очереди. Общий результат откроется после обоих ходов." : "Вы увидите те же фильмы. Ответы первого зрителя скрыты."}</p>
          </div>
          <button type="button" className="button accent" onClick={() => setRound((previous) => ({ ...previous, phase: { kind: "vote", viewer: phase.viewer, index: 0 } }))}>
            Начать голосование <ArrowRight size={17} aria-hidden="true" />
          </button>
        </div>
      )}
      {phase.kind === "vote" && (
        <div className="duo-blind-panel">
          <div className="duo-blind-progress">
            <span>Зритель {phase.viewer + 1} · фильм {phase.index + 1} из {deck.length}</span>
            <progress aria-label="Ход голосования" value={phase.index + 1} max={deck.length} />
          </div>
          <FilmInfo key={deck[phase.index].movie.id} movie={deck[phase.index].movie} heading={heading} />
          <div className="duo-blind-actions" role="group" aria-label="Выбрать ответ">
            {actions.map(({ value, label }) => (
              <button key={value} type="button" className={value === "want" ? "button accent" : "button"} onClick={() => record(phase, value)}>{label}</button>
            ))}
          </div>
        </div>
      )}
      {phase.kind === "result" && (
        <div className="duo-blind-panel duo-blind-result">
          <h3 ref={heading} tabIndex={-1}>{winner ? "Ваш выбор на вечер" : "Совпадений пока нет"}</h3>
          {winner ? (
            <>
              <FilmInfo movie={winner} />
              <div className="duo-blind-actions">
                {choose && <button type="button" className="button accent" onClick={() => choose(winner)}><Clapperboard size={17} aria-hidden="true" /> Выбрать на вечер</button>}
                <button type="button" className={choose ? "button" : "button accent"} onClick={() => open(winner)}>О фильме <ArrowRight size={16} aria-hidden="true" /></button>
              </div>
              {matches.length > 1 && <details className="duo-blind-alternatives">
                <summary>Ещё совпадения ({matches.length - 1})</summary>
                <ul>
                  {matches.slice(1).map(({ movie }) => <li key={movie.id}><button type="button" className="button" onClick={() => open(movie)}>{movie.title} <ArrowRight size={15} aria-hidden="true" /></button></li>)}
                </ul>
              </details>}
            </>
          ) : (
            <>
              <p>{reserve.length ? "Есть другие фильмы. Учтём оба ответа и покажем новые варианты." : "Попробуйте добавить другие любимые фильмы или дать себе больше времени на просмотр."}</p>
              <div className="duo-blind-actions">
                {reserve.length ? <button type="button" className="button accent" onClick={showNext}>Попробовать другие фильмы <ArrowRight size={16} aria-hidden="true" /></button>
                  : <button type="button" className="button accent" onClick={exit}>Изменить подбор</button>}
              </div>
            </>
          )}
        </div>
      )}
    </section>
  );
}
