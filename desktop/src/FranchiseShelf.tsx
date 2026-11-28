import { useState, type ReactNode } from "react";
import { ChevronRight, Clapperboard } from "lucide-react";
import type { FeedbackKind, Movie, SeriesEntry } from "./client";
import { Empty, Modal, MovieCard, Poster } from "./components";
import "./franchise.css";

type Franchise = NonNullable<SeriesEntry["series"]>;

function filmCount(count: number) {
  const ending = count % 100;
  if (ending >= 11 && ending <= 14) return `${count} фильмов`;
  if (count % 10 === 1) return `${count} фильм`;
  if (count % 10 >= 2 && count % 10 <= 4) return `${count} фильма`;
  return `${count} фильмов`;
}

export default function FranchiseShelf({
  items,
  open,
  watchIds = [],
  hidden,
  save,
  feedback,
  fallback,
}: {
  items: SeriesEntry[];
  open: (movie: Movie) => void;
  watchIds?: Iterable<number>;
  hidden?: ReadonlySet<number>;
  save?: (movie: Movie) => void;
  feedback?: (movie: Movie, kind: FeedbackKind) => void;
  fallback?: ReactNode;
}) {
  const [selected, setSelected] = useState<Franchise | null>(null);
  const watchedLater = new Set(watchIds);
  const available = (movie: Movie) => !hidden?.has(movie.id);

  const renderMovie = (movie: Movie, reason = "", eager = false) => (
    <MovieCard
      key={movie.id}
      movie={movie}
      open={(chosen) => {
        setSelected(null);
        open(chosen);
      }}
      eager={eager}
      reason={reason}
      save={save}
      marked={watchedLater.has(movie.id)}
      feedback={feedback ? (kind) => feedback(movie, kind) : undefined}
    />
  );

  const cardNodes = items.flatMap(({ movie, reason, series }, index) => {
    if (!series)
      return available(movie) ? [renderMovie(movie, reason, index < 6)] : [];
    const films = series.films.filter(available);
    if (!films.length) return [];
    if (films.length === 1)
      return [
        renderMovie(
          films[0],
          films[0].id === movie.id ? reason : "",
          index < 6,
        ),
      ];
    const cover = available(movie) ? movie : films[0];
    return [
      <article
        className={`movie-card franchise-card tint-${cover.id % 6}`}
        key={series.id}
      >
        <button
          className="card-hit"
          type="button"
          aria-label={`Открыть серию «${series.title}»`}
          aria-haspopup="dialog"
          onClick={() => setSelected(series)}
        />
        <div className="franchise-cover" aria-hidden="true">
          <Poster movie={cover} eager={index < 6} />
        </div>
        <div className="franchise-card-copy">
          <div className="franchise-kind">
            <Clapperboard size={13} /> Серия фильмов
          </div>
          <h3>{series.title}</h3>
          <span className="franchise-count">{filmCount(films.length)}</span>
          <span className="franchise-action">
            Смотреть части <ChevronRight size={15} />
          </span>
        </div>
        {reason && cover.id === movie.id && (
          <p className="card-reason">{reason}</p>
        )}
      </article>,
    ];
  });

  const active =
    selected &&
    (items.find((entry) => entry.series?.id === selected.id)?.series ||
      selected);
  const activeFilms = active?.films.filter(available) ?? [];
  return (
    <>
      {cardNodes.length ? (
        <div className="movie-grid">{cardNodes}</div>
      ) : (
        fallback
      )}
      {active && (
        <Modal title={active.title} wide close={() => setSelected(null)}>
          <div className="modal-body franchise-modal">
            <div className="franchise-modal-meta">
              <Clapperboard size={16} />
              {filmCount(activeFilms.length)}
            </div>
            {activeFilms.length ? (
              <div className="movie-grid">
                {activeFilms.map((movie) => renderMovie(movie))}
              </div>
            ) : (
              <Empty title="Подходящих фильмов в серии больше нет" />
            )}
          </div>
        </Modal>
      )}
    </>
  );
}
