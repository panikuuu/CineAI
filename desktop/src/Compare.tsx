import { useEffect, useState, type CSSProperties } from "react";
import { Clock3, Compass, Plus, Star } from "lucide-react";
import { api, type Affinity, type Movie } from "./client";
import { CompareItem, duration, parts, rating } from "./components";
import { CompareStory } from "./CompareStory";
import "./compare.css";

import { moods, moodOptions, type Mood } from "./film-moods";

type Criterion = "taste" | "time" | "mood" | "viewers";
type Decision = { title: string; reason: string; favorite?: number };

const criteria = [
  ["taste", "Мой вкус", Compass],
  ["time", "По времени", Clock3],
  ["mood", "По настроению", Compass],
  ["viewers", "По оценкам зрителей", Star],
] as const;

function decision(
  pair: Movie[],
  criterion: Criterion,
  minutes: number,
  mood: Mood,
  affinity: Affinity[],
  loading: boolean,
  error: boolean,
): Decision {
  const [first, second] = pair;
  const winner = (movie: Movie, reason: string) => ({
    title: movie.title,
    reason,
    favorite: movie.id,
  });
  if (criterion === "time") {
    const known = pair.filter((m) => m.runtime && m.runtime > 0);
    const fits = known.filter((m) => m.runtime! <= minutes);
    if (fits.length === 2)
      return {
        title: "Оба укладываются",
        reason: `Лимита в ${minutes} мин хватит на любой из двух.`,
      };
    if (fits.length === 1) {
      return winner(
        fits[0],
        known.length === 2
          ? `Укладывается в ${minutes} мин. Для второго фильма понадобится ещё ${known.find((m) => m.id !== fits[0].id)!.runtime! - minutes} мин.`
          : `Укладывается в ${minutes} мин. Длительность второго фильма неизвестна.`,
      );
    }
    return known.length === 2
      ? {
          title: "Оба дольше лимита",
          reason: "Выберите больше времени или другую пару.",
        }
      : {
          title: "Мало данных о длительности",
          reason:
            "Для одного или обоих фильмов нет подтверждённого хронометража.",
        };
  }
  if (criterion === "mood") {
    const matches = pair.map((movie) => ({
      movie,
      genres: parts(movie.genres).filter((g) => moods[mood].includes(g)),
    }));
    matches.sort((a, b) => b.genres.length - a.genres.length);
    const [lead, other] = matches;
    if (lead.genres.length > other.genres.length) {
      return winner(
        lead.movie,
        `Под выбранное настроение подходят жанры «${lead.genres.join("», «")}».`,
      );
    }
    return lead.genres.length
      ? {
          title: "Оба подходят по жанрам",
          reason: "Сравните сюжеты или выберите другой критерий.",
        }
      : {
          title: "Ни один не попал в жанровую подборку",
          reason: "Попробуйте другое настроение.",
        };
  }
  if (criterion === "viewers") {
    if (!first.votes || !second.votes)
      return {
        title: "Мало оценок",
        reason: "Для одного из фильмов нет числа зрительских голосов.",
      };
    const gap = Math.abs(first.rating - second.rating);
    if (gap < 0.15)
      return {
        title: "Оценки почти равны",
        reason: `У пары разница ${gap.toFixed(1).replace(".", ",")} балла.`,
      };
    const [lead, other] = first.rating > second.rating ? pair : [second, first];
    return winner(
      lead,
      `${rating(lead.rating)} из 10 при ${lead.votes.toLocaleString("ru-RU")} голосах. У второго фильма ${rating(other.rating)}.`,
    );
  }
  if (loading)
    return {
      title: "Сопоставляем с вашим вкусом",
      reason: "Учитываем любимые фильмы и выставленные оценки.",
    };
  if (error)
    return {
      title: "Не удалось сопоставить фильмы",
      reason: "Можно продолжить сравнение по времени, настроению и оценкам.",
    };
  if (!affinity.length)
    return {
      title: "Пока мало сведений о вкусе",
      reason:
        "Оцените другие фильмы или сравните эту пару по настроению и времени.",
    };
  const [lead, other] = [...affinity].sort((a, b) => b.fit - a.fit);
  const movie = pair.find((m) => m.id === lead.id)!;
  if (!other || lead.fit - other.fit < 0.025 || !lead.anchor) {
    return {
      title: "У вкуса нет явного фаворита",
      reason:
        "По имеющимся оценкам заметной связи в пользу одного фильма не видно.",
    };
  }
  return winner(
    movie,
    `Ближе к вашему вкусу по содержанию. Среди ваших любимых фильмов он похож на «${lead.anchor}».`,
  );
}

function BalanceChart({
  movies,
  selected,
  choose,
  minutes,
  mood,
  affinity,
  pending,
  failed,
  signedIn,
}: {
  movies: Movie[];
  selected: Criterion;
  choose: (criterion: Criterion) => void;
  minutes: number;
  mood: Mood;
  affinity: Affinity[];
  pending: boolean;
  failed: boolean;
  signedIn: boolean;
}) {
  const [left, right] = movies;
  const explanation = (key: Criterion) =>
    decision(movies, key, minutes, mood, affinity, pending, failed);
  const count = (movie: Movie) =>
    parts(movie.genres).filter((genre) => moods[mood].includes(genre)).length;
  const values = (key: Criterion, movie: Movie) => {
    if (key === "time")
      return movie.runtime ? duration(movie.runtime) : "Нет данных";
    if (key === "viewers")
      return movie.votes ? `${rating(movie.rating)} / 10` : "Нет данных";
    if (key === "mood")
      return `${count(movie)} из ${moods[mood].length} жанров`;
    if (pending) return "Считаем";
    const match = affinity.find((item) => item.id === movie.id);
    return match?.anchor
      ? `Похож на «${match.anchor}»`
      : match
        ? "Нет явной связи"
        : "Мало данных";
  };
  const intensity = (key: Criterion) => {
    if (key === "viewers")
      return Math.min(1, Math.abs(left.rating - right.rating) / 2);
    if (key === "mood")
      return Math.abs(count(left) - count(right)) / moods[mood].length;
    if (key === "time")
      return left.runtime && right.runtime
        ? Math.min(1, Math.abs(left.runtime - right.runtime) / 60)
        : 0.5;
    return Math.min(
      1,
      Math.abs((affinity[0]?.fit ?? 0) - (affinity[1]?.fit ?? 0)) / 0.2,
    );
  };
  return (
    <div className="balance-chart" aria-label="Шкалы сравнения">
      <div className="balance-head">
        <span>
          <i />
          {left.title}
        </span>
        <span>
          <i />
          {right.title}
        </span>
      </div>
      {criteria
        .filter(([key]) => key !== "taste" || signedIn)
        .map(([key, label, Icon]) => {
          const detail = explanation(key);
          const direction =
            detail.favorite === left.id
              ? -1
              : detail.favorite === right.id
                ? 1
                : 0;
          const marker = 50 + direction * (19 + 25 * intensity(key));
          const style = {
            "--marker": `${marker}%`,
            "--left": Math.max(0, 1 - marker / 50),
            "--right": Math.max(0, marker / 50 - 1),
          } as CSSProperties;
          return (
            <button
              type="button"
              key={key}
              className="balance-row"
              data-side={
                direction < 0 ? "left" : direction > 0 ? "right" : "even"
              }
              aria-pressed={selected === key}
              aria-label={`${label}: ${detail.title}`}
              onClick={() => choose(key)}
            >
              <span className="balance-value">{values(key, left)}</span>
              <span className="balance-mid">
                <span className="balance-label">
                  <Icon size={13} />
                  {label}
                </span>
                <span
                  className="balance-track"
                  style={style}
                  aria-hidden="true"
                >
                  <span className="balance-center" />
                  <span className="balance-fill from-left" />
                  <span className="balance-fill from-right" />
                  <span className="balance-dot" />
                </span>
              </span>
              <span className="balance-value">{values(key, right)}</span>
            </button>
          );
        })}
    </div>
  );
}

export default function Compare({
  movies,
  remove,
  open,
  add,
  version,
  signedIn,
}: {
  movies: Movie[];
  remove: (id: number) => void;
  open: (movie: Movie) => void;
  add: () => void;
  version: number;
  signedIn: boolean;
}) {
  const [criterion, setCriterion] = useState<Criterion>(
    signedIn ? "taste" : "time",
  );
  const [minutes, setMinutes] = useState(120);
  const [mood, setMood] = useState<Mood>("Лёгкое");
  const [taste, setTaste] = useState<{
    key: string;
    result: Affinity[];
    error: boolean;
  }>();
  const pair = movies.map((m) => m.id).join(":");
  const compareKey = `${pair}:${version}`;
  useEffect(() => {
    if (!signedIn || movies.length !== 2) return;
    let active = true;
    api("compare_fit", { ids: pair.split(":").map(Number) }).then(
      (result) => {
        if (active) setTaste({ key: compareKey, result, error: false });
      },
      () => {
        if (active) setTaste({ key: compareKey, result: [], error: true });
      },
    );
    return () => {
      active = false;
    };
  }, [pair, compareKey, signedIn, movies.length]);
  const current = taste?.key === compareKey ? taste : undefined;
  const result =
    movies.length === 2
      ? decision(
          movies,
          criterion,
          minutes,
          mood,
          current?.result ?? [],
          signedIn && !current,
          current?.error ?? false,
        )
      : undefined;
  const common =
    movies.length === 2
      ? parts(movies[0].genres).filter((g) =>
          parts(movies[1].genres).includes(g),
        )
      : [];
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Сравнение</h1>
          <p>Что лучше подойдёт для этого вечера?</p>
        </div>
      </div>
      <div className="compare-grid">
        {movies.map((movie) => (
          <CompareItem
            key={movie.id}
            movie={movie}
            open={() => open(movie)}
            remove={() => remove(movie.id)}
          />
        ))}
        {Array.from({ length: 2 - movies.length }, (_, i) => (
          <button key={i} className="add-film" onClick={add}>
            <Plus />
            Выбрать фильм
          </button>
        ))}
      </div>
      {result && (
        <>
          <CompareStory key={pair} movies={[movies[0], movies[1]]} open={open} version={version} />
          <details className="compare-facts">
            <summary>Время, оценки и совпадение по вкусу</summary>
          <section className="decision-panel" aria-label="Выбор для вечера">
            <BalanceChart
              movies={movies}
              selected={criterion}
              choose={setCriterion}
              minutes={minutes}
              mood={mood}
              signedIn={signedIn}
              affinity={current?.result ?? []}
              pending={signedIn && !current}
              failed={current?.error ?? false}
            />
            {criterion === "time" && (
              <div className="chips">
                <span>Есть</span>
                {[90, 120, 150, 180].map((n) => (
                  <button
                    key={n}
                    aria-pressed={minutes === n}
                    onClick={() => setMinutes(n)}
                  >
                    {n} мин
                  </button>
                ))}
              </div>
            )}
            {criterion === "mood" && (
              <div className="chips">
                {moodOptions.map((m) => (
                  <button
                    key={m}
                    aria-pressed={mood === m}
                    onClick={() => setMood(m)}
                  >
                    {m}
                  </button>
                ))}
              </div>
            )}
            <div className="decision-result" aria-live="polite">
              <div className="decision-copy" key={result.title + result.reason}>
                <strong>{result.title}</strong>
                <p>{result.reason}</p>
              </div>
              {result.favorite !== undefined && (
                <button
                  className="button accent"
                  onClick={() =>
                    open(movies.find((m) => m.id === result.favorite)!)
                  }
                >
                  О фильме
                </button>
              )}
            </div>
          </section>
          </details>
          {common.length > 0 && (
            <p className="compare-common">Общие жанры: {common.join(", ")}</p>
          )}
          <div className="compare-grid compare-overviews">
            {movies.map((movie) => (
              <section key={movie.id}>
                <h2>{movie.title}</h2>
                <p className="compare-meta">
                  {[
                    movie.year,
                    duration(movie.runtime),
                    parts(movie.genres).join(", "),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
                <p>{movie.overview || "Описание пока недоступно."}</p>
                {movie.director && (
                  <small>Режиссура · {parts(movie.director).join(", ")}</small>
                )}
              </section>
            ))}
          </div>
        </>
      )}
    </>
  );
}
