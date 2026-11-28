import { useEffect, useState } from "react";
import { Clock3, Compass, Plus, Star } from "lucide-react";
import { api, type Affinity, type Movie } from "./client";
import { CompareItem, duration, parts, rating } from "./components";
import "./compare.css";

const moods = {
  Лёгкое: ["Комедия", "Семейный", "Музыка"],
  Напряжённое: ["Триллер", "Ужасы", "Криминал"],
  "На подумать": ["Детектив", "Фантастика", "Документальный"],
};
type Mood = keyof typeof moods;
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
          <section className="decision-panel" aria-label="Выбор для вечера">
            <div className="chips decision-criteria">
              {criteria
                .filter(([key]) => key !== "taste" || signedIn)
                .map(([key, label, Icon]) => (
                  <button
                    key={key}
                    aria-pressed={criterion === key}
                    onClick={() => setCriterion(key)}
                  >
                    <Icon size={15} />
                    {label}
                  </button>
                ))}
            </div>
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
                {(Object.keys(moods) as Mood[]).map((m) => (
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
              <strong>{result.title}</strong>
              <p>{result.reason}</p>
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
