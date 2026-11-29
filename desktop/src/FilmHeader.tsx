import { useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowUpRight, Play, X } from "lucide-react";
import { artwork, type Movie } from "./client";
import { Poster } from "./components";
import { trailerStillUrl, type MovieMedia } from "./film-media";
import "./film-detail.css";

export default function FilmHeader({ movie, media, children, onTrailer }: {
  movie: Movie;
  media?: MovieMedia;
  children: ReactNode;
  onTrailer?: () => void;
}) {
  const [playing, setPlaying] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const player = useRef<HTMLElement>(null);
  const play = useRef<HTMLButtonElement>(null);
  const options = [trailerStillUrl(media), media?.backdrop, artwork(movie, "backdrop"), movie.backdrop_url];
  const backdrop = options.find((url) => url && !errors.includes(url));

  useEffect(() => {
    if (!playing) return;
    player.current?.scrollIntoView({ block: "nearest" });
    player.current?.focus({ preventScroll: true });
  }, [playing]);

  return (
    <>
      <header className="film-cover">
        {backdrop && (
          <img className="film-cover-scene" src={backdrop} alt="" decoding="async" onError={() => setErrors((list) => [...list, backdrop])} />
        )}
        <div className="film-intro">
          <Poster movie={movie} eager />
          <div className="film-cover-copy">
            {children}
            {media && (
              <button type="button" ref={play} className="button light film-play" aria-expanded={playing} onClick={() => {
                if (!playing) onTrailer?.();
                setPlaying(!playing);
              }}>
                {playing ? <X size={17} /> : <Play size={17} fill="currentColor" />}
                {playing ? "Свернуть трейлер" : "Смотреть трейлер"}
              </button>
            )}
          </div>
        </div>
      </header>
      {playing && media && (
        <section className="trailer-panel" aria-label="Трейлер" tabIndex={-1} ref={player}>
          <header>
            <h3>Трейлер</h3>
            <button type="button" className="icon-button" aria-label="Закрыть трейлер" onClick={() => {
              setPlaying(false);
              play.current?.focus();
            }}><X size={17} /></button>
          </header>
          <div className="trailer-video">
            <iframe
              title={`Трейлер фильма «${movie.title}»`}
              src={`https://www.youtube-nocookie.com/embed/${media.trailer}?autoplay=1&playsinline=1&rel=0`}
              allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
              allowFullScreen
              referrerPolicy="strict-origin-when-cross-origin"
              sandbox="allow-scripts allow-same-origin allow-presentation"
            />
          </div>
          <a href={`https://www.youtube.com/watch?v=${media.trailer}`} target="_blank" rel="noopener noreferrer">
            Открыть на YouTube <ArrowUpRight size={14} />
          </a>
        </section>
      )}
    </>
  );
}
