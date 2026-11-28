import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, MessageSquare, Star } from "lucide-react";
import {
  api,
  artwork,
  type FilmReviews,
  type Movie,
  type UserState,
} from "./client";
import sources from "../../data/trailer-frames/sources.json";
import "./film-extras.css";

const stills = import.meta.glob("../../data/trailer-frames/*.jpg", {
  eager: true,
  import: "default",
  query: "?url",
}) as Record<string, string>;

export function FilmFrames({ movie }: { movie: Movie }) {
  const backdrop = artwork(movie, "backdrop");
  const [broken, setBroken] = useState<string[]>([]);
  const frames = [
    backdrop,
    ...[1, 2, 3].map(
      (i) => stills[`../../data/trailer-frames/${movie.id}-${i}.jpg`],
    ),
  ].filter((url): url is string => !!url && !broken.includes(url));
  const [index, setIndex] = useState(0);
  const url = frames[index % frames.length];
  const trailer = sources[movie.id as unknown as keyof typeof sources];
  if (!url) return null;
  const go = (step: number) =>
    setIndex((i) => (i + step + frames.length) % frames.length);
  return (
    <section className="film-frames" aria-label="Кадры фильма">
      <div className="film-extra-heading">
        <h3>Кадры</h3>
        {trailer && (
          <small>
            {url === backdrop ? "Кадр из каталога" : "Из официального трейлера"}
          </small>
        )}
      </div>
      <div className="frame-view">
        <img
          key={url}
          src={url}
          alt={`Кадр ${(index % frames.length) + 1} · «${movie.title}»`}
          loading="lazy"
          onError={() => setBroken((list) => [...list, url])}
        />
        {frames.length > 1 && (
          <div className="frame-controls">
            <button
              className="icon-button"
              aria-label="Предыдущий кадр"
              onClick={() => go(-1)}
            >
              <ChevronLeft size={18} />
            </button>
            <span>
              {(index % frames.length) + 1} / {frames.length}
            </span>
            <button
              className="icon-button"
              aria-label="Следующий кадр"
              onClick={() => go(1)}
            >
              <ChevronRight size={18} />
            </button>
          </div>
        )}
      </div>
      {frames.length > 1 && (
        <div className="frame-thumbnails">
          {frames.map((frame, i) => (
            <button
              key={frame}
              aria-label={`Открыть кадр ${i + 1}`}
              aria-pressed={i === index % frames.length}
              onClick={() => setIndex(i)}
            >
              <img
                src={frame}
                alt=""
                loading="lazy"
                onError={() => setBroken((list) => [...list, frame])}
              />
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

export function ReviewPanel({
  movie,
  user,
  onUpdate,
  login,
}: {
  movie: Movie;
  user: UserState;
  onUpdate: (user: UserState) => void;
  login: () => void;
}) {
  const [data, setData] = useState<FilmReviews>();
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const [body, setBody] = useState("");
  const [score, setScore] = useState(user.ratings[movie.id] ?? 0);
  const [spoiler, setSpoiler] = useState(false);
  useEffect(() => {
    let active = true;
    api("film_reviews", { id: movie.id }).then(
      (r) => {
        if (active) setData(r);
      },
      () => {
        if (active) setError("Отзывы сейчас недоступны.");
      },
    );
    return () => {
      active = false;
    };
  }, [movie.id, user.username]);

  const edit = () => {
    if (!user.username) {
      login();
      return;
    }
    setBody(data?.mine?.text ?? "");
    setScore(user.ratings[movie.id] ?? 0);
    setSpoiler(data?.mine?.spoiler ?? false);
    setOpen(true);
  };
  async function save(remove = false) {
    setPending(true);
    setError("");
    try {
      const result = remove
        ? await api("delete_review", { id: movie.id })
        : await api("save_review", { id: movie.id, body, score, spoiler });
      setData(result.reviews);
      onUpdate(result.user);
      setOpen(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setPending(false);
    }
  }
  const local = [...(data?.mine ? [data.mine] : []), ...(data?.local ?? [])];
  return (
    <section className="film-reviews" aria-label="Отзывы">
      <div className="film-extra-heading">
        <h3>Отзывы</h3>
        {!open && (
          <button className="button" onClick={edit}>
            <MessageSquare size={15} />
            {data?.mine ? "Изменить отзыв" : "Написать отзыв"}
          </button>
        )}
      </div>
      {open && (
        <form
          className="review-form"
          onSubmit={(event) => {
            event.preventDefault();
            void save();
          }}
        >
          <label>
            Ваше мнение
            <textarea
              rows={4}
              minLength={10}
              maxLength={2000}
              value={body}
              onChange={(event) => setBody(event.target.value)}
              placeholder="Что тебе понравилось или помешало досмотреть?"
            />
          </label>
          <div className="review-actions">
            <label>
              Оценка
              <select
                required
                value={score || ""}
                onChange={(event) => setScore(Number(event.target.value))}
              >
                <option value="">Выбрать</option>
                {Array.from({ length: 10 }, (_, i) => (
                  <option key={i + 1} value={i + 1}>
                    {i + 1} / 10
                  </option>
                ))}
              </select>
            </label>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={spoiler}
                onChange={(event) => setSpoiler(event.target.checked)}
              />
              Содержит спойлеры
            </label>
          </div>
          <div className="actions">
            <button
              className="button accent"
              disabled={pending || body.trim().length < 10 || !score}
              type="submit"
            >
              Сохранить отзыв
            </button>
            <button
              className="button"
              disabled={pending}
              type="button"
              onClick={() => setOpen(false)}
            >
              Отмена
            </button>
            {data?.mine && (
              <button
                className="button"
                disabled={pending}
                type="button"
                onClick={() => void save(true)}
              >
                Удалить отзыв
              </button>
            )}
          </div>
        </form>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {!!local.length && (
        <div className="review-list">
          {local.map((review, i) => (
            <article key={review.author} className="review-entry">
              <div>
                <strong>
                  {data?.mine && i === 0 ? "Ваш отзыв" : review.author}
                </strong>
                {review.rating && (
                  <span className="rating">
                    <Star size={13} />
                    {review.rating} / 10
                  </span>
                )}
              </div>
              {review.spoiler ? (
                <details>
                  <summary>Показать отзыв со спойлерами</summary>
                  <p>{review.text}</p>
                </details>
              ) : (
                <p>{review.text}</p>
              )}
            </article>
          ))}
        </div>
      )}
      {!!data?.external.length && (
        <div className="review-external">
          <h4>Заголовки отзывов IMDb</h4>
          <ul>
            {data.external.map((item) => (
              <li key={item.title}>
                <span>{item.title}</span>
                <b>{item.rating} / 10</b>
              </li>
            ))}
          </ul>
          {data.source_url && (
            <a href={data.source_url} target="_blank" rel="noreferrer">
              Все отзывы на IMDb
            </a>
          )}
        </div>
      )}
      {data && !local.length && !data.external.length && (
        <p className="muted">У этого фильма пока нет отзывов в CineAI.</p>
      )}
    </section>
  );
}
