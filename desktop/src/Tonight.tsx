import { useEffect, useRef, useState } from "react";
import { ChevronRight, SlidersHorizontal } from "lucide-react";
import { api, type Movie } from "./client";
import { duration, Poster } from "./components";
import { moodOptions, type Mood } from "./film-moods";
import type { OpenMovie } from "./movie-actions";
import "./tonight.css";

type Selection = [Movie, string][];

export default function Tonight({
  version,
  open,
}: {
  version: number;
  open: OpenMovie;
}) {
  const [mood, setMood] = useState<Mood | "">("");
  const [minutes, setMinutes] = useState(120);
  const [phrase, setPhrase] = useState("");
  const [request, setRequest] = useState("");
  const [textResult, setTextResult] = useState<{ request: string; films: Selection; interpreted: string; failure?: string }>();
  const [attempt, retry] = useState(0);
  const [result, setResult] = useState<{
    key: string;
    films: Selection;
  }>();
  const [error, setError] = useState<{ key: string; message: string }>();
  const memo = useRef({ version, choices: new Map<string, Selection>() });
  const key = `${version}/${mood}/${minutes}`;

  useEffect(() => {
    let active = true;
    setError(undefined);
    if (memo.current.version !== version)
      memo.current = { version, choices: new Map() };
    const choices = memo.current.choices;
    const cached = choices.get(key);
    if (cached) {
      setResult({ key, films: cached });
      return;
    }
    api("tonight", { mood, minutes }).then(
      (films) => {
        choices.set(key, films);
        if (active) setResult({ key, films });
      },
      (failure) => {
        if (active)
          setError({
            key,
            message:
              failure instanceof Error ? failure.message : String(failure),
          });
      },
    );
    return () => {
      active = false;
    };
  }, [key, mood, minutes, version, attempt]);

  useEffect(() => {
    if (!request) return;
    let live = true;
    api("evening_query", { query: request }).then((data) => {
      if (live) setTextResult({ request, ...data });
    }, (failure: unknown) => {
      if (live) setTextResult({ request, films: [], interpreted: "", failure: failure instanceof Error ? failure.message : String(failure) });
    });
    return () => { live = false; };
  }, [request, version, attempt]);

  const text = request && textResult?.request === request ? textResult : undefined;
  const failure = request ? text?.failure : error?.key === key ? error.message : "";
  const busy = request ? !text : result?.key !== key && !failure;
  const films = text?.films ?? result?.films ?? [];
  const list = films.map(([movie]) => movie);
  return (
    <section className="tonight" aria-labelledby="tonight-title">
      <header className="tonight-header">
        <div>
          <SlidersHorizontal size={17} />
          <h2 id="tonight-title">Пульт на вечер</h2>
        </div>
      </header>
      <form className="tonight-prompt" onSubmit={(event) => {
        event.preventDefault();
        if (phrase.trim().length < 2) return;
        setTextResult(undefined);
        if (request === phrase.trim()) retry((n) => n + 1);
        else setRequest(phrase.trim());
      }}>
        <input aria-label="Какой фильм ищете" placeholder="Например, лёгкий детектив" value={phrase}
          maxLength={160} onChange={(event) => setPhrase(event.target.value)} />
        <button type="submit" className="button" disabled={phrase.trim().length < 2}>Подобрать</button>
      </form>
      {text?.interpreted && <p className="tonight-interpreted" aria-live="polite">{text.interpreted}</p>}
      <div className="tonight-controls">
        <div className="chips" role="group" aria-label="Настроение на вечер">
          {(["", ...moodOptions] as const).map((option) => (
            <button
              key={option}
              aria-pressed={!request && option === mood}
              onClick={() => { setRequest(""); setMood(option); }}
            >
              {option || "Любое настроение"}
            </button>
          ))}
        </div>
        <div className="chips" role="group" aria-label="Время на фильм">
          {[90, 120, 150, 180].map((limit) => (
            <button
              key={limit}
              aria-pressed={!request && limit === minutes}
              onClick={() => { setRequest(""); setMinutes(limit); }}
            >
              {limit} мин
            </button>
          ))}
        </div>
      </div>
      <div className="tonight-results" aria-busy={busy} data-busy={busy}>
        {failure ? (
          <div className="tonight-status"><p>{failure}</p><button type="button" className="subtle" onClick={() => retry((n) => n + 1)}>Повторить</button></div>
        ) : films.length ? (
          <ol className="tonight-layout" key={text?.request ?? result?.key}>
            {films.map(([movie, reason], index) => (
              <li key={movie.id}>
                <button type="button" className="tonight-row" data-lead={index === 0} disabled={busy}
                  data-movie-open={movie.id} onClick={() => open(movie, list)} title={reason}>
                  <Poster movie={movie} eager={index === 0} />
                  <span><strong>{movie.title}</strong><small>{duration(movie.runtime)}</small></span>
                  <ChevronRight size={15} />
                </button>
              </li>
            ))}
          </ol>
        ) : busy ? (
          <div className="tonight-loading" role="status">
            Готовим подборку…
          </div>
        ) : (
          <div className="tonight-status">{request ? "Попробуйте уточнить запрос." : "Подходящих фильмов нет. Увеличьте время или смените настроение."}</div>
        )}
      </div>
    </section>
  );
}
