import { useContext, useRef } from "react";
import { ChevronLeft, ChevronRight, Star } from "lucide-react";
import type { Movie } from "./client";
import { CardTools, duration, Poster, rating } from "./components";
import { MovieActions, type OpenMovie } from "./movie-actions";
import "./home.css";

export default function HomeShelf({ movies, open, watchIds, save }: {
  movies: Movie[];
  open: OpenMovie;
  watchIds: number[];
  save: (movie: Movie) => void;
}) {
  const strip = useRef<HTMLDivElement>(null);
  const current = useContext(MovieActions)?.previewId;
  const scroll = (direction: number) => {
    const shelf = strip.current;
    shelf?.scrollBy({ left: direction * shelf.clientWidth * 0.85 });
  };
  if (!movies.length) return null;
  return (
    <section className="home-shelf" aria-labelledby="home-top-title">
      <header>
        <h2 id="home-top-title">Топ по оценкам зрителей</h2>
        <div className="home-shelf-controls">
          <button type="button" className="icon-button" aria-label="Топ: назад" onClick={() => scroll(-1)}><ChevronLeft size={18} /></button>
          <button type="button" className="icon-button" aria-label="Топ: дальше" onClick={() => scroll(1)}><ChevronRight size={18} /></button>
        </div>
      </header>
      <div className="home-poster-strip" ref={strip}>
        {movies.map((movie) => {
          const marked = watchIds.includes(movie.id);
          return (
            <article className="home-poster-item" key={movie.id}>
              <button type="button" className="home-poster-card" onClick={() => open(movie, movies)} data-movie-open={movie.id}
                aria-current={current === movie.id || undefined} aria-label={`Открыть «${movie.title}»`}>
                <Poster movie={movie} />
                <strong>{movie.title}</strong>
                <span className="home-poster-meta">
                  <span>{[movie.year, duration(movie.runtime)].filter(Boolean).join(" · ")}</span>
                  {movie.rating > 0 && <span><Star size={11} fill="currentColor" />{rating(movie.rating)}</span>}
                </span>
              </button>
              <CardTools movie={movie} save={save} marked={marked} />
            </article>
          );
        })}
      </div>
    </section>
  );
}
