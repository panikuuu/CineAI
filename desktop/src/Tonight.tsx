import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, Clock3, Film, SlidersHorizontal } from "lucide-react";
import { api, type Movie } from "./client";
import { duration, Empty, Poster } from "./components";
import { moodOptions, type Mood } from "./film-moods";
import "./tonight.css";

type Selection = [Movie, string][];

export default function Tonight({
  version,
  open,
}: {
  version: number;
  open: (movie: Movie) => void;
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
    version: number;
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
      setResult({ key, films: cached, version });
      return;
    }
    api("tonight", { mood, minutes }).then(
      (films) => {
        choices.set(key, films);
        if (active) setResult({ key, films, version });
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
  const [lead, ...alternatives] =
    request ? text?.films ?? [] : result?.version === version ? result.films : [];
  return (
    <section className="tonight" aria-labelledby="tonight-title">
      <header className="tonight-header">
        <div>
          <SlidersHorizontal size={17} />
          <h2 id="tonight-title">Пульт на вечер</h2>
        </div>
        <span>Подборка из каталога</span>
      </header>
      <form className="tonight-prompt" onSubmit={(event) => {
        event.preventDefault();
        if (phrase.trim().length < 2) return;
        setTextResult(undefined);
        if (request === phrase.trim()) retry((n) => n + 1);
        else setRequest(phrase.trim());
      }}>
        <input aria-label="Какой фильм ищете" placeholder="Детектив без жести на полтора часа" value={phrase}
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
          <Empty
            title="Подборка не загрузилась"
            action={() => retry((n) => n + 1)}
            label="Повторить"
          >
            {failure}
          </Empty>
        ) : lead ? (
          <div className="tonight-layout" key={request || result?.key}>
            <article className="tonight-lead">
              <Poster movie={lead[0]} eager />
              <div>
                <span className="tonight-pick">
                  <Film size={13} />
                  Главный выбор
                </span>
                <h3>{lead[0].title}</h3>
                <small>
                  <Clock3 size={13} />
                  {duration(lead[0].runtime)}
                </small>
                <p>{lead[1]}</p>
                <button
                  className="button accent"
                  disabled={busy}
                  onClick={() => open(lead[0])}
                >
                  О фильме <ArrowUpRight size={14} />
                </button>
              </div>
            </article>
            {alternatives.length > 0 && (
              <div className="tonight-alternatives">
                <h3>Ещё варианты</h3>
                {alternatives.map(([movie, reason]) => (
                  <button
                    type="button"
                    disabled={busy}
                    key={movie.id}
                    onClick={() => open(movie)}
                  >
                    <Poster movie={movie} eager />
                    <span>
                      <b>{movie.title}</b>
                      <small>
                        {duration(movie.runtime)} · {reason}
                      </small>
                    </span>
                    <ArrowUpRight size={15} />
                  </button>
                ))}
              </div>
            )}
          </div>
        ) : busy ? (
          <div className="tonight-loading" role="status">
            Готовим подборку…
          </div>
        ) : (
          <Empty title="Подходящих фильмов нет">
            {request ? "Уточните запрос или измените ограничение." : "Попробуйте увеличить время или выбрать другое настроение."}
          </Empty>
        )}
      </div>
    </section>
  );
}
