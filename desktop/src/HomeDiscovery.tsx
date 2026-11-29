import { useEffect, useRef, useState } from "react";
import type { FeedbackKind, Movie, Recommendations } from "./client";
import { Section } from "./components";
import FranchiseShelf from "./FranchiseShelf";
import { moodOptions } from "./film-moods";
import type { OpenMovie } from "./movie-actions";

export default function HomeDiscovery({ version, watchIds, hidden, open, save, feedback, more, run }: {
  version: string;
  watchIds: number[];
  hidden: ReadonlySet<number>;
  open: OpenMovie;
  save: (movie: Movie) => void;
  feedback?: (movie: Movie, kind: FeedbackKind) => void;
  more: () => void;
  run: (mood: string) => Promise<Recommendations>;
}) {
  const [mood, setMood] = useState("");
  const [result, setResult] = useState<Recommendations>();
  const [error, setError] = useState(false);
  const occupied = useRef(false);
  const pending = useRef<Recommendations | undefined>(undefined);
  const load = useRef(run);
  load.current = run;

  useEffect(() => {
    let live = true;
    pending.current = undefined;
    load.current(mood).then((data) => {
      if (!live) return;
      setError(false);
      if (occupied.current) pending.current = data;
      else setResult(data);
    }, () => {
      if (live) setError(true);
    });
    return () => { live = false; };
  }, [version, mood]);

  const release = () => {
    occupied.current = false;
    if (pending.current) {
      setResult(pending.current);
      pending.current = undefined;
    }
  };
  const shelf = { watchIds, hidden, open, save, feedback };
  return (
    <Section title="Для вас" action={more} actionLabel="Все рекомендации">
      <div className="chips mood" role="group" aria-label="Настроение подборки">
        {["", ...moodOptions].map((option) => (
          <button key={option} type="button" aria-pressed={option === mood} onClick={() => setMood(option)}>
            {option || "Все настроения"}
          </button>
        ))}
      </div>
      <div className="home-discovery" onPointerEnter={() => { occupied.current = true; }} onPointerLeave={release}>
        {!result && <p className="muted" role="status">{error ? "Подборка временно недоступна" : "Подбираем фильмы…"}</p>}
        {!!result && <FranchiseShelf items={result.series.slice(0, 6)} {...shelf} fallback={<p className="muted">Нет подходящих фильмов.</p>} />}
        {result?.anchor_series.slice(0, 1).map(([anchor, entries]) => (
          <Section key={anchor.id} title={`Потому что вам понравилось «${anchor.title}»`}>
            <FranchiseShelf items={entries.slice(0, 3)} {...shelf} />
          </Section>
        ))}
        {!!result?.discovery.length && (
          <Section title="Открыть новое"><FranchiseShelf items={result.discovery.slice(0, 3)} {...shelf} /></Section>
        )}
      </div>
    </Section>
  );
}
