import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import {
  ArrowRight,
  ArrowUpRight,
  Bookmark,
  ChevronLeft,
  ChevronRight,
  CircleUserRound,
  Compass,
  Dice5,
  Film,
  House,
  Library,
  ListFilter,
  LoaderCircle,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelsTopLeft,
  Plus,
  Search,
  Star,
  X,
} from "lucide-react";
import {
  api,
  artwork,
  type Movie,
  type UserState,
  type Home,
  type Profile,
  type Catalog,
  type Recommendations as Recs,
} from "./client";
import {
  CompareItem,
  Empty,
  MarkButton,
  Modal,
  MovieCard,
  Poster,
  Section,
  duration,
  parts,
  rating,
} from "./components";
import logo from "../../assets/cineai-logo.png";
import "./app.css";

type Page = "home" | "search" | "recs" | "library" | "compare" | "profile";
type SearchFilters = {
  genre: string[];
  year_from: string;
  year_to: string;
  min_rating: string;
};
type Mark = "watch" | "favorite";
const clean: SearchFilters = {
  genre: [],
  year_from: "",
  year_to: "",
  min_rating: "",
};
const pages = {
  home: "Главная",
  search: "Каталог",
  recs: "Рекомендации",
  library: "Моя коллекция",
  compare: "Сравнение",
  profile: "Мой профиль",
};
const navItems = [
  { key: "home", icon: House },
  { key: "search", icon: Search },
  { key: "recs", icon: Compass },
  { key: "library", icon: Library },
  { key: "compare", icon: PanelsTopLeft },
] as const;

function message(error: unknown) {
  return error instanceof Error ? error.message : String(error);
}
const resourceCache = new Map<
  string,
  { promise: Promise<unknown>; data?: unknown }
>();

function prefetch<T>(key: string, load: () => Promise<T>): Promise<T> {
  const cached = resourceCache.get(key);
  if (cached) return cached.promise as Promise<T>;
  const entry: { promise: Promise<T>; data?: T } = {
    promise: load()
      .then((data) => {
        entry.data = data;
        return data;
      })
      .catch((error) => {
        resourceCache.delete(key);
        throw error;
      }),
  };
  resourceCache.set(key, entry);
  if (resourceCache.size > 32) {
    const oldest = resourceCache.keys().next().value;
    if (oldest) resourceCache.delete(oldest);
  }
  return entry.promise;
}

function useResource<T>(key: string, load: () => Promise<T>, cache = false) {
  const latest = useRef(load);
  latest.current = load;
  const [attempt, retry] = useState(0);
  const [state, set] = useState<{
    key?: string;
    data?: T;
    error?: string;
    busy: boolean;
  }>({ busy: true });
  const ready = cache
    ? (resourceCache.get(key)?.data as T | undefined)
    : undefined;
  useEffect(() => {
    let live = true;
    const initial = cache
      ? (resourceCache.get(key)?.data as T | undefined)
      : undefined;
    const request = cache ? prefetch(key, latest.current) : latest.current();
    set({ key, data: initial, busy: initial === undefined });
    request.then(
      (data) => {
        if (live) set({ key, data, busy: false });
      },
      (error) => {
        if (live) set({ key, error: message(error), busy: false });
      },
    );
    return () => {
      live = false;
    };
  }, [key, attempt, cache]);
  return {
    ...(state.key === key
      ? state
      : { data: ready, busy: ready === undefined, error: undefined }),
    retry: () => retry((n) => n + 1),
  };
}

const catalogKey = (query: string, filters: SearchFilters, page: number) =>
  "catalog:" + JSON.stringify([query, filters, page]);
const recKey = (version: number, mood: string) => `recs:${version}:${mood}`;

function Loading() {
  return (
    <div className="loading" role="status">
      <LoaderCircle className="spin" size={18} />
      Загружаем фильмы…
    </div>
  );
}
function LoadIssue({ error, retry }: { error: string; retry: () => void }) {
  return (
    <Empty
      title="Не удалось загрузить данные"
      action={retry}
      label="Попробовать снова"
    >
      {error}
    </Empty>
  );
}
type Cards = (movies: Movie[], reasons?: Map<number, string>) => ReactNode;

function Hero({
  films,
  index,
  change,
  open,
}: {
  films: Movie[];
  index: number;
  change: (n: number) => void;
  open: (m: Movie) => void;
}) {
  const film = films[index % films.length];
  const [image, setImage] = useState<{ url: string; id: number } | null>(null);
  useEffect(() => {
    if (!film) {
      setImage(null);
      return;
    }
    let live = true;
    const urls = [
      ...new Set(
        [artwork(film, "backdrop"), film.backdrop_url].filter(Boolean),
      ),
    ];
    const loader = new Image();
    let i = 0;
    loader.onload = () => {
      if (live) setImage({ url: loader.src, id: film.id });
    };
    loader.onerror = () => {
      if (++i < urls.length) loader.src = urls[i];
      else if (live) setImage(null);
    };
    if (urls.length) loader.src = urls[0];
    else setImage(null);
    return () => {
      live = false;
      loader.onload = loader.onerror = null;
    };
  }, [film]);
  if (!film) return null;
  return (
    <section className="hero" aria-label="Фильм дня">
      {image && (
        <img key={image.id} className="hero-image" alt="" src={image.url} />
      )}
      <div className="hero-shade" />
      <div className="hero-copy">
        <div className="hero-label">
          <Film size={14} />
          Фильм дня
        </div>
        <h2>{film.title}</h2>
        <p>
          {[
            film.year,
            parts(film.genres).slice(0, 2).join(", "),
            duration(film.runtime),
          ]
            .filter(Boolean)
            .join("  ·  ")}
        </p>
        <button className="button light" onClick={() => open(film)}>
          О фильме
          <ArrowUpRight size={15} />
        </button>
      </div>
      {films.length > 1 && (
        <div className="hero-controls">
          <button
            className="icon-button"
            aria-label="Предыдущий фильм дня"
            onClick={() => change((index - 1 + films.length) % films.length)}
          >
            <ChevronLeft />
          </button>
          <span>
            {(index % films.length) + 1} / {films.length}
          </span>
          <button
            className="icon-button"
            aria-label="Следующий фильм дня"
            onClick={() => change((index + 1) % films.length)}
          >
            <ChevronRight />
          </button>
        </div>
      )}
    </section>
  );
}

function CatalogPage({
  query,
  filters,
  change,
  number,
  setNumber,
  cards,
}: {
  query: string;
  filters: SearchFilters;
  change: (f: SearchFilters) => void;
  number: number;
  setNumber: (n: number) => void;
  cards: Cards;
}) {
  const [filterOpen, setFilterOpen] = useState(false);
  const [draft, setDraft] = useState(filters);
  const result = useResource<Catalog>(
    catalogKey(query, filters, number),
    () => api("catalog", { q: query, ...filters, page: number }),
    true,
  );
  const count =
    filters.genre.length +
    Number(!!filters.year_from) +
    Number(!!filters.year_to) +
    Number(!!filters.min_rating);
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Каталог</h1>
          <p>
            {query
              ? `Результаты по запросу «${query}»`
              : "Поиск по названию, актёрам и режиссёрам"}
          </p>
        </div>
        <button
          className={`button ${count ? "marked" : ""}`}
          onClick={() => {
            setDraft(filters);
            setFilterOpen(true);
          }}
        >
          <ListFilter size={17} />
          Фильтры{count > 0 && <b>{count}</b>}
        </button>
      </div>
      {!query && count === 0 && (
        <div className="chips presets" aria-label="Быстрые подборки">
          <button onClick={() => change({ ...clean, min_rating: "8" })}>
            <Star size={14} />
            От 8 баллов
          </button>
          <button
            onClick={() =>
              change({ ...clean, year_from: "1990", year_to: "1999" })
            }
          >
            Кино 90-х
          </button>
          <button onClick={() => change({ ...clean, genre: ["Фантастика"] })}>
            Фантастика
          </button>
        </div>
      )}
      {count > 0 && (
        <div className="chips applied">
          {filters.genre.map((g) => (
            <button
              key={g}
              onClick={() =>
                change({
                  ...filters,
                  genre: filters.genre.filter((x) => x !== g),
                })
              }
            >
              {g}
              <X size={12} />
            </button>
          ))}
          {filters.year_from && (
            <button onClick={() => change({ ...filters, year_from: "" })}>
              От {filters.year_from} г.
              <X size={12} />
            </button>
          )}
          {filters.year_to && (
            <button onClick={() => change({ ...filters, year_to: "" })}>
              До {filters.year_to} г.
              <X size={12} />
            </button>
          )}
          {filters.min_rating && (
            <button onClick={() => change({ ...filters, min_rating: "" })}>
              От {filters.min_rating} баллов
              <X size={12} />
            </button>
          )}
          <button onClick={() => change(clean)}>Сбросить всё</button>
        </div>
      )}
      {result.error ? (
        <LoadIssue error={result.error} retry={result.retry} />
      ) : !result.data ? (
        <Loading />
      ) : (
        <Section
          title={query ? "Найденные фильмы" : "Все фильмы"}
          count={result.data.total}
        >
          {result.data.movies.length ? (
            cards(result.data.movies)
          ) : (
            <Empty title="Фильмов не найдено">
              Попробуйте другое название или измените фильтры.
            </Empty>
          )}
          {result.data.pages > 1 && (
            <div className="pagination">
              <button
                className="button"
                disabled={number < 2 || result.busy}
                onClick={() => setNumber(number - 1)}
              >
                <ChevronLeft size={16} />
                Назад
              </button>
              <span>
                {number} из {result.data.pages}
              </span>
              <button
                className="button"
                disabled={number >= result.data.pages || result.busy}
                onClick={() => setNumber(number + 1)}
              >
                Далее
                <ChevronRight size={16} />
              </button>
            </div>
          )}
        </Section>
      )}
      {filterOpen && (
        <Modal title="Фильтры каталога" close={() => setFilterOpen(false)}>
          <form
            className="modal-body form"
            onSubmit={(e) => {
              e.preventDefault();
              change(draft);
              setFilterOpen(false);
            }}
          >
            <fieldset>
              <legend>Жанры</legend>
              <div className="chips">
                {result.data?.genres.map((g) => (
                  <button
                    type="button"
                    key={g}
                    aria-pressed={draft.genre.includes(g)}
                    onClick={() =>
                      setDraft({
                        ...draft,
                        genre: draft.genre.includes(g)
                          ? draft.genre.filter((x) => x !== g)
                          : [...draft.genre, g],
                      })
                    }
                  >
                    {g}
                  </button>
                ))}
              </div>
            </fieldset>
            <div className="two-fields">
              <label>
                Год от
                <input
                  type="number"
                  min="1870"
                  max={draft.year_to || "2100"}
                  value={draft.year_from}
                  onChange={(e) =>
                    setDraft({ ...draft, year_from: e.target.value })
                  }
                />
              </label>
              <label>
                Год до
                <input
                  type="number"
                  min={draft.year_from || "1870"}
                  max="2100"
                  value={draft.year_to}
                  onChange={(e) =>
                    setDraft({ ...draft, year_to: e.target.value })
                  }
                />
              </label>
            </div>
            <fieldset>
              <legend>Минимальная оценка</legend>
              <div className="chips">
                {["", "6", "7", "8", "9"].map((value) => (
                  <button
                    key={value}
                    type="button"
                    aria-pressed={draft.min_rating === value}
                    onClick={() => setDraft({ ...draft, min_rating: value })}
                  >
                    {value ? `От ${value}` : "Любая"}
                  </button>
                ))}
              </div>
            </fieldset>
            <div className="actions">
              <button type="submit" className="button accent">
                Применить
              </button>
              <button
                className="button"
                type="button"
                onClick={() => setDraft(clean)}
              >
                Сбросить
              </button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}

function Recommendations({
  mood,
  setMood,
  version,
  cards,
  login,
  guest,
}: {
  mood: string;
  setMood: (m: string) => void;
  version: number;
  cards: Cards;
  login: () => void;
  guest: boolean;
}) {
  const data = useResource<Recs>(
    recKey(version, mood),
    () => api("recommendations", { mood }),
    true,
  );
  const initial = resourceCache.get(recKey(version, ""))?.data as
    Recs | undefined;
  const moods = data.data?.moods ??
    initial?.moods ?? ["Лёгкое", "Напряжённое", "На подумать"];
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Рекомендации</h1>
          <p>Фильмы по вашим оценкам и любимым историям</p>
        </div>
      </div>
      <div className="chips mood">
        {["", ...moods].map((m) => (
          <button key={m} aria-pressed={m === mood} onClick={() => setMood(m)}>
            {m || "Все настроения"}
          </button>
        ))}
      </div>
      {data.error ? (
        <LoadIssue error={data.error} retry={data.retry} />
      ) : !data.data ? (
        <Loading />
      ) : (
        <>
          {data.data.for_you.length ? (
            <Section title="Для вас">
              {cards(
                data.data.for_you.map(([m]) => m),
                new Map(data.data.for_you.map(([m, r]) => [m.id, r])),
              )}
            </Section>
          ) : (
            <>
              {guest && (
                <div className="inline-note">
                  <span>Войдите, чтобы получить персональную подборку.</span>
                  <button className="subtle" onClick={login}>
                    Войти
                    <ArrowRight size={15} />
                  </button>
                </div>
              )}
              <Section title="Топ по оценкам зрителей">
                {cards(data.data.best)}
              </Section>
            </>
          )}
          {data.data.anchors.map(([anchor, films]) => (
            <Section
              key={anchor.id}
              title={`Если понравился «${anchor.title}»`}
            >
              {cards(films)}
            </Section>
          ))}
        </>
      )}
    </>
  );
}

function UserLibrary({
  profile,
  tab,
  setTab,
  cards,
  open,
  draw,
}: {
  profile: Profile;
  tab: "watch" | "favorites" | "history";
  setTab: (t: "watch" | "favorites" | "history") => void;
  cards: Cards;
  open: (m: Movie) => void;
  draw: () => void;
}) {
  const films = tab === "favorites" ? profile.favorites : profile.watchlist;
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Моя коллекция</h1>
          <p>Сохранённые фильмы и история оценок</p>
        </div>
        {tab === "watch" && films.length > 0 && (
          <button className="button" onClick={draw}>
            <Dice5 size={17} />
            Что посмотреть?
          </button>
        )}
      </div>
      <div className="chips mood">
        {(["watch", "favorites", "history"] as const).map((t, i) => (
          <button key={t} aria-pressed={tab === t} onClick={() => setTab(t)}>
            {["Посмотреть позже", "Избранное", "История оценок"][i]}
          </button>
        ))}
      </div>
      {tab === "history" ? (
        <Section title="История оценок">
          {profile.history.length ? (
            <div className="history">
              {profile.history.map(([m, s]) => (
                <button onClick={() => open(m)} key={m.id}>
                  <Poster movie={m} />
                  <b>
                    {m.title}
                    <small>{m.year}</small>
                  </b>
                  <span className="rating">
                    <Star size={14} />
                    {s} / 10
                  </span>
                </button>
              ))}
            </div>
          ) : (
            <Empty title="Пока нет оценок">
              Оцените просмотренный фильм в его карточке.
            </Empty>
          )}
        </Section>
      ) : (
        <Section
          title={tab === "watch" ? "Посмотреть позже" : "Избранное"}
          count={films.length}
        >
          {films.length ? (
            cards(films)
          ) : (
            <Empty title="Список пока пуст">
              Сохраните фильм в каталоге, чтобы вернуться к нему позже.
            </Empty>
          )}
        </Section>
      )}
    </>
  );
}

function FilmDetail({
  movie,
  close,
  user,
  mark,
  rate,
  compare,
  open,
  person,
}: {
  movie: Movie;
  close: () => void;
  user: UserState;
  mark: (m: Movie, k: Mark) => void;
  rate: (m: Movie, n: number) => void;
  compare: (m: Movie) => void;
  open: (m: Movie) => void;
  person: (q: string) => void;
}) {
  const result = useResource(String(movie.id), () =>
    api("detail", { id: movie.id }),
  );
  const current = result.data?.movie.id === movie.id ? result.data : undefined;
  const names = (raw: string) =>
    parts(raw).map((n) => (
      <button
        key={n}
        className="person"
        onClick={() => person(n.split(" (")[0])}
      >
        {n.split(" (")[0]}
      </button>
    ));
  return (
    <Modal title="Карточка фильма" close={close} wide>
      <div className="modal-body">
        <div className="film-intro">
          <Poster movie={movie} eager />
          <div>
            <div className="detail-meta">
              {movie.year} <span>·</span> {duration(movie.runtime) || "Кино"}
            </div>
            <h2>{movie.title}</h2>
            {movie.original_title !== movie.title && (
              <p className="muted">{movie.original_title}</p>
            )}
            <div className="chips static">
              {parts(movie.genres).map((g) => (
                <span key={g}>{g}</span>
              ))}
            </div>
            <p className="detail-rating">
              <span className="rating">
                <Star size={17} fill="currentColor" />
                {rating(movie.rating)}
              </span>
              <span>{movie.votes.toLocaleString("ru-RU")} голосов</span>
            </p>
            <div className="actions">
              <MarkButton
                kind="watch"
                active={user.watch_ids.includes(movie.id)}
                run={() => mark(movie, "watch")}
              />
              <MarkButton
                kind="favorite"
                active={user.favorite_ids.includes(movie.id)}
                run={() => mark(movie, "favorite")}
              />
              <button className="button" onClick={() => compare(movie)}>
                <PanelsTopLeft size={15} />
                Сравнить
              </button>
            </div>
          </div>
        </div>
        <div className="user-score">
          <strong>Ваша оценка</strong>
          <div>
            {Array.from({ length: 10 }, (_, i) => (
              <button
                key={i}
                aria-label={`Оценить на ${i + 1}`}
                aria-pressed={user.ratings[movie.id] === i + 1}
                onClick={() => rate(movie, i + 1)}
              >
                {i + 1}
              </button>
            ))}
          </div>
        </div>
        <div className="film-story">
          <section>
            <h3>О фильме</h3>
            <p>{movie.overview || "Синопсис пока недоступен."}</p>
            {parts(movie.tags).length > 0 && (
              <div className="story-tags">
                {parts(movie.tags).slice(0, 8).join(" · ")}
              </div>
            )}
          </section>
          <aside>
            {movie.director && (
              <>
                <h4>Режиссура</h4>
                {names(movie.director)}
              </>
            )}
            {movie.cast && (
              <>
                <h4>В ролях</h4>
                {names(movie.cast)}
              </>
            )}
          </aside>
        </div>
        {result.error ? (
          <LoadIssue error={result.error} retry={result.retry} />
        ) : current?.similar_movies.length ? (
          <Section title="Похожие фильмы">
            <div className="similar">
              {current.similar_movies.slice(0, 6).map((m) => (
                <button key={m.id} onClick={() => open(m)}>
                  <Poster movie={m} />
                  <strong>{m.title}</strong>
                  <small>{m.year}</small>
                </button>
              ))}
            </div>
          </Section>
        ) : null}
      </div>
    </Modal>
  );
}

function Account({
  close,
  complete,
}: {
  close: () => void;
  complete: (s: UserState) => void;
}) {
  const [signup, setSignup] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const values = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      complete(
        await api(signup ? "register" : "login", {
          username: String(values.get("username") || "").trim(),
          password: String(values.get("password") || ""),
        }),
      );
    } catch (ex) {
      setError(message(ex));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title={signup ? "Создать аккаунт" : "Вход в CineAI"} close={close}>
      <form className="modal-body form" onSubmit={submit}>
        <label>
          Имя пользователя
          <input
            autoFocus
            name="username"
            autoComplete="username"
            required
            maxLength={60}
          />
        </label>
        <label>
          Пароль
          <input
            name="password"
            type="password"
            required
            minLength={signup ? 8 : 1}
            autoComplete={signup ? "new-password" : "current-password"}
          />
          {signup && <small>Не меньше 8 символов</small>}
        </label>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="button accent" disabled={busy}>
          {signup ? "Зарегистрироваться" : "Войти"}
        </button>
        <button
          type="button"
          className="subtle"
          disabled={busy}
          onClick={() => {
            setError("");
            setSignup(!signup);
          }}
        >
          {signup ? "У меня есть аккаунт" : "Создать аккаунт"}
        </button>
      </form>
    </Modal>
  );
}

function Onboard({ complete }: { complete: (s: UserState) => void }) {
  const [q, setQ] = useState(""),
    [needle, setNeedle] = useState(""),
    [selected, setSelected] = useState<Movie[]>([]),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    const handle = setTimeout(() => setNeedle(q.trim()), 180);
    return () => clearTimeout(handle);
  }, [q]);
  const films = useResource<Movie[]>(needle, async () =>
    needle
      ? (await api("catalog", { q: needle })).movies
      : api("onboarding_movies"),
  );
  const choose = (m: Movie) => {
    setError("");
    if (selected.some((x) => x.id === m.id))
      setSelected(selected.filter((x) => x.id !== m.id));
    else if (selected.length < 5) setSelected([...selected, m]);
    else setError("Выбрано пять фильмов. Уберите один, чтобы добавить другой.");
  };
  async function done(skip = false) {
    if (busy) return;
    setBusy(true);
    try {
      complete(
        await api("onboard", { ids: skip ? [] : selected.map((m) => m.id) }),
      );
    } catch (ex) {
      setError(message(ex));
      setBusy(false);
    }
  }
  return (
    <Modal title="Выберите любимые фильмы" wide close={() => void done(true)}>
      <div className="modal-body">
        <p className="muted">
          Отметьте от трёх до пяти фильмов для первой персональной подборки.
        </p>
        <label className="inline-search">
          <Search size={17} />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Найти свой фильм"
            aria-label="Найти фильм для подборки"
          />
        </label>
        {selected.length > 0 && (
          <div className="chips applied">
            {selected.map((m) => (
              <button key={m.id} onClick={() => choose(m)}>
                {m.title}
                <X size={13} />
              </button>
            ))}
          </div>
        )}
        {films.error ? (
          <LoadIssue error={films.error} retry={films.retry} />
        ) : !films.data ? (
          <Loading />
        ) : films.data.length ? (
          <div className="movie-grid onboard-grid">
            {films.data.map((m) => (
              <MovieCard
                key={m.id}
                movie={m}
                choose={choose}
                open={choose}
                selected={selected.some((x) => x.id === m.id)}
              />
            ))}
          </div>
        ) : (
          <Empty title="Фильм не найден" />
        )}
      </div>
      <div className="modal-foot">
        {error ? (
          <span className="error">{error}</span>
        ) : (
          <span>Выбрано {selected.length} из 5</span>
        )}
        <button className="button" disabled={busy} onClick={() => done(true)}>
          Пропустить
        </button>
        <button
          className="button accent"
          disabled={selected.length < 3 || busy}
          onClick={() => done()}
        >
          Открыть подборку
        </button>
      </div>
    </Modal>
  );
}

function Compare({
  movies,
  remove,
  open,
  add,
}: {
  movies: Movie[];
  remove: (id: number) => void;
  open: (m: Movie) => void;
  add: () => void;
}) {
  const rows: [string, (m: Movie) => string][] = [
    ["Год", (m) => String(m.year || "—")],
    ["Оценка зрителей", (m) => rating(m.rating)],
    ["Голосов", (m) => m.votes.toLocaleString("ru-RU")],
    ["Длительность", (m) => duration(m.runtime)],
    ["Жанры", (m) => parts(m.genres).join(", ")],
    ["Режиссура", (m) => parts(m.director).join(", ")],
    ["В ролях", (m) => parts(m.cast).slice(0, 4).join(", ")],
  ];
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Сравнение</h1>
          <p>Выберите два фильма и сравните их рядом</p>
        </div>
      </div>
      <div className="compare-grid">
        {[0, 1].map((i) =>
          movies[i] ? (
            <CompareItem
              key={movies[i].id}
              movie={movies[i]}
              open={() => open(movies[i])}
              remove={() => remove(movies[i].id)}
            />
          ) : (
            <button key={i} className="add-film" onClick={add}>
              <Plus />
              Выбрать фильм
            </button>
          ),
        )}
      </div>
      {movies.length > 0 && (
        <table className="compare-table">
          <thead>
            <tr>
              <th>Характеристика</th>
              {movies.map((m) => (
                <th key={m.id}>{m.title}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([name, value]) => (
              <tr key={name}>
                <th>{name}</th>
                {movies.map((m) => (
                  <td key={m.id}>{value(m) || "—"}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

function Evening({
  films,
  close,
  open,
}: {
  films: Movie[];
  close: () => void;
  open: (m: Movie) => void;
}) {
  const [short, setShort] = useState(false),
    [seed, setSeed] = useState(() => Math.random());
  const eligible = films.filter(
    (m) => !short || (m.runtime && m.runtime <= 120),
  );
  const i = Math.min(eligible.length - 1, Math.floor(seed * eligible.length)),
    current = eligible[i];
  return (
    <Modal title="Что посмотреть?" close={close}>
      <div className="modal-body">
        <label className="checkbox">
          <input
            type="checkbox"
            checked={short}
            onChange={(e) => setShort(e.target.checked)}
          />
          До двух часов
        </label>
        {current ? (
          <div className="evening">
            <Poster movie={current} eager />
            <h3>{current.title}</h3>
            <p>
              {current.year} · {parts(current.genres).slice(0, 2).join(", ")} ·{" "}
              {duration(current.runtime)}
            </p>
            <div className="actions">
              <button className="button accent" onClick={() => open(current)}>
                Открыть фильм
              </button>
              <button
                className="button"
                disabled={eligible.length < 2}
                onClick={() =>
                  setSeed(
                    (((i +
                      1 +
                      Math.floor(Math.random() * (eligible.length - 1))) %
                      eligible.length) +
                      0.5) /
                      eligible.length,
                  )
                }
              >
                <Dice5 size={16} />
                Другой фильм
              </button>
            </div>
          </div>
        ) : (
          <Empty title="Подходящих фильмов нет">
            Попробуйте снять ограничение длительности.
          </Empty>
        )}
      </div>
    </Modal>
  );
}

export default function App() {
  const boot = useResource("boot", () => api("bootstrap"));
  const [user, setUser] = useState<UserState | null>(null),
    [home, setHome] = useState<Home | null>(null);
  const [page, setPage] = useState<Page>("home"),
    [collapsed, setCollapsed] = useState(false),
    [drawer, setDrawer] = useState(false);
  const [query, setQuery] = useState(""),
    [needle, setNeedle] = useState(""),
    [filters, setFilters] = useState(clean),
    [number, setNumber] = useState(1);
  const [suggest, setSuggest] = useState(false),
    [highlight, setHighlight] = useState(-1);
  const [mood, setMood] = useState(""),
    [tab, setTab] = useState<"watch" | "favorites" | "history">("watch"),
    [heroIndex, setHeroIndex] = useState(0);
  const [film, setFilm] = useState<Movie | null>(null),
    [account, setAccount] = useState(false),
    [evening, setEvening] = useState(false);
  const [compare, setCompare] = useState<Movie[]>([]),
    [replace, setReplace] = useState<Movie | null>(null),
    [version, setVersion] = useState(0);
  const [toast, setToast] = useState(""),
    [homeGenre, setHomeGenre] = useState("");
  const [comparePicking, setComparePicking] = useState(false);
  const main = useRef<HTMLElement>(null),
    search = useRef<HTMLInputElement>(null),
    searchBox = useRef<HTMLDivElement>(null);
  const positions = useRef<Partial<Record<Page, number>>>({});
  const lock = useRef(false);
  useEffect(() => {
    if (!boot.data) return;
    setHome(boot.data.home);
    setUser(boot.data.user);
    void prefetch(catalogKey("", clean, 1), () =>
      api("catalog", { q: "", ...clean, page: 1 }),
    ).catch(() => {});
  }, [boot.data]);
  useEffect(() => {
    if (!user) return;
    void prefetch(recKey(version, ""), () =>
      api("recommendations", { mood: "" }),
    ).catch(() => {});
  }, [user, version]);
  useEffect(() => {
    if (toast) {
      const t = setTimeout(() => setToast(""), 3300);
      return () => clearTimeout(t);
    }
  }, [toast]);
  const go = useCallback(
    (p: Page) => {
      if (p !== page) {
        positions.current[page] = main.current?.scrollTop || 0;
        setPage(p);
      }
      setDrawer(false);
      setSuggest(false);
      setFilm(null);
      setEvening(false);
    },
    [page],
  );
  useEffect(() => {
    const node = main.current;
    if (!node) return;
    const desired = positions.current[page] || 0;
    node.scrollTop = desired;
    if (!desired) return;
    const child = node.firstElementChild;
    if (!child) return;
    const observer = new ResizeObserver(() => {
      node.scrollTop = desired;
      if (node.scrollTop >= desired - 1) observer.disconnect();
    });
    observer.observe(child);
    const stop = () => observer.disconnect();
    node.addEventListener("wheel", stop, { once: true });
    node.addEventListener("pointerdown", stop, { once: true });
    return () => {
      observer.disconnect();
      node.removeEventListener("wheel", stop);
      node.removeEventListener("pointerdown", stop);
    };
  }, [page]);
  useEffect(() => {
    const t = setTimeout(() => {
      setNeedle(query.trim());
      setHighlight(-1);
    }, 150);
    return () => clearTimeout(t);
  }, [query]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "k" &&
        !document.querySelector("dialog[open]")
      ) {
        e.preventDefault();
        search.current?.focus();
        search.current?.select();
        setSuggest(true);
      }
      if (e.key === "Escape") {
        setSuggest(false);
        setDrawer(false);
      }
    };
    const outside = (e: PointerEvent) => {
      if (!searchBox.current?.contains(e.target as Node)) setSuggest(false);
    };
    window.addEventListener("keydown", key);
    window.addEventListener("pointerdown", outside);
    return () => {
      window.removeEventListener("keydown", key);
      window.removeEventListener("pointerdown", outside);
    };
  }, []);
  const suggestions = useResource<Movie[]>(
    String(suggest) + needle,
    async () =>
      suggest && needle
        ? (await api("catalog", { q: needle })).movies.slice(0, 5)
        : [],
  );
  const profile = useResource<Profile | null>(
    JSON.stringify([
      user?.username,
      version,
      page === "profile" || page === "library",
    ]),
    () =>
      user?.username && (page === "profile" || page === "library")
        ? api("profile")
        : Promise.resolve(null),
  );
  const open = (movie: Movie) => {
    setFilm(movie);
    setSuggest(false);
    setDrawer(false);
    setEvening(false);
    void api("record_view", { id: movie.id })
      .then(() =>
        setHome((h) =>
          h
            ? {
                ...h,
                recent: [
                  movie,
                  ...h.recent.filter((m) => m.id !== movie.id),
                ].slice(0, 12),
              }
            : h,
        ),
      )
      .catch((e) => setToast(message(e)));
  };
  function showSearch(value: string, f = filters) {
    setQuery(value);
    setNeedle(value.trim());
    setNumber(1);
    setFilters(f);
    positions.current.search = 0;
    go("search");
    main.current?.scrollTo(0, 0);
  }
  function addCompare(movie: Movie) {
    if (compare.some((m) => m.id === movie.id)) {
      go("compare");
      setComparePicking(false);
      return;
    }
    if (compare.length === 2) {
      setReplace(movie);
      return;
    }
    setCompare([...compare, movie]);
    setComparePicking(false);
    go("compare");
  }
  function selectFilm(movie: Movie) {
    if (comparePicking && page === "search") addCompare(movie);
    else open(movie);
  }
  const updateUser = (s: UserState) => {
    setUser(s);
    setVersion((v) => v + 1);
  };
  async function refreshHome() {
    try {
      const b = await api("bootstrap");
      setHome(b.home);
    } catch (e) {
      setToast(message(e));
    }
  }
  function completeAuth(s: UserState) {
    setAccount(false);
    updateUser(s);
    void refreshHome();
  }
  async function mutate(movie: Movie, kind: Mark | "rate", score?: number) {
    if (!user?.username) {
      if (!film) setFilm(movie);
      setAccount(true);
      return;
    }
    if (lock.current) return;
    lock.current = true;
    try {
      const s =
        kind === "rate"
          ? await api("rate", { id: movie.id, score: score! })
          : await api(kind === "watch" ? "toggle_watch" : "toggle_favorite", {
              id: movie.id,
            });
      updateUser(s);
      setToast(
        kind === "rate"
          ? "Оценка сохранена"
          : kind === "watch"
            ? s.watch_ids.includes(movie.id)
              ? "Добавлено в «Посмотреть позже»"
              : "Удалено из списка"
            : s.favorite_ids.includes(movie.id)
              ? "Добавлено в избранное"
              : "Удалено из избранного",
      );
    } catch (e) {
      setToast(message(e));
    } finally {
      lock.current = false;
    }
  }
  async function logout() {
    try {
      updateUser(await api("logout"));
      setCompare([]);
      setComparePicking(false);
      setMood("");
      positions.current = {};
      go("home");
      void refreshHome();
    } catch (e) {
      setToast(message(e));
    }
  }
  const cards: Cards = (movies, reasons) => (
    <div className="movie-grid">
      {movies.map((m, i) => (
        <MovieCard
          key={m.id}
          movie={m}
          open={selectFilm}
          eager={i < 6}
          save={(m) => void mutate(m, "watch")}
          marked={user?.watch_ids.includes(m.id)}
          reason={reasons?.get(m.id)}
        />
      ))}
    </div>
  );
  const rows = suggest && needle && suggestions.data ? suggestions.data : [];
  if (!user || !home)
    return (
      <div className="launch">
        <img alt="CineAI" src={logo} />
        {boot.error ? (
          <LoadIssue error={boot.error} retry={boot.retry} />
        ) : (
          <Loading />
        )}
      </div>
    );
  const libraryGate = !user.username ? (
    <Empty
      title="Ваша коллекция фильмов"
      action={() => setAccount(true)}
      label="Войти"
    >
      Войдите, чтобы сохранять фильмы и вести историю оценок.
    </Empty>
  ) : profile.error ? (
    <LoadIssue error={profile.error} retry={profile.retry} />
  ) : !profile.data ? (
    <Loading />
  ) : null;
  return (
    <div
      className={`app-shell ${collapsed ? "rail-collapsed" : ""} ${drawer ? "drawer-open" : ""}`}
    >
      {drawer && (
        <button
          className="nav-scrim"
          onClick={() => setDrawer(false)}
          aria-label="Закрыть меню"
        />
      )}
      <aside className="sidebar">
        <div className="brand-row">
          <button
            className="brand"
            onClick={() => go("home")}
            aria-label="CineAI, главная"
          >
            <img src={logo} alt="" />
            <strong>CineAI</strong>
          </button>
          <button
            className="icon-button rail-toggle"
            title="Свернуть меню"
            aria-label="Свернуть меню"
            onClick={() => setCollapsed(!collapsed)}
          >
            <PanelLeftClose size={16} />
          </button>
        </div>
        <nav aria-label="Разделы CineAI">
          {navItems.map(({ key, icon: Icon }, i) => (
            <div key={key}>
              {i === 3 && <div className="nav-divider" />}
              <button
                className={`nav-button ${page === key ? "active" : ""}`}
                onClick={() => {
                  setComparePicking(false);
                  go(key);
                }}
                aria-current={page === key ? "page" : undefined}
                title={pages[key]}
              >
                <Icon size={19} />
                <span>{pages[key]}</span>
              </button>
            </div>
          ))}
        </nav>
        {home.recent.length > 0 && (
          <section className="recent-nav">
            <p>Недавно открытые</p>
            {home.recent.slice(0, 4).map((m) => (
              <button key={m.id} onClick={() => open(m)}>
                <Poster movie={m} />
                <span>
                  {m.title}
                  <small>{m.year}</small>
                </span>
              </button>
            ))}
          </section>
        )}
        <div className="sidebar-bottom">
          <button
            className="nav-button profile-link"
            onClick={() => (user.username ? go("profile") : setAccount(true))}
            title={user.username || "Войти в профиль"}
          >
            <CircleUserRound size={22} />
            <span>
              {user.username || "Войти в профиль"}
              {user.username && <small>Мой профиль</small>}
            </span>
          </button>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <button
            className="icon-button menu-toggle"
            aria-label="Открыть меню"
            onClick={() => {
              if (window.innerWidth <= 760) setDrawer(true);
              else setCollapsed(!collapsed);
            }}
          >
            <Menu size={20} />
          </button>
          <div className="global-search" ref={searchBox}>
            <Search size={18} />
            <input
              ref={search}
              placeholder="Найти фильм, актёра или режиссёра"
              value={query}
              role="combobox"
              aria-label="Поиск фильмов"
              aria-expanded={!!rows.length}
              aria-controls="film-suggestions"
              aria-activedescendant={
                highlight >= 0 ? `suggest-${highlight}` : undefined
              }
              onChange={(e) => {
                setQuery(e.target.value);
                setNumber(1);
                setSuggest(true);
              }}
              onClick={() => setSuggest(true)}
              onBlur={(e) => {
                if (!searchBox.current?.contains(e.relatedTarget as Node))
                  setSuggest(false);
              }}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown" && rows.length) {
                  e.preventDefault();
                  setHighlight((n) => (n + 1) % rows.length);
                } else if (e.key === "ArrowUp" && rows.length) {
                  e.preventDefault();
                  setHighlight((n) => (n - 1 + rows.length) % rows.length);
                } else if (e.key === "Enter") {
                  e.preventDefault();
                  if (highlight >= 0 && rows[highlight])
                    selectFilm(rows[highlight]);
                  else showSearch(query, clean);
                }
              }}
            />
            {query ? (
              <button
                className="icon-button clear-search"
                aria-label="Очистить поиск"
                onClick={() => {
                  setQuery("");
                  setNeedle("");
                  setNumber(1);
                  search.current?.focus();
                }}
              >
                <X size={15} />
              </button>
            ) : (
              <kbd>Ctrl K</kbd>
            )}
            {rows.length > 0 && (
              <div className="suggestions" role="listbox" id="film-suggestions">
                {rows.map((m, i) => (
                  <button
                    role="option"
                    aria-selected={highlight === i}
                    id={`suggest-${i}`}
                    key={m.id}
                    onClick={() => selectFilm(m)}
                  >
                    <Poster movie={m} />
                    <span>
                      <b>{m.title}</b>
                      <small>
                        {m.year} · {parts(m.genres)[0]}
                      </small>
                    </span>
                    <ArrowUpRight size={15} />
                  </button>
                ))}
                <button
                  className="all-results"
                  onClick={() => showSearch(query, clean)}
                >
                  Все результаты
                  <ArrowRight size={14} />
                </button>
              </div>
            )}
          </div>
          <button
            className="top-collection"
            onClick={() => {
              setTab("watch");
              go("library");
            }}
            title="Посмотреть позже"
          >
            <Bookmark size={17} />
            <span>Посмотреть позже</span>
          </button>
        </header>
        <main ref={main} className="main-scroll">
          <div className="page" key={page}>
            {page === "home" && (
              <>
                <div className="page-heading">
                  <div>
                    <h1>Главная</h1>
                  </div>
                </div>
                <Hero
                  films={home.featured}
                  index={heroIndex}
                  change={setHeroIndex}
                  open={open}
                />
                <Section title="Топ по оценкам зрителей">
                  {cards(home.best)}
                </Section>
                {Object.keys(home.collections).length > 0 && (
                  <Section
                    title="По жанрам"
                    action={() =>
                      showSearch("", {
                        ...clean,
                        genre: [homeGenre || Object.keys(home.collections)[0]],
                      })
                    }
                    actionLabel="В каталог"
                  >
                    <div className="chips mood">
                      {Object.keys(home.collections).map((g) => (
                        <button
                          key={g}
                          aria-pressed={
                            g ===
                            (homeGenre || Object.keys(home.collections)[0])
                          }
                          onClick={() => setHomeGenre(g)}
                        >
                          {g}
                        </button>
                      ))}
                    </div>
                    {cards(
                      home.collections[homeGenre] ||
                        Object.values(home.collections)[0],
                    )}
                  </Section>
                )}
                {home.recent.length > 0 && (
                  <Section title="Недавно открытые">
                    {cards(home.recent)}
                  </Section>
                )}
              </>
            )}
            {page === "search" && (
              <>
                {comparePicking && (
                  <div className="inline-note">
                    Выберите фильм для сравнения
                    <button
                      className="subtle"
                      onClick={() => setComparePicking(false)}
                    >
                      Отмена
                    </button>
                  </div>
                )}
                <CatalogPage
                  query={needle}
                  filters={filters}
                  change={(f) => {
                    setFilters(f);
                    setNumber(1);
                  }}
                  number={number}
                  setNumber={(n) => {
                    setNumber(n);
                    main.current?.scrollTo(0, 0);
                  }}
                  cards={cards}
                />
              </>
            )}
            {page === "recs" && (
              <Recommendations
                mood={mood}
                setMood={setMood}
                version={version}
                cards={cards}
                login={() => setAccount(true)}
                guest={!user.username}
              />
            )}
            {page === "library" &&
              (libraryGate ||
                (profile.data && (
                  <UserLibrary
                    profile={profile.data}
                    tab={tab}
                    setTab={setTab}
                    cards={cards}
                    open={open}
                    draw={() => setEvening(true)}
                  />
                )))}
            {page === "compare" && (
              <Compare
                movies={compare}
                remove={(id) => setCompare(compare.filter((m) => m.id !== id))}
                open={open}
                add={() => {
                  setComparePicking(true);
                  showSearch("", clean);
                }}
              />
            )}
            {page === "profile" &&
              (libraryGate ||
                (profile.data && (
                  <>
                    <div className="page-heading">
                      <div>
                        <h1>{user.username}</h1>
                        <p>Мой профиль</p>
                      </div>
                      <button className="button" onClick={logout}>
                        <LogOut size={16} />
                        Выйти
                      </button>
                    </div>
                    <div className="stats">
                      <div>
                        <small>Просмотрено</small>
                        <b>{profile.data.stats.count}</b>
                      </div>
                      <div>
                        <small>Средняя оценка</small>
                        <b>{rating(profile.data.stats.average)}</b>
                      </div>
                      <div>
                        <small>Любимые жанры</small>
                        <strong>
                          {profile.data.stats.genres.join(", ") || "—"}
                        </strong>
                      </div>
                    </div>
                    <Section
                      title="Посмотреть позже"
                      action={() => {
                        setTab("watch");
                        go("library");
                      }}
                    >
                      {profile.data.watchlist.length ? (
                        cards(profile.data.watchlist.slice(0, 6))
                      ) : (
                        <Empty title="Пока нет сохранённых фильмов" />
                      )}
                    </Section>
                    <Section
                      title="История оценок"
                      action={() => {
                        setTab("history");
                        go("library");
                      }}
                    >
                      {profile.data.history.length ? (
                        cards(
                          profile.data.history.slice(0, 6).map(([m]) => m),
                          new Map(
                            profile.data.history.map(([m, s]) => [
                              m.id,
                              `Ваша оценка: ${s} из 10`,
                            ]),
                          ),
                        )
                      ) : (
                        <Empty title="Пока нет оценок" />
                      )}
                    </Section>
                  </>
                )))}
          </div>
        </main>
      </div>
      {film && !account && !user.needs_onboarding && !replace && (
        <FilmDetail
          key={film.id}
          movie={film}
          close={() => setFilm(null)}
          user={user}
          mark={(m, k) => void mutate(m, k)}
          rate={(m, n) => void mutate(m, "rate", n)}
          compare={addCompare}
          open={open}
          person={(q) => showSearch(q, clean)}
        />
      )}
      {account && (
        <Account close={() => setAccount(false)} complete={completeAuth} />
      )}
      {!account && user.needs_onboarding && (
        <Onboard
          complete={(s) => {
            completeAuth(s);
            if (!film) go("recs");
          }}
        />
      )}
      {replace && (
        <Modal
          title="Заменить фильм в сравнении"
          close={() => setReplace(null)}
        >
          <div className="modal-body form">
            <p>Какой фильм заменить на «{replace.title}»?</p>
            {compare.map((m, i) => (
              <button
                key={m.id}
                className="button"
                onClick={() => {
                  setCompare(compare.map((x, j) => (i === j ? replace : x)));
                  setReplace(null);
                  setComparePicking(false);
                  go("compare");
                }}
              >
                {m.title}
              </button>
            ))}
          </div>
        </Modal>
      )}
      {evening && profile.data && (
        <Evening
          films={profile.data.watchlist}
          close={() => setEvening(false)}
          open={open}
        />
      )}
      {toast && (
        <div className="toast" role="status">
          {toast}
          <button aria-label="Скрыть уведомление" onClick={() => setToast("")}>
            <X size={14} />
          </button>
        </div>
      )}
    </div>
  );
}
