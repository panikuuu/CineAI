import { useId, useState } from "react";
import { api, type TMDBReviewFeed } from "./client";

const messages = {
  empty: "На TMDB нет отзывов на русском и английском.",
  missing_key: "Для загрузки настройте ключ TMDB в .env.",
  auth_error: "TMDB отклонил ключ доступа. Проверьте настройки в .env.",
  not_found: "TMDB не нашёл этот фильм.",
  network_error: "Не удалось связаться с TMDB.",
  unavailable: "Отзывы TMDB временно недоступны.",
};

export function TMDBReviews({ movieId }: { movieId: number }) {
  const heading = useId();
  const [feed, setFeed] = useState<TMDBReviewFeed>();
  const [loading, setLoading] = useState(false);
  const retry = feed?.status === "network_error" || feed?.status === "unavailable";

  async function load() {
    setLoading(true);
    setFeed(undefined);
    try {
      setFeed(await api("tmdb_reviews", { id: movieId }));
    } catch {
      setFeed({ status: "unavailable" });
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="review-external review-tmdb" aria-labelledby={heading}>
      <h4 id={heading}>Отзывы зрителей TMDB</h4>
      <div role="status" className="muted">
        {loading && "Загружаем отзывы TMDB…"}
        {feed && feed.status !== "ready" && messages[feed.status]}
      </div>
      {feed?.status === "ready" && (
        <>
          {feed.language === "en-US" && <p className="muted">Отзывы на английском</p>}
          {feed.total > feed.reviews.length && (
            <p className="muted">Показано {feed.reviews.length} из {feed.total}</p>
          )}
          <div className="review-list">
            {feed.reviews.map((review) => (
              <details key={review.id} className="review-entry">
                <summary>
                  <strong>{review.author}</strong>
                  {review.rating != null && <b>{review.rating.toLocaleString("ru-RU")} / 10</b>}
                </summary>
                <p lang={feed.language}>{review.text}</p>
                {review.url && (
                  <a href={review.url} target="_blank" rel="noreferrer">Этот отзыв на TMDB</a>
                )}
              </details>
            ))}
          </div>
        </>
      )}
      <div className="review-tmdb-actions">
        {(!feed || retry) && (
          <button type="button" className="button" disabled={loading} onClick={() => void load()}>
            {retry ? "Повторить загрузку" : "Загрузить отзывы TMDB"}
          </button>
        )}
        <a href={`https://www.themoviedb.org/movie/${movieId}/reviews`} target="_blank" rel="noreferrer">
          Открыть все отзывы на TMDB
        </a>
      </div>
    </section>
  );
}
