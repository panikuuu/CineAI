import { useEffect, useRef, useState, type ReactNode } from "react";
import { Play, X } from "lucide-react";
import { artwork, type Movie } from "./client";
import { Poster } from "./components";
import { trailerStillUrl, type MovieMedia } from "./film-media";
import TrailerPanel from "./TrailerPanel";
import "./film-detail.css";

export default function FilmHeader({ movie, media, children, actions, onTrailer }: {
  movie: Movie;
  media?: MovieMedia;
  children: ReactNode;
  actions: ReactNode;
  onTrailer?: () => void;
}) {
  const [playing, setPlaying] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [loadedBackdrop, setLoadedBackdrop] = useState<string>();
  const player = useRef<HTMLElement>(null);
  const play = useRef<HTMLButtonElement>(null);
  const options = [artwork(movie, "backdrop"), media?.backdrop, movie.backdrop_url, trailerStillUrl(media)];
  const backdrop = options.find((url) => url && !errors.includes(url));
  const showScene = Boolean(backdrop && backdrop === loadedBackdrop);
  const rejectBackdrop = (url: string) => setErrors((list) => [...list, url]);

  useEffect(() => {
    if (!playing) return;
    player.current?.scrollIntoView({ block: "nearest" });
    player.current?.focus({ preventScroll: true });
  }, [playing]);

  return (
    <>
      <header className={`film-cover${showScene ? "" : " film-cover-no-scene"}`}>
        {backdrop && (
          <img key={backdrop} className="film-cover-scene" src={backdrop} alt="" decoding="async" hidden={!showScene}
            onLoad={(event) => {
              const image = event.currentTarget;
              void image.decode().then(() => {
                if (image.isConnected) setLoadedBackdrop(backdrop);
              }, () => {
                if (image.isConnected) rejectBackdrop(backdrop);
              });
            }}
            onError={() => rejectBackdrop(backdrop)} />
        )}
        <div className="film-intro">
          {!showScene && <Poster movie={movie} eager />}
          <div className="film-cover-copy">
            {children}
            <div className="actions film-cover-actions">
              {media && (
                <button type="button" ref={play} className="button light film-play" aria-expanded={playing} onClick={() => {
                  if (!playing) onTrailer?.();
                  setPlaying(!playing);
                }}>
                  {playing ? <X size={17} /> : <Play size={17} fill="currentColor" />}
                  {playing ? "Свернуть трейлер" : "Смотреть трейлер"}
                </button>
              )}
              {actions}
            </div>
          </div>
        </div>
      </header>
      {playing && media && (
        <TrailerPanel title={movie.title} trailer={media.trailer} panelRef={player} close={() => {
          setPlaying(false);
          play.current?.focus({ preventScroll: true });
        }} />
      )}
    </>
  );
}
