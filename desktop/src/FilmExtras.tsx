import { useEffect, useId, useState } from "react";
import { MessageSquare, Star } from "lucide-react";
import {
  api,
  type FilmReviews,
  type Movie,
  type UserState,
} from "./client";
import { RatingFields } from "./RatingFields";
import { isCompleteRating, personalScore, type RatingDraft } from "./ratings";
import "./film-extras.css";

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
  const formId = useId();
  const [data, setData] = useState<FilmReviews>();
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [open, setOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const [body, setBody] = useState("");
  const saved = user.rating_details[movie.id];
  const [draft, setDraft] = useState<RatingDraft | null>(null);
  const [spoiler, setSpoiler] = useState(false);
  useEffect(() => {
    let active = true;
    api("film_reviews", { id: movie.id }).then(
      (r) => {
        if (active) setData(r);
      },
      () => {
        if (active) setLoadError("Отзывы сейчас недоступны.");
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
    setError("");
    setBody(data?.mine?.text ?? "");
    setDraft(saved ? null : {});
    setSpoiler(data?.mine?.spoiler ?? false);
    setOpen(true);
  };
  const complete = draft ? isCompleteRating(draft) : !!saved;
  async function save(remove = false) {
    if (pending || (!remove && (body.trim().length < 10 || !complete))) return;
    const criteria = draft && isCompleteRating(draft) ? draft : undefined;
    setPending(true);
    setError("");
    try {
      const result = remove
        ? await api("delete_review", { id: movie.id })
        : await api("save_review", { id: movie.id, body, criteria, spoiler });
      setData(result.reviews);
      setLoadError("");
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
          <label htmlFor={`${formId}-body`}>
            Ваше мнение
            <textarea
              id={`${formId}-body`}
              rows={4}
              minLength={10}
              maxLength={2000}
              value={body}
              onChange={(event) => setBody(event.target.value)}
              placeholder="Что тебе понравилось или помешало досмотреть?"
            />
          </label>
          {saved && (
            <div className="review-rating-summary">
              <span>Ваша оценка · <b className="rating">{personalScore(saved.total)}</b></span>
              {!saved.criteria && <span className="muted">Без разбивки по критериям</span>}
              <button className="button" type="button" disabled={pending}
                onClick={() => setDraft(draft ? null : saved.criteria ?? {})}>
                {draft ? "Использовать сохранённую оценку" : "Изменить оценку"}
              </button>
            </div>
          )}
          {draft && <RatingFields draft={draft} onChange={setDraft} disabled={pending} />}
          <div className="review-actions">
            <label className="checkbox" htmlFor={`${formId}-spoiler`}>
              <input
                id={`${formId}-spoiler`}
                type="checkbox"
                checked={spoiler}
                onChange={(event) => setSpoiler(event.target.checked)}
              />
              Содержит спойлеры
            </label>
          </div>
          {error && <p className="error" role="alert">{error}</p>}
          <div className="actions">
            <button
              className="button accent"
              disabled={pending || body.trim().length < 10 || !complete}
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
      {loadError && (
        <p className="error" role="alert">
          {loadError}
        </p>
      )}
      {!!local.length && (
        <div className="review-list">
          {local.map((review) => {
            const own = review === data?.mine;
            const total = own ? saved?.total ?? review.personal_score : review.personal_score;
            return (
              <article key={review.author} className="review-entry">
                <div>
                  <strong>{own ? "Ваш отзыв" : review.author}</strong>
                  {total != null && (
                    <span className="rating">
                      <Star size={13} />
                      {personalScore(total)}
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
            );
          })}
        </div>
      )}
      {!!data?.russian_excerpts.length && (
        <div className="review-external">
          <h4>Из отзывов зрителей Кинопоиска</h4>
          <ul>
            {data.russian_excerpts.map((item) => (
              <li key={item.id}>
                <blockquote>{item.text}</blockquote>
                {item.rating != null && <b>{item.rating.toLocaleString("ru-RU")} / 10</b>}
              </li>
            ))}
          </ul>
          <a href="https://huggingface.co/datasets/blinoff/kinopoisk" target="_blank" rel="noreferrer">
            Источник выдержек
          </a>
        </div>
      )}
      {!!data?.external.length && (
        <div className="review-external">
          <h4>IMDb · перевод заголовков</h4>
          <ul>
            {data.external.map((item) => (
              <li key={item.title}>
                <details>
                  <summary>{item.title_ru}</summary>
                  <p lang="en">{item.title}</p>
                </details>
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
      {data && !data.external.length && !data.russian_excerpts.length && (
        <div className="review-links">
          {!local.length && <p className="muted">Для этого фильма пока нет отзывов в CineAI.</p>}
          <a href={data.tmdb_url} target="_blank" rel="noreferrer">Проверить отзывы на TMDB</a>
        </div>
      )}
    </section>
  );
}
