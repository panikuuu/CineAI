import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import {
  ArrowRight,
  Check,
  Clapperboard,
  Clock3,
  Search,
  UsersRound,
  X,
} from "lucide-react";
import { api, type Movie } from "./client";
import { Empty, Poster, duration, parts, rating } from "./components";
import "./duo.css";

type Match = { movie: Movie; reason_a: string; reason_b: string };

function Picks({
  number,
  selected,
  change,
}: {
  number: 1 | 2;
  selected: Movie[];
  change: (movies: Movie[]) => void;
}) {
  const listId = useId();
  const search = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [results, setResults] = useState<Movie[]>([]);
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);
  const [highlight, setHighlight] = useState(-1);
  const full = selected.length === 5;

  useEffect(() => {
    if (!expanded || full) return;
    let current = true;
    setHighlight(-1);
    setLoading(true);
    setFailed(false);
    const timer = window.setTimeout(() => {
      api("catalog", { q: query.trim() }).then(
        ({ movies }) => {
          if (!current) return;
          setResults(movies);
          setLoading(false);
        },
        () => {
          if (!current) return;
          setFailed(true);
          setLoading(false);
        },
      );
    }, 150);
    return () => {
      current = false;
      window.clearTimeout(timer);
    };
  }, [query, expanded, full]);

  const shown = results
    .filter((movie) => !selected.some((item) => movie.id === item.id))
    .slice(0, 6);

  function add(movie: Movie) {
    if (full || selected.some((item) => item.id === movie.id)) return;
    search.current?.focus();
    setExpanded(false);
    setQuery("");
    change([...selected, movie]);
  }

  return (
    <section className="duo-picks" aria-label={`Зритель ${number}`}>
      <div className="duo-picks-heading">
        <span className="duo-ticket-number" aria-hidden="true">
          {number}
        </span>
        <div>
          <h2>Зритель {number}</h2>
          <p aria-live="polite">Выбрано {selected.length} из 5</p>
        </div>
        {selected.length >= 2 && (
          <Check
            size={19}
            className="duo-ready"
            aria-label="Достаточно фильмов"
          />
        )}
      </div>
      <div
        className="duo-picker"
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget))
            setExpanded(false);
        }}
      >
        <div className="duo-search">
          <Search size={16} aria-hidden="true" />
          <input
            ref={search}
            value={query}
            disabled={full}
            placeholder={full ? "Выбрано 5 фильмов" : "Найти любимый фильм"}
            aria-label={`Найти любимый фильм для зрителя ${number}`}
            role="combobox"
            aria-autocomplete="list"
            aria-expanded={expanded && !full}
            aria-controls={expanded ? listId : undefined}
            aria-activedescendant={
              expanded && highlight >= 0 ? `${listId}-${highlight}` : undefined
            }
            onFocus={() => setExpanded(true)}
            onClick={() => setExpanded(true)}
            onChange={(event) => {
              setLoading(true);
              setHighlight(-1);
              setQuery(event.target.value);
              setExpanded(true);
            }}
            onKeyDown={(event) => {
              if (event.key === "Escape") {
                setExpanded(false);
              } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
                event.preventDefault();
                setExpanded(true);
                const delta = event.key === "ArrowDown" ? 1 : -1;
                if (!loading && shown.length) {
                  setHighlight((index) =>
                    index < 0
                      ? delta === 1
                        ? 0
                        : shown.length - 1
                      : (index + delta + shown.length) % shown.length,
                  );
                }
              } else if (event.key === "Enter" && expanded) {
                event.preventDefault();
                if (!loading && shown.length)
                  add(shown[Math.max(0, highlight)]);
              }
            }}
          />
          {query && (
            <button
              type="button"
              className="icon-button"
              aria-label={`Очистить поиск зрителя ${number}`}
              onClick={() => {
                setQuery("");
                search.current?.focus();
              }}
            >
              <X size={15} />
            </button>
          )}
        </div>
        {expanded && !full && (
          <div className="duo-suggestions">
            {loading || failed || !shown.length ? (
              <p role="status">
                {loading
                  ? "Ищем фильмы…"
                  : failed
                    ? "Поиск недоступен. Попробуйте снова."
                    : "Подходящих фильмов нет."}
              </p>
            ) : null}
            <div
              id={listId}
              role="listbox"
              aria-label="Фильмы из каталога"
              aria-busy={loading}
            >
              {!loading &&
                !failed &&
                shown.map((movie, index) => (
                  <button
                    type="button"
                    role="option"
                    id={`${listId}-${index}`}
                    aria-selected={highlight === index}
                    key={movie.id}
                    onClick={() => add(movie)}
                  >
                    <Poster movie={movie} />
                    <span>
                      <strong>{movie.title}</strong>
                      <small>{movie.year || ""}</small>
                    </span>
                  </button>
                ))}
            </div>
          </div>
        )}
      </div>
      {selected.length ? (
        <ul className="duo-selected" aria-label="Выбранные фильмы">
          {selected.map((movie) => (
            <li key={movie.id}>
              <Poster movie={movie} />
              <span>
                <strong>{movie.title}</strong>
                <small>{movie.year || ""}</small>
              </span>
              <button
                type="button"
                className="icon-button"
                aria-label={`Убрать «${movie.title}» у зрителя ${number}`}
                onClick={() =>
                  change(selected.filter((item) => item.id !== movie.id))
                }
              >
                <X size={15} />
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="duo-hint">Добавьте хотя бы два любимых фильма.</p>
      )}
    </section>
  );
}

function MatchCard({
  match,
  open,
}: {
  match: Match;
  open: (movie: Movie) => void;
}) {
  const { movie, reason_a, reason_b } = match;
  return (
    <article className="duo-match">
      <div className="duo-match-movie">
        <Poster movie={movie} />
        <div>
          <h3>{movie.title}</h3>
          <p>
            {[movie.year, duration(movie.runtime), rating(movie.rating)]
              .filter(Boolean)
              .join(" · ")}
          </p>
          <p>{parts(movie.genres).slice(0, 2).join(", ")}</p>
        </div>
        <button
          type="button"
          className="icon-button"
          aria-label={`Открыть «${movie.title}»`}
          onClick={() => open(movie)}
        >
          <ArrowRight size={20} />
        </button>
      </div>
      <dl className="duo-reasons">
        <div>
          <dt>Зритель 1</dt>
          <dd>{reason_a}</dd>
        </div>
        <div>
          <dt>Зритель 2</dt>
          <dd>{reason_b}</dd>
        </div>
      </dl>
    </article>
  );
}

export default function Duo({ open }: { open: (movie: Movie) => void }) {
  const [first, setFirst] = useState<Movie[]>([]);
  const [second, setSecond] = useState<Movie[]>([]);
  const [runtime, setRuntime] = useState(0);
  const [matches, setMatches] = useState<Match[] | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const revision = useRef(0);
  const status = useRef<HTMLHeadingElement>(null);

  function edit(change: () => void) {
    revision.current += 1;
    change();
    setMatches(null);
    setPending(false);
    setError("");
  }

  async function find(event: FormEvent) {
    event.preventDefault();
    if (first.length < 2 || second.length < 2 || pending) return;
    const request = ++revision.current;
    setPending(true);
    setError("");
    try {
      const result = await api("duo", {
        likes_a: first.map((movie) => movie.id),
        likes_b: second.map((movie) => movie.id),
        max_runtime: runtime,
      });
      if (revision.current === request) setMatches(result);
    } catch (failure) {
      if (revision.current === request) {
        setError(failure instanceof Error ? failure.message : String(failure));
      }
    } finally {
      if (revision.current === request) setPending(false);
    }
  }

  useEffect(() => {
    if (matches) status.current?.focus();
  }, [matches]);

  return (
    <div className="duo">
      <div className="page-heading">
        <div>
          <h1>Киновечер на двоих</h1>
          <p>
            Выберите любимые фильмы каждого зрителя. Подборка учтёт оба вкуса.
          </p>
        </div>
        <UsersRound size={29} className="duo-heading-icon" aria-hidden="true" />
      </div>
      <form onSubmit={find} className="duo-form">
        <div className="duo-viewers">
          <Picks
            number={1}
            selected={first}
            change={(movies) => edit(() => setFirst(movies))}
          />
          <Picks
            number={2}
            selected={second}
            change={(movies) => edit(() => setSecond(movies))}
          />
        </div>
        <div className="duo-controls">
          <fieldset>
            <legend>
              <Clock3 size={15} aria-hidden="true" /> Время на просмотр
            </legend>
            <div className="chips" aria-label="Ограничение по длительности">
              {[
                [0, "Любое"],
                [90, "До 1,5 часа"],
                [120, "До 2 часов"],
              ].map(([value, label]) => (
                <button
                  type="button"
                  key={value}
                  aria-pressed={runtime === value}
                  onClick={() => edit(() => setRuntime(Number(value)))}
                >
                  {label}
                </button>
              ))}
            </div>
          </fieldset>
          <button
            type="submit"
            className="button accent"
            disabled={first.length < 2 || second.length < 2 || pending}
          >
            <Clapperboard size={17} />
            {pending ? "Подбираем фильмы…" : "Подобрать фильм"}
          </button>
        </div>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
      </form>
      {matches && (
        <section className="duo-matches" aria-labelledby="duo-matches-heading">
          <h2 ref={status} id="duo-matches-heading" tabIndex={-1}>
            Подборка для двоих
          </h2>
          {matches.length ? (
            <div className="duo-matches-grid">
              {matches.map((match) => (
                <MatchCard key={match.movie.id} match={match} open={open} />
              ))}
            </div>
          ) : (
            <Empty title="Общих вариантов не нашлось">
              Попробуйте добавить фильмы или увеличить время на просмотр.
            </Empty>
          )}
        </section>
      )}
    </div>
  );
}
