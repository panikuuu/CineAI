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
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CircleUserRound,
  Clapperboard,
  Compass,
  Dice5,
  Download,
  House,
  Library,
  ListFilter,
  LoaderCircle,
  LogOut,
  Menu,
  Moon,
  PanelLeftClose,
  PanelsTopLeft,
  Plus,
  RefreshCw,
  Search,
  Star,
  UsersRound,
  X,
} from "lucide-react";
import {
  api,
  type FeedbackKind,
  type Movie,
  type UserState,
  type Home,
  type Profile,
  type Catalog,
  type Recommendations as Recs,
} from "./client";
import {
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
import Compare from "./Compare";
import CatalogYearField from "./CatalogYearField";
import Tonight from "./Tonight";
import Spotlight from "./Spotlight";
import HomeShelf from "./HomeShelf";
import HomeDiscovery from "./HomeDiscovery";
import { ReviewPanel } from "./FilmExtras";
import { FilmRating } from "./FilmRating";
import { personalScore, type PersonalRating } from "./ratings";
import FilmFrames from "./FilmFrames";
import FilmHeader from "./FilmHeader";
import { movieMedia } from "./film-media";
import FranchiseShelf from "./FranchiseShelf";
import FranchiseTimeline from "./FranchiseTimeline";
import Duo from "./Duo";
import SwipeOnboarding from "./SwipeOnboarding";
import QuickFilm from "./QuickFilm";
import LetterboxdImport from "./LetterboxdImport";
import EveningQueue, { TonightChoice } from "./EveningQueue";
import { MovieActions, type OpenMovie } from "./movie-actions";
import { useEvening } from "./use-evening";
import "./evening-workspace.css";

type Page =
  "home" | "search" | "recs" | "library" | "compare" | "duo" | "profile";
type SearchFilters = {
  genre: string[];
  year_from: string;
  year_to: string;
  min_rating: string;
};
type Mark = "watch" | "favorite";
const libraryTabs = {
  watch: "Посмотреть позже",
  favorites: "Избранное",
  seen: "Просмотрено",
  history: "История оценок",
};
type LibraryTab = keyof typeof libraryTabs;
type Preview = { films: Movie[]; position: number; feedVersion: string; rotation: number; initialTrailer: boolean; reasons?: ReadonlyMap<number, string> };
const popularGenres = [
  "Драма", "Комедия", "Боевик", "Триллер",
  "Фантастика", "Приключения", "Детектив", "Ужасы",
];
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
  duo: "Киновечер на двоих",
  profile: "Мой профиль",
};
const navItems = [
  { key: "home", icon: House },
  { key: "search", icon: Search },
  { key: "recs", icon: Compass },
  { key: "library", icon: Library },
  { key: "compare", icon: PanelsTopLeft },
  { key: "duo", icon: UsersRound },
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
const recKey = (version: string, mood: string) => `recs:${version}:${mood}`;

const rotationKey = "cineai:recommendation-rotation";
function readRotation() {
  try {
    const value = Number(localStorage.getItem(rotationKey));
    return Number.isInteger(value) && value >= 0 && value < 2 ** 31 ? value : 0;
  } catch {
    return 0;
  }
}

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
type Cards = (
  movies: Movie[],
  reasons?: Map<number, string>,
  feedback?: boolean,
) => ReactNode;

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
  const [genresExpanded, setGenresExpanded] = useState(false);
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
  const genres = result.data?.genres ?? [];
  const mainGenres = popularGenres.filter((genre) => genres.includes(genre));
  const moreGenres = genres.filter((genre) => !popularGenres.includes(genre));
  const genreChip = (genre: string) => (
    <button
      type="button"
      key={genre}
      aria-pressed={draft.genre.includes(genre)}
      onClick={() =>
        setDraft((current) => ({
          ...current,
          genre: current.genre.includes(genre)
            ? current.genre.filter((value) => value !== genre)
            : [...current.genre, genre],
        }))
      }
    >
      {genre}
    </button>
  );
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
            setGenresExpanded(false);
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
          <button
            onClick={() => change({ ...clean, genre: ["Русскоязычное кино"] })}
          >
            Русскоязычное кино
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
            className="modal-body form catalog-filters"
            onSubmit={(e) => {
              e.preventDefault();
              change(draft);
              setFilterOpen(false);
            }}
          >
            <fieldset>
              <legend>Жанры{draft.genre.length > 0 && <span> · {draft.genre.length}</span>}</legend>
              <div
                key={genresExpanded ? "all-genres" : "popular-genres"}
                id="catalog-genres"
                className="chips catalog-genre-list"
                data-expanded={genresExpanded}
              >
                {(genresExpanded ? [...mainGenres, ...moreGenres] : mainGenres).map(genreChip)}
              </div>
              {moreGenres.length > 0 && (
                <button
                  type="button"
                  className="icon-button catalog-genre-toggle"
                  aria-label={genresExpanded ? "Свернуть список жанров" : "Показать все жанры"}
                  aria-expanded={genresExpanded}
                  aria-controls="catalog-genres"
                  onClick={() => setGenresExpanded((expanded) => !expanded)}
                >
                  <ChevronDown size={18} aria-hidden="true" />
                </button>
              )}
            </fieldset>
            <div className="two-fields">
              <CatalogYearField
                label="Год от"
                max={Number(draft.year_to) || 2100}
                value={draft.year_from}
                onChange={(year_from) => setDraft({ ...draft, year_from })}
              />
              <CatalogYearField
                label="Год до"
                min={Number(draft.year_from) || 1870}
                value={draft.year_to}
                onChange={(year_to) => setDraft({ ...draft, year_to })}
              />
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
  open,
  save,
  watchIds,
  feedback,
  login,
  guest,
  hidden,
  rotation,
  refresh,
}: {
  mood: string;
  setMood: (m: string) => void;
  version: string;
  open: OpenMovie;
  save?: (movie: Movie) => void;
  watchIds: number[];
  feedback?: (movie: Movie, kind: FeedbackKind) => void;
  login: () => void;
  guest: boolean;
  hidden: Set<number>;
  rotation: number;
  refresh: () => void;
}) {
  const data = useResource<Recs>(
    recKey(version, mood),
    () => api("recommendations", { mood, rotation }),
    true,
  );
  const initial = resourceCache.get(recKey(version, ""))?.data as
    Recs | undefined;
  const last = useRef<{ mood: string; data: Recs } | undefined>(undefined);
  if (data.data) last.current = { mood, data: data.data };
  const results =
    data.data ?? (last.current?.mood === mood ? last.current.data : undefined);
  const moods = results?.moods ??
    initial?.moods ?? ["Лёгкое", "Напряжённое", "На подумать"];
  const shelfProps = { open, save, watchIds, hidden, feedback };
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Рекомендации</h1>
          <p>Фильмы по вашим оценкам и любимым историям</p>
        </div>
        <button type="button" className="button" disabled={data.busy} aria-busy={data.busy} onClick={refresh}>
          <RefreshCw size={16} aria-hidden="true" /> Другие варианты
        </button>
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
      ) : !results ? (
        <Loading />
      ) : (
        <>
          {results.for_you.length ? (
            <Section title="Для вас">
              <FranchiseShelf items={results.series} {...shelfProps} />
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
                <FranchiseShelf items={results.series} {...shelfProps} />
              </Section>
            </>
          )}
          {results.anchor_series.map(([anchor, cards]) => (
            <Section
              key={anchor.id}
              title={`Если понравился «${anchor.title}»`}
            >
              <FranchiseShelf items={cards} {...shelfProps} />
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
  ratingDetails,
}: {
  profile: Profile;
  tab: LibraryTab;
  setTab: (t: LibraryTab) => void;
  cards: Cards;
  open: (m: Movie) => void;
  draw: () => void;
  ratingDetails: Partial<Record<string, PersonalRating>>;
}) {
  const films = {
    watch: profile.watchlist,
    favorites: profile.favorites,
    seen: profile.seen,
  };
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Моя коллекция</h1>
          <p>Сохранённые и просмотренные фильмы, история оценок</p>
        </div>
        {tab === "watch" && films.watch.length > 0 && (
          <button className="button" onClick={draw}>
            <Dice5 size={17} />
            Что посмотреть?
          </button>
        )}
      </div>
      <div className="chips mood">
        {(Object.keys(libraryTabs) as LibraryTab[]).map((t) => (
          <button key={t} aria-pressed={tab === t} onClick={() => setTab(t)}>
            {libraryTabs[t]}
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
                    {personalScore(ratingDetails[m.id]?.total ?? s)}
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
        <Section title={libraryTabs[tab]} count={films[tab].length}>
          {films[tab].length ? (
            cards(films[tab])
          ) : tab === "seen" ? (
            <Empty title="Пока нет просмотренных фильмов">
              Нажмите «Уже смотрел» у фильма в рекомендациях.
            </Empty>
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
  planned,
  plan,
  compare,
  open,
  person,
  facet,
  onUpdate,
  login,
  onTrailer,
}: {
  movie: Movie;
  close: () => void;
  user: UserState;
  mark: (m: Movie, k: Mark) => void;
  planned: boolean;
  plan: (m: Movie) => void;
  compare: (m: Movie) => void;
  open: (m: Movie) => void;
  person: (q: string) => void;
  facet: (genre: string) => void;
  onUpdate: (user: UserState) => void;
  login: () => void;
  onTrailer: (movie: Movie) => void;
}) {
  const result = useResource(String(movie.id), () =>
    api("detail", { id: movie.id }),
  );
  const media = useResource(`media:${movie.id}`, () => movieMedia(movie.id));
  const current = result.data?.movie.id === movie.id ? result.data : undefined;
  const genres = parts(movie.genres);
  const facets = (movie.facets ?? []).filter((genre) => !genres.includes(genre));
  const metadata = [movie.year, duration(movie.runtime), genres.join(", ")].filter(Boolean);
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
    <Modal title={movie.title} close={close} wide>
      <div className="film-panorama">
        <FilmHeader movie={movie} media={media.data} onTrailer={() => onTrailer(movie)}
          actions={(
            <>
              <button type="button" className={`button${planned ? " marked" : ""}`} aria-pressed={planned} onClick={() => plan(movie)}>
                {planned ? <Check size={16} /> : <Moon size={16} />}
                {planned ? "В списке на вечер" : "На вечер"}
              </button>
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
              <button type="button" className="button" onClick={() => compare(movie)}>
                <PanelsTopLeft size={15} />
                Сравнить
              </button>
            </>
          )}>
          {movie.original_title && movie.original_title !== movie.title && (
            <p className="film-original">{movie.original_title}</p>
          )}
          <h2>{movie.title}</h2>
          <div className="film-cover-metadata">
            {movie.rating > 0 && (
              <span className="rating" title={`${movie.votes.toLocaleString("ru-RU")} голосов`}>
                <Star size={16} fill="currentColor" />
                {rating(movie.rating)}
              </span>
            )}
            {metadata.map((value) => <span key={value}>{value}</span>)}
          </div>
        </FilmHeader>
        <FilmFrames key={movie.id} movie={movie} media={media.data} panorama />
        <div className="film-panorama-reading">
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
            {(movie.director || movie.cast) && (
              <aside>
                {movie.director && (
                  <>
                    <h4>Режиссёр</h4>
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
            )}
          </div>
          <FilmRating id={movie.id} user={user} login={login} onUpdate={onUpdate} compact />
        </div>
        {facets.length > 0 && (
          <section className="film-facets" aria-labelledby="film-facets-title">
            <h3 id="film-facets-title">Жанры и темы</h3>
            <div className="chips">
              {facets.map((genre) => <button type="button" key={genre} onClick={() => facet(genre)}>{genre}</button>)}
            </div>
          </section>
        )}
        {current?.franchise && <FranchiseTimeline key={current.franchise.title} franchise={current.franchise} id={movie.id} open={open} />}
        <ReviewPanel
          key={movie.id}
          movie={movie}
          user={user}
          onUpdate={onUpdate}
          login={login}
        />
        {result.error ? (
          <LoadIssue error={result.error} retry={result.retry} />
        ) : current?.next_to_watch.length ? (
          <Section title="Что посмотреть дальше">
            <FranchiseShelf items={current.next_to_watch} open={open} />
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
    <Modal title={signup ? "Создать аккаунт" : "Вход в Mise"} close={close}>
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
    [tab, setTab] = useState<LibraryTab>("watch"),
    [heroIndex, setHeroIndex] = useState(0);
  const [film, setFilm] = useState<Movie | null>(null),
    [account, setAccount] = useState(false),
    [evening, setEvening] = useState(false);
  const [preview, setPreview] = useState<Preview>();
  const [importRatings, setImportRatings] = useState(false);
  const [queue, setQueue] = useState(false);
  const previewSource = useRef<HTMLElement | null>(null);
  const { plan, apply: applyEvening } = useEvening(user?.username);
  const chosen = plan.films.find((movie) => movie.id === plan.chosen);
  const previewMovie = preview?.films[preview.position];
  const [compare, setCompare] = useState<Movie[]>([]),
    [replace, setReplace] = useState<Movie | null>(null),
    [replaceTonight, setReplaceTonight] = useState<Movie | null>(null),
    [version, setVersion] = useState(0);
  const [browsing, setBrowsing] = useState(0);
  const [rotation, setRotation] = useState(() => (readRotation() + 1) % (2 ** 31));
  const feedVersion = `${version}/${browsing}/${rotation}`;
  const shownFeed = preview?.feedVersion ?? feedVersion;
  const shownRotation = preview?.rotation ?? rotation;
  useEffect(() => {
    try { localStorage.setItem(rotationKey, String(rotation)); } catch { /* Rotation still works in this session. */ }
  }, [rotation]);
  const [toast, setToast] = useState(""),
    [homeGenre, setHomeGenre] = useState("");
  const [comparePicking, setComparePicking] = useState(false);
  const [undoFeedback, setUndoFeedback] = useState<{
    movie: Movie;
    kind: FeedbackKind;
    message: string;
  }>();
  const hidden = new Set([
    ...(user?.seen_ids ?? []),
    ...(user?.less_ids ?? []),
  ]);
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
    let live = true;
    let timer = 0;
    function scheduleNextDay() {
      const boundary = new Date();
      boundary.setHours(24, 0, 1, 0);
      timer = window.setTimeout(() => {
        void api("bootstrap").then(({ home }) => {
          if (!live) return;
          setHome(home);
          setHeroIndex(0);
        }).catch(() => {});
        scheduleNextDay();
      }, boundary.getTime() - Date.now());
    }
    scheduleNextDay();
    return () => { live = false; window.clearTimeout(timer); };
  }, []);
  useEffect(() => {
    if (!user) return;
    void prefetch(recKey(feedVersion, ""), () =>
      api("recommendations", { mood: "", rotation }),
    ).catch(() => {});
  }, [user, feedVersion, rotation]);
  useEffect(() => {
    if (toast) {
      const t = setTimeout(
        () => setToast(""),
        toast === undoFeedback?.message ? 6500 : 3300,
      );
      return () => clearTimeout(t);
    }
  }, [toast, undoFeedback]);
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
      setPreview(undefined);
      setQueue(false);
    },
    [page],
  );
  useEffect(() => {
    const node = main.current;
    if (!node) return;
    const desired = positions.current[page] || 0;
    node.scrollTop = desired;
    if (!desired) return;
    const child = node.querySelector(".page:not([hidden])");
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
  function recordOpened(movie: Movie) {
    void api("record_view", { id: movie.id })
      .then(() => {
        if (user?.username) setBrowsing((value) => value + 1);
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
        );
      })
      .catch((e) => setToast(message(e)));
  }
  function openPreview(movie: Movie, list: readonly Movie[] = [], initialTrailer = false, origin?: HTMLElement, reasons?: ReadonlyMap<number, string>) {
    const available = [...new Map(list.map((item) => [item.id, item])).values()];
    const index = available.findIndex((item) => item.id === movie.id);
    previewSource.current = origin ?? (document.activeElement instanceof HTMLElement ? document.activeElement : null);
    setPreview({ films: index < 0 ? [movie] : available, position: Math.max(index, 0), feedVersion: shownFeed,
      rotation: shownRotation, initialTrailer, reasons });
    setFilm(null);
    setQueue(false);
    setSuggest(false);
    setDrawer(false);
    setEvening(false);
    if (previewMovie?.id !== movie.id) recordOpened(movie);
  }
  const open: OpenMovie = (movie, list, origin, reasons) => openPreview(movie, list, false, origin, reasons);
  function showDetails(movie: Movie) {
    setFilm(movie);
    if (preview?.initialTrailer) setPreview({ ...preview, initialTrailer: false });
    if (movie.id !== previewMovie?.id) recordOpened(movie);
  }
  function closePreview() {
    const source = previewSource.current;
    const list = source?.closest(".movie-grid, .home-poster-strip, .tonight-layout");
    const active = list?.querySelector<HTMLElement>(`[data-movie-open="${previewMovie?.id}"]`);
    setPreview(undefined);
    requestAnimationFrame(() => {
      const target = active?.isConnected ? active : source?.isConnected ? source : search.current;
      target?.focus({ preventScroll: true });
    });
  }
  function stepPreview(direction: number) {
    if (!preview) return;
    const position = preview.position + direction;
    const next = preview.films[position];
    if (!next) return;
    setPreview({ ...preview, position, initialTrailer: false });
    recordOpened(next);
  }
  useEffect(() => {
    if (!preview) return;
    function keyboard(event: KeyboardEvent) {
      if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || document.querySelector("dialog[open]")) return;
      if (event.key === "Escape") {
        event.preventDefault();
        closePreview();
      } else if (["ArrowLeft", "ArrowRight"].includes(event.key) &&
        !(event.target instanceof HTMLElement && event.target.closest("input, select, textarea, [contenteditable=true]"))) {
        event.preventDefault();
        stepPreview(event.key === "ArrowLeft" ? -1 : 1);
      }
    }
    window.addEventListener("keydown", keyboard);
    return () => window.removeEventListener("keydown", keyboard);
  });
  function showSearch(value: string, f = filters) {
    setQuery(value);
    setNeedle(value.trim());
    setNumber(1);
    setFilters(f);
    positions.current.search = 0;
    go("search");
    main.current?.scrollTo(0, 0);
  }
  function recordInterest(input: { kind: "search"; value: string } | { kind: "trailer"; value: number }) {
    if (!user?.username) return;
    void api("record_interest", input).then(() => setBrowsing((value) => value + 1)).catch(() => {});
  }
  function submitSearch() {
    if (query.trim()) recordInterest({ kind: "search", value: query.trim() });
    showSearch(query, clean);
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
  const selectFilm: OpenMovie = (movie, list, origin, reasons) => {
    if (comparePicking && page === "search") addCompare(movie);
    else open(movie, list, origin, reasons);
  };
  function toggleTonight(movie: Movie) {
    const added = !plan.films.some((item) => item.id === movie.id);
    if (applyEvening({ type: "toggle", movie })) setToast(added ? "Добавлено в список «На вечер»" : "Убрано из списка «На вечер»");
    else setToast("В списке уже три фильма. Уберите один, чтобы добавить новый.");
  }
  function chooseTonight(movie: Movie) {
    if (!applyEvening({ type: "chooseNew", movie })) {
      setReplaceTonight(movie);
      return;
    }
    setQueue(false);
    setPreview(undefined);
    setToast(`Сегодня смотрим «${movie.title}»`);
  }
  function compareTonight(movies: Movie[]) {
    setCompare(movies);
    setComparePicking(false);
    go("compare");
  }
  const updateUser = (s: UserState) => {
    if (user?.username && user.username === s.username) {
      const scoreChanged = Object.entries(s.ratings).some(([id, score]) => user.ratings[id] !== score);
      if (scoreChanged) setRotation((value) => (value + 1) % (2 ** 31));
      const detailsChanged = Object.entries(s.rating_details).some(([id, details]) =>
        JSON.stringify(details) !== JSON.stringify(user.rating_details[id]));
      if (scoreChanged || detailsChanged) void refreshHome();
    }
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
  async function mutate(movie: Movie, kind: Mark) {
    if (!user?.username) {
      if (!film && !preview) open(movie);
      setAccount(true);
      return;
    }
    if (lock.current) return;
    lock.current = true;
    try {
      const s = await api(kind === "watch" ? "toggle_watch" : "toggle_favorite", { id: movie.id });
      updateUser(s);
      setToast(
        kind === "watch"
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
  async function reactToMovie(movie: Movie, kind: FeedbackKind, active = true) {
    if (!user?.username || lock.current) return;
    lock.current = true;
    try {
      const updated = await api("feedback", { id: movie.id, kind, active });
      setUser(updated);
      setVersion((v) => v + 1);
      void refreshHome();
      const text = !active
        ? "Действие отменено"
        : kind === "seen"
          ? "Фильм отмечен просмотренным"
          : kind === "less" ? "Меньше похожих фильмов в подборке" : "Больше похожих фильмов в подборке";
      setUndoFeedback(active ? { movie, kind, message: text } : undefined);
      setToast(text);
    } catch (error) {
      setToast(message(error));
    } finally {
      lock.current = false;
    }
  }

  async function logout() {
    try {
      updateUser(await api("logout"));
      setCompare([]);
      setUndoFeedback(undefined);
      setComparePicking(false);
      setMood("");
      positions.current = {};
      go("home");
      void refreshHome();
    } catch (e) {
      setToast(message(e));
    }
  }
  const cards: Cards = (movies, reasons, feedback) => (
    <div className="movie-grid">
      {movies.map((m, i) => (
        <MovieCard
          key={m.id}
          movie={m}
          open={(movie) => selectFilm(movie, movies, undefined, page === "profile" || page === "library" ? undefined : reasons)}
          eager={i < 6}
          save={(m) => void mutate(m, "watch")}
          marked={user?.watch_ids.includes(m.id)}
          reason={reasons?.get(m.id)}
          feedback={feedback ? (kind) => void reactToMovie(m, kind) : undefined}
        />
      ))}
    </div>
  );
  const rows = suggest && needle && suggestions.data ? suggestions.data : [];
  if (!user || !home)
    return (
      <div className="launch">
        <img alt="Mise" src={logo} />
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
    <MovieActions.Provider value={{ previewId: previewMovie?.id, tonightIds: new Set(plan.films.map((movie) => movie.id)), toggleTonight }}>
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
            aria-label="Mise, главная"
          >
            <img src={logo} alt="" />
            <strong>Mise</strong>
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
        <nav aria-label="Разделы Mise">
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
                    selectFilm(rows[highlight], rows);
                  else submitSearch();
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
                    onClick={() => selectFilm(m, rows)}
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
                  onClick={submitSearch}
                >
                  Все результаты
                  <ArrowRight size={14} />
                </button>
              </div>
            )}
          </div>
          <button type="button" className="top-collection tonight-shortcut" aria-label={`Список «На вечер», ${plan.films.length} из 3`}
            title="На вечер" onClick={() => setQueue(true)}>
            <Clapperboard size={17} /><span>На вечер</span>{plan.films.length > 0 && <b>{plan.films.length}</b>}
          </button>
        </header>
        <main ref={main} className="main-scroll">
          <div className="page" key={page} hidden={page === "duo"}>
            {page === "home" && (
              <>
                <div className="page-heading home-heading">
                  <div>
                    <h1>Главная</h1>
                  </div>
                  <button type="button" className="subtle" onClick={() => go("recs")}>
                    <Compass size={16} />
                    Рекомендации для вас
                    <ChevronRight size={15} />
                  </button>
                </div>
                <div className="home-stage">
                  <Spotlight films={home.featured} index={heroIndex} change={setHeroIndex} open={(movie) => open(movie, home.featured)} />
                  <Tonight version={version} open={open} />
                </div>
                {chosen && <TonightChoice key={chosen.id} movie={chosen} open={() => open(chosen, plan.films)} change={() => setQueue(true)} trailer={() => {
                  openPreview(chosen, plan.films, true);
                  recordInterest({ kind: "trailer", value: chosen.id });
                }} />}
                <HomeDiscovery key={user.username ?? "guest"} version={shownFeed}
                  watchIds={user.watch_ids} hidden={hidden} open={selectFilm} save={(movie) => void mutate(movie, "watch")}
                  feedback={user.username ? reactToMovie : undefined} more={() => go("recs")}
                  run={(mood) => prefetch(recKey(shownFeed, mood), () => api("recommendations", { mood, rotation: shownRotation }))} />
                <HomeShelf
                  movies={home.best}
                  open={selectFilm}
                  watchIds={user.watch_ids}
                  save={(movie) => void mutate(movie, "watch")}
                />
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
                key={user.username ?? "guest"}
                hidden={hidden}
                mood={mood}
                setMood={setMood}
                version={shownFeed}
                rotation={shownRotation}
                refresh={() => {
                  if (preview) closePreview();
                  setRotation((value) => (value + 1) % (2 ** 31));
                }}
                open={open}
                watchIds={user.watch_ids}
                save={(movie) => void mutate(movie, "watch")}
                feedback={
                  user.username
                    ? (movie, kind) => void reactToMovie(movie, kind)
                    : undefined
                }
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
                    ratingDetails={user.rating_details}
                  />
                )))}
            {page === "compare" && (
              <Compare
                version={version}
                signedIn={!!user.username}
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
                        <p>{profile.data.recommendation_audience?.viewers
                          ? `База рекомендаций · ${profile.data.recommendation_audience.source} · ${profile.data.recommendation_audience.viewers.toLocaleString("ru-RU")} профилей`
                          : "Мой профиль"}</p>
                      </div>
                      <div className="actions">
                        <button type="button" className="button" onClick={() => setImportRatings(true)}>
                          <Download size={16} /> Импорт из Letterboxd
                        </button>
                        <button type="button" className="button" onClick={logout}>
                          <LogOut size={16} /> Выйти
                        </button>
                      </div>
                    </div>
                    <div className="stats">
                      <div>
                        <small>Просмотрено</small>
                        <b>{profile.data.stats.count}</b>
                      </div>
                      <div>
                        <small>Средняя оценка</small>
                        <b>{profile.data.stats.count ? personalScore(profile.data.stats.personal_average) : "—"}</b>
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
                              `Ваша оценка · ${personalScore(user.rating_details[m.id]?.total ?? s)}`,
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
          <div className="page" hidden={page !== "duo"}>
            <Duo key={JSON.stringify(user.username)} active={page === "duo"} username={user.username} open={open} choose={chooseTonight} />
          </div>
        </main>
      </div>
      {preview && previewMovie && !film && !account && !queue && !user.needs_onboarding && (
        <QuickFilm movie={previewMovie} position={preview.position} total={preview.films.length} initialTrailer={preview.initialTrailer}
          user={user} login={() => setAccount(true)} onUpdate={updateUser}
          reason={preview.reasons?.get(previewMovie.id)}
          saved={user.watch_ids.includes(previewMovie.id)} planned={plan.films.some((item) => item.id === previewMovie.id)}
          close={closePreview} step={stepPreview} details={showDetails}
          save={(movie) => void mutate(movie, "watch")} plan={toggleTonight} compare={addCompare}
          recordTrailer={(movie) => recordInterest({ kind: "trailer", value: movie.id })} />
      )}
      {queue && <EveningQueue plan={plan} open={open} close={() => setQueue(false)} toggle={toggleTonight} choose={chooseTonight} compare={compareTonight} />}
      {film && !account && !user.needs_onboarding && !replace && (
        <FilmDetail
          key={film.id}
          movie={film}
          close={() => setFilm(null)}
          user={user}
          mark={(m, k) => void mutate(m, k)}
          planned={plan.films.some((item) => item.id === film.id)}
          plan={toggleTonight}
          compare={addCompare}
          open={showDetails}
          person={(q) => showSearch(q, clean)}
          facet={(genre) => showSearch("", { ...clean, genre: [genre] })}
          onUpdate={updateUser}
          login={() => setAccount(true)}
          onTrailer={(movie) => recordInterest({ kind: "trailer", value: movie.id })}
        />
      )}
      {account && (
        <Account close={() => setAccount(false)} complete={completeAuth} />
      )}
      {importRatings && user.username && <LetterboxdImport close={() => setImportRatings(false)} onUpdate={updateUser} />}
      {!account && user.needs_onboarding && (
        <SwipeOnboarding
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
      {replaceTonight && (
        <Modal title="В списке уже три фильма" close={() => setReplaceTonight(null)}>
          <div className="modal-body form">
            <p>Какой фильм заменить на «{replaceTonight.title}»?</p>
            {plan.films.map((movie) => (
              <button key={movie.id} type="button" className="button" onClick={() => {
                if (!applyEvening({ type: "chooseNew", movie: replaceTonight, replaceId: movie.id })) return;
                setReplaceTonight(null);
                setQueue(false);
                setPreview(undefined);
                setToast(`Сегодня смотрим «${replaceTonight.title}»`);
              }}>{movie.title}</button>
            ))}
          </div>
        </Modal>
      )}
      {toast && (
        <div className="toast" role="status">
          {toast}
          {undoFeedback?.message === toast && (
            <button
              className="feedback-undo"
              onClick={() =>
                void reactToMovie(undoFeedback.movie, undoFeedback.kind, false)
              }
            >
              Отменить
            </button>
          )}
          <button aria-label="Скрыть уведомление" onClick={() => setToast("")}>
            <X size={14} />
          </button>
        </div>
      )}
    </div>
    </MovieActions.Provider>
  );
}
