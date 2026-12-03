import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import {
  ArrowRight,
  Check,
  Clapperboard,
  Clock3,
  Search,
  Plus,
  ThumbsDown,
  ThumbsUp,
  X,
} from "lucide-react";
import { api, type EveningProfile, type GroupMatch, type Movie, type WatchedMode } from "./client";
import { Empty, Modal, Poster, duration, parts, rating } from "./components";
import { ConnectProfile, SavedLineups, type Seat, newSeat } from "./DuoLineup";
import DuoBlind from "./DuoBlind";
import "./duo.css";

const eveningGenres = ["Ужасы", "Триллер", "Боевик", "Фантастика", "Драма", "Комедия", "Мелодрама", "Мультфильм"];

function Picks({
  number,
  seat,
  selected,
  change,
  children,
  remove,
}: {
  number: number;
  seat: Seat;
  children: ReactNode;
  remove?: () => void;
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
          <h2>{seat.profile?.username ?? `Зритель ${number}`}</h2>
          <p aria-live="polite">Выбрано вручную {selected.length} из 5</p>
        </div>
        {(selected.length >= 2 || !!seat.profile?.favourites.length) && (
          <Check
            size={19}
            className="duo-ready"
            aria-label="Достаточно фильмов"
          />
        )}
        {remove && <button type="button" className="icon-button" aria-label={`Удалить зрителя ${number}`} onClick={remove}><X size={17} /></button>}
      </div>
      {children}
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
      ) : !seat.profile?.favourites.length && (
        <p className="duo-hint">Добавьте хотя бы два любимых фильма.</p>
      )}
    </section>
  );
}

function MatchCard({ match, names, select }: {
  match: GroupMatch; names: string[]; select: () => void;
}) {
  const { movie } = match;
  return <article className="duo-match">
    <div className="duo-match-movie">
      <Poster movie={movie} />
      <div>
        <h3><button type="button" className="duo-card-button" onClick={select}>{movie.title}</button></h3>
        <p>{[movie.year, duration(movie.runtime), rating(movie.rating)].filter(Boolean).join(" · ")}</p>
        <p>{parts(movie.genres).slice(0, 2).join(", ")}</p>
      </div>
      <ArrowRight size={20} aria-hidden="true" />
    </div>
    <dl className="duo-reasons">
      {match.reasons.map((reason, i) => <div key={i}><dt>{names[i]}</dt><dd>{reason}</dd></div>)}
    </dl>
  </article>;
}

export default function Duo({ open, username, active, choose }: {
  open: (movie: Movie) => void;
  username: string | null;
  active: boolean;
  choose: (movie: Movie) => void;
}) {
  const [seats, setSeats] = useState<Seat[]>(() => [newSeat(), newSeat()]);
  const [runtime, setRuntime] = useState(0);
  const [watched, setWatched] = useState<WatchedMode>("all");
  const [matches, setMatches] = useState<GroupMatch[] | null>(null);
  const [excluded, setExcluded] = useState<Record<string, number[]>>({});
  const [avoidedGenres, setAvoidedGenres] = useState<Record<string, string[]>>({});
  const [blind, setBlind] = useState<GroupMatch[]>([]);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [linking, setLinking] = useState<string>();
  const [candidate, setCandidate] = useState<Movie>();
  const [choice, setChoice] = useState<Movie>();
  const [votes, setVotes] = useState<number[]>([]);
  const revision = useRef(0);
  const status = useRef<HTMLHeadingElement>(null);
  const blindTrigger = useRef<HTMLButtonElement>(null);
  const tokens = seats.map(s => s.profile?.token ?? null);
  const allLinked = tokens.every(Boolean);
  const names = seats.map((s, i) => s.profile?.username ?? `Зритель ${i + 1}`);
  const ready = seats.every(s => (!s.expected || s.profile) && (s.profile?.favourites.length || s.movies.length >= 2));
  const visible = matches?.filter(m => !Object.values(excluded).some(ids => ids.includes(m.movie.id))) ?? [];
  const connectedTokens = JSON.stringify(tokens.filter(Boolean));
  useEffect(() => {
    if (!active) return;
    let current = true;
    const linked: string[] = JSON.parse(connectedTokens);
    if (linked.length) {
      Promise.all(linked.map(token => api("duo_connect", { token }))).then(profiles => {
        if (current) setSeats(previous => previous.map(s => {
          const profile = profiles.find(p => p.token === s.profile?.token);
          return profile ? { ...s, profile } : s;
        }));
      }).catch(e => { if (current) setError(e instanceof Error ? e.message : String(e)); });
    }
    return () => { current = false; };
  }, [active, connectedTokens]);

  function edit(change: () => void) {
    revision.current++;
    change();
    setMatches(null);
    setChoice(undefined);
    setCandidate(undefined);
    setExcluded({});
    setPending(false);
    setError("");
  }
  function update(key: string, changes: Partial<Seat>) {
    edit(() => setSeats(current => current.map(s => s.key === key ? { ...s, ...changes } : s)));
  }

  function toggleGenre(key: string, genre: string) {
    edit(() => setAvoidedGenres((previous) => {
      const current = previous[key] ?? [];
      return { ...previous, [key]: current.includes(genre) ? current.filter((value) => value !== genre) : [...current, genre] };
    }));
  }

  async function run(action: () => Promise<() => void>) {
    const request = ++revision.current;
    setPending(true);
    setError("");
    try {
      const commit = await action();
      if (revision.current === request) commit();
    } catch (e) {
      if (revision.current === request) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (revision.current === request) setPending(false);
    }
  }
  function find(startBlind = false) {
    void run(async () => {
      const results = await api("duo_group", {
        viewers: seats.map(s => ({ token: s.profile?.token ?? null, likes: s.movies.map(m => m.id) })),
        max_runtime: runtime, watched,
        avoid_genres: [...new Set(seats.flatMap(({ key }) => avoidedGenres[key] ?? []))],
      });
      return () => {
        const ids = new Set(results.map(r => r.movie.id));
        setExcluded(current => Object.fromEntries(Object.entries(current).map(([key, films]) =>
          [key, films.filter(id => ids.has(id))])));
        setMatches(results);
        setChoice(undefined);
        if (startBlind) {
          const vetoed = new Set(Object.values(excluded).flat());
          setBlind(results.filter(({ movie }) => !vetoed.has(movie.id)));
        }
      };
    });
  }
  function confirm(movie: Movie) {
    void run(async () => {
      const values = allLinked ? await api("duo_choose", { tokens, movie_id: movie.id }) : seats.map(() => 0);
      return () => { setChoice(movie); setVotes(values); setCandidate(undefined); };
    });
  }
  function react(seat: number, direction: number) {
    if (!choice) return;
    const value = votes[seat] === direction ? 0 : direction;
    void run(async () => {
      if (allLinked) await api("duo_vote", { tokens, movie_id: choice.id, voter: seat, value });
      return () => setVotes(current => current.map((v, i) => i === seat ? value : v));
    });
  }
  function connect(profile: EveningProfile) {
    if (seats.some(s => s.key !== linking && s.profile?.username === profile.username)) {
      throw new Error("Этот профиль уже участвует в киновечере.");
    }
    if (linking) update(linking, { profile, expected: undefined });
    setLinking(undefined);
  }
  useEffect(() => {
    if (matches && status.current?.getClientRects().length) status.current.focus({ preventScroll: true });
  }, [matches]);

  if (blind.length) return <DuoBlind candidates={blind} open={open} choose={choose} exit={() => {
    setBlind([]);
    requestAnimationFrame(() => blindTrigger.current?.focus());
  }} />;

  return <div className="duo">
    <div className="page-heading">
      <div><h1>{seats.length === 2 ? "Киновечер на двоих" : "Киновечер для компании"}</h1>
        <p>Выберите любимые фильмы или подключите профили зрителей.</p>
      </div>
      <div className="duo-add">
        <button type="button" className="button"
          onClick={() => edit(() => setSeats(current => [...current, newSeat()]))}><Plus size={16} aria-hidden="true" /> Добавить зрителя</button>
      </div>
    </div>
    <div className="duo-viewers">
      {seats.map((s, i) => <Picks key={s.key} seat={s} number={i + 1} selected={s.movies}
        change={movies => update(s.key, { movies })}
        remove={i >= 2 ? () => edit(() => setSeats(current => current.filter(v => v.key !== s.key))) : undefined}>
        <div className="duo-profile">
          {s.profile ? <>
            <p>{s.profile.favourites.length ? "Из оценок 8–10: " + s.profile.favourites.map(m => m.title).join(", ") : "В профиле пока нет оценок от 8. Добавьте любимые фильмы вручную."}</p>
            <button className="subtle" onClick={() => update(s.key, { profile: undefined, expected: undefined })}>Отключить профиль</button>
          </> : <>
            <button className="subtle" onClick={() => setLinking(s.key)}>{s.expected ? `Подключить профиль · ${s.expected}` : "Подключить профиль"}</button>
            {s.expected && <button className="subtle" onClick={() => update(s.key, { expected: undefined })}>Продолжить как гость</button>}
          </>}
        </div>
        <details className="duo-genre-options">
          <summary>Исключить жанры на вечер</summary>
          <div className="chips" role="group" aria-label={`Исключить жанры для ${names[i]}`}>
            {eveningGenres.map((genre) => <button key={genre} type="button"
              aria-pressed={!!avoidedGenres[s.key]?.includes(genre)} onClick={() => toggleGenre(s.key, genre)}>{genre}</button>)}
          </div>
        </details>
      </Picks>)}
    </div>
    <SavedLineups seats={seats} username={username} restore={next => edit(() => { setSeats(next); setAvoidedGenres({}); })} />
    <div className="duo-controls">
      <fieldset><legend><Clock3 size={15} aria-hidden="true" /> Время на просмотр</legend>
        <div className="chips">{([[0, "Любое"], [90, "До 1,5 часа"], [120, "До 2 часов"]] as const).map(([value, label]) =>
          <button key={value} aria-pressed={runtime === value} onClick={() => edit(() => setRuntime(value))}>{label}</button>)}</div>
      </fieldset>
      {tokens.some(Boolean) && <label className="duo-field">Просмотренное
        <select value={watched} onChange={e => edit(() => setWatched(e.target.value as WatchedMode))}>
          <option value="all">Скрыть, если видели все</option><option value="any">Скрыть, если видел хотя бы один</option><option value="off">Показывать всё</option>
        </select></label>}
      <div className="duo-submit">
        <button type="button" className="button accent" onClick={() => find()} disabled={!ready || pending}><Clapperboard size={17} />Подобрать фильм</button>
        {seats.length === 2 && <button type="button" ref={blindTrigger} className="button" onClick={() => find(true)} disabled={!ready || pending}>Выбрать вслепую</button>}
      </div>
    </div>
    {error && !candidate && <p className="error" role="alert">{error}</p>}
    {pending && <p role="status">Обрабатываем…</p>}
    {choice && <section className="duo-choice">
      <Poster movie={choice} /><div><small>Выбрали для просмотра</small><h2>{choice.title}</h2>
        <p>{allLinked ? "Ваши реакции будут учтены при следующем подборе для этого состава." : "Без полного состава профилей реакции действуют только в этом киновечере."}</p>
        {seats.map((s, i) => <div className="duo-vote" key={s.key}><strong>{names[i]}</strong>
          {([1, -1] as const).map(value => <button key={value} className="icon-button" disabled={pending}
            aria-label={`${names[i]}: ${value === 1 ? "понравился" : "не понравился"}`}
            aria-pressed={votes[i] === value} onClick={() => react(i, value)}>
            {value === 1 ? <ThumbsUp size={17} /> : <ThumbsDown size={17} />}</button>)}</div>)}
      </div></section>}
    {matches && <section className="duo-matches" aria-labelledby="duo-matches-heading">
      <h2 ref={status} id="duo-matches-heading" tabIndex={-1}>{seats.length === 2 ? "Подборка для двоих" : "Подборка для компании"}</h2>
      {matches.length > 0 && <details className="duo-veto"><summary>Исключить варианты</summary>
        {seats.map((s, i) => {
          const ids = excluded[s.key] ?? [];
          return <div className="duo-veto-row" key={s.key}>
            <label>{names[i]} · {ids.length} из 2
              <select aria-label={`Исключить вариант: ${names[i]}`} value="" disabled={ids.length >= 2 || pending}
                onChange={e => {
                  const id = Number(e.target.value);
                  setExcluded(prev => {
                    const prior = prev[s.key] ?? [];
                    return prior.length < 2 && !prior.includes(id) ? { ...prev, [s.key]: [...prior, id] } : prev;
                  });
                }}><option value="" disabled>Выбрать фильм</option>
                {visible.filter(m => m.movie.id !== choice?.id).map(m => <option key={m.movie.id} value={m.movie.id}>{m.movie.title}</option>)}
              </select></label>
            {ids.map(id => <button className="subtle" key={id}
              onClick={() => setExcluded(prev => ({ ...prev, [s.key]: prev[s.key].filter(v => v !== id) }))}>
              Вернуть «{matches.find(m => m.movie.id === id)?.movie.title}»</button>)}
          </div>;
        })}
      </details>}
      {visible.length ? <div className="duo-matches-grid">{visible.map(match =>
        <MatchCard key={match.movie.id} match={match} names={names} select={() => { setError(""); setCandidate(match.movie); }} />)}</div>
        : <Empty title="Общих вариантов не нашлось">Измените любимые фильмы, время или исключения.</Empty>}
    </section>}
    {linking && <ConnectProfile username={username} expected={seats.find(s => s.key === linking)?.expected} connect={connect} close={() => setLinking(undefined)} />}
    {candidate && <Modal title="Выбрать фильм для просмотра?" close={() => { if (!pending) setCandidate(undefined); }}>
      <div className="modal-body"><div className="duo-match-movie"><Poster movie={candidate} /><div>
        <h3>{candidate.title}</h3><p>{[candidate.year, duration(candidate.runtime)].filter(Boolean).join(" · ")}</p>
      </div></div>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="actions"><button disabled={pending} className="button accent" onClick={() => confirm(candidate)}>Подтвердить выбор</button>
          <button disabled={pending} className="button" onClick={() => { setCandidate(undefined); open(candidate); }}>Подробнее о фильме</button></div>
      </div>
    </Modal>}
  </div>;
}
