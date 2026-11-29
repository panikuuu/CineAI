import { useState } from "react";
import { ArrowUpRight } from "lucide-react";
import type { Franchise, Movie } from "./client";
import { Poster } from "./components";

export default function FranchiseTimeline({ franchise, id, open }: {
  franchise: Franchise;
  id: number;
  open: (movie: Movie) => void;
}) {
  const [story, setStory] = useState(false);
  const ordered = story && franchise.story_order.length
    ? franchise.story_order.flatMap((key) => franchise.films.filter((movie) => movie.id === key))
    : franchise.films;
  return (
    <section className="franchise-timeline" aria-labelledby="franchise-title">
      <header className="film-extra-heading">
        <div><h3 id="franchise-title">{franchise.title}</h3><span>{ordered.length} в каталоге</span></div>
        {franchise.story_order.length > 0 ? (
          <div className="chips" role="group" aria-label="Хронология франшизы">
            <button type="button" aria-pressed={!story} onClick={() => setStory(false)}>По выходу</button>
            <button type="button" aria-pressed={story} onClick={() => setStory(true)}>По сюжету</button>
          </div>
        ) : <span>В порядке выхода</span>}
      </header>
      <ol>
        {ordered.map((movie, index) => (
          <li key={movie.id} aria-current={movie.id === id ? "true" : undefined}>
            <span className="franchise-position">{index + 1}</span>
            <Poster movie={movie} />
            <strong>{movie.title}</strong>
            <span>{movie.id === id ? `${movie.year ?? ""} · Текущий фильм` : movie.year}</span>
            {movie.id !== id && (
              <button type="button" className="franchise-entry" onClick={() => open(movie)} aria-label={`Открыть «${movie.title}»`}>
                <ArrowUpRight size={15} />
              </button>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
