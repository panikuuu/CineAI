import { useEffect, useRef, useState } from "react";
import { ChevronRight, SlidersHorizontal } from "lucide-react";
import { api, type EveningRequest, type EveningResponse, type Movie } from "./client";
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
  const [request, setRequest] = useState<EveningRequest>();
  const [textResult, setTextResult] = useState<{
    request: EveningRequest;
    version: number;
    data?: EveningResponse;
    failure?: string;
  }>();
  const [attempt, retryPreset] = useState(0);
  const [result, setResult] = useState<{
    key: string;
    films: Selection;
  }>();
  const [error, setError] = useState<{ key: string; message: string }>();
  const memo = useRef({ version, choices: new Map<string, Selection>() });
  const key = `${version}/${mood}/${minutes}`;
  const usesPresets = request === undefined;

  useEffect(() => {
    if (!usesPresets) return;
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
  }, [key, mood, minutes, version, attempt, usesPresets]);

  useEffect(() => {
    if (!request) return;
    let live = true;
    api("evening_query", request).then((data) => {
      if (live) setTextResult({ request, version, data });
    }, (failure: unknown) => {
      if (live) setTextResult({ request, version, failure: failure instanceof Error ? failure.message : String(failure) });
    });
    return () => { live = false; };
  }, [request, version]);

  const text = textResult?.request === request && textResult?.version === version ? textResult : undefined;
  const data = text?.data;
  const failure = request ? text?.failure : error?.key === key ? error.message : undefined;
  const busy = request ? !text : result?.key !== key && !failure;
  const films = (request ? data?.films : result?.key === key && result.films) || [];
  const list = films.map(([movie]) => movie);
  function retry() {
    if (request) setRequest({ ...request });
    else retryPreset((value) => value + 1);
  }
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
        const query = phrase.trim();
        if (query.length >= 2) setRequest({ query });
      }}>
        <input aria-label="Какой фильм ищете" placeholder="Например, лёгкая комедия до 90 минут" value={phrase}
          maxLength={160} onChange={(event) => setPhrase(event.target.value)} />
        <button type="submit" className="button" disabled={phrase.trim().length < 2}>Подобрать</button>
      </form>
      {data?.interpreted && <p className="tonight-interpreted" aria-live="polite">{data.interpreted}</p>}
      <div className="tonight-controls">
        <div className="chips" role="group" aria-label="Настроение на вечер">
          {(["", ...moodOptions] as const).map((option) => (
            <button
              key={option}
              aria-pressed={!request && option === mood}
              onClick={() => { setRequest(undefined); setMood(option); }}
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
              onClick={() => { setRequest(undefined); setMinutes(limit); }}
            >
              {limit} мин
            </button>
          ))}
        </div>
      </div>
      <div className="tonight-results" aria-busy={busy} data-busy={busy}>
        {busy ? (
          <div className="tonight-loading" role="status">Готовим подборку…</div>
        ) : failure ? (
          <div className="tonight-status"><p role="alert">{failure}</p><button type="button" className="subtle" onClick={retry}>Повторить</button></div>
        ) : data?.status === "clarification" && request ? (
          <div className="tonight-status" role="group" aria-labelledby="tonight-question">
            <p id="tonight-question" role="status">{data.clarification.question}</p>
            <div className="chips tonight-answers">
              {data.clarification.options.map(({ label, value }) => (
                <button key={value} type="button" onClick={() => {
                  setPhrase(request.query);
                  setRequest({ query: request.query, answer: value });
                }}>{label}</button>
              ))}
            </div>
          </div>
        ) : data?.status === "no_matches" ? (
          <div className="tonight-status" role="status">
            <p>Подходящих фильмов по этим условиям нет.</p>
            <p>{data.suggestion}</p>
          </div>
        ) : films.length ? (
          <ol className="tonight-layout" key={request ? `${request.query}/${request.answer ?? ""}` : key}>
            {films.map(([movie, reason], index) => (
              <li key={movie.id}>
                <button type="button" className="tonight-row" data-lead={index === 0}
                  data-movie-open={movie.id} onClick={() => open(movie, list)} title={reason}>
                  <Poster movie={movie} eager={index === 0} />
                  <span><strong>{movie.title}</strong><small>{duration(movie.runtime)}</small></span>
                  <ChevronRight size={15} />
                </button>
              </li>
            ))}
          </ol>
        ) : (
          <div className="tonight-status" role="status">Подходящих фильмов нет. Увеличьте время или смените настроение.</div>
        )}
      </div>
    </section>
  );
}
