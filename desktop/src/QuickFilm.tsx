import { useEffect, useRef, useState } from "react";
import { Bookmark, Check, ChevronLeft, ChevronRight, PanelsTopLeft, Play, Plus, X } from "lucide-react";
import { artwork, type Movie, type UserState } from "./client";
import { duration, parts, Poster, rating } from "./components";
import { movieMedia, trailerStillUrl, type MovieMedia } from "./film-media";
import TrailerPanel from "./TrailerPanel";
import FilmFrames from "./FilmFrames";
import { FilmRating } from "./FilmRating";

type Props = {
  movie: Movie;
  position: number;
  total: number;
  saved: boolean;
  planned: boolean;
  initialTrailer: boolean;
  reason?: string;
  user: UserState;
  login: () => void;
  onUpdate: (user: UserState) => void;
  close: () => void;
  step: (direction: number) => void;
  details: (movie: Movie) => void;
  save: (movie: Movie) => void;
  plan: (movie: Movie) => void;
  compare: (movie: Movie) => void;
  recordTrailer: (movie: Movie) => void;
};

function FilmPreview({ movie, saved, planned, initialTrailer, reason, user, login, onUpdate, details, save, plan, compare, recordTrailer }: Omit<Props, "position" | "total" | "close" | "step">) {
  const [media, setMedia] = useState<MovieMedia>();
  const [failed, setFailed] = useState<string[]>([]);
  const [playing, setPlaying] = useState(initialTrailer);
  const player = useRef<HTMLElement>(null);
  const play = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    let live = true;
    void movieMedia(movie.id).then((item) => { if (live) setMedia(item); }).catch(() => {});
    return () => { live = false; };
  }, [movie.id]);
  useEffect(() => {
    if (!playing) return;
    player.current?.scrollIntoView({ block: "nearest" });
    player.current?.focus({ preventScroll: true });
  }, [playing, media]);
  const picture = [trailerStillUrl(media), media?.backdrop, artwork(movie, "backdrop"), movie.backdrop_url]
    .find((url) => url && !failed.includes(url));
  const copy = movie.overview?.trim();
  const synopsis = copy && copy.length > 360 ? `${copy.slice(0, 360).replace(/\s+\S*$/u, "")}…` : copy;
  return (
    <div className="peek-content">
      <div className="peek-cover">
        {picture && <img src={picture} alt="" decoding="async" onError={() => setFailed((urls) => [...urls, picture])} />}
        <Poster movie={movie} eager />
      </div>
      <div className="peek-copy">
        <h2 aria-live="polite">{movie.title}</h2>
        <p className="peek-meta">{[movie.year, duration(movie.runtime), movie.rating > 0 ? `★ ${rating(movie.rating)}` : null, ...parts(movie.genres).slice(0, 2)].filter(Boolean).join(" · ")}</p>
        <p className="peek-synopsis">{synopsis || "Краткое описание пока недоступно."}</p>
        {reason && <details className="peek-reason">
          <summary>Почему этот фильм?</summary>
          <p>{reason}</p>
        </details>}
        <div className="peek-actions">
          <div className="peek-action-row">
            {media && <button type="button" className="button light" ref={play} aria-expanded={playing} onClick={() => {
              if (!playing) recordTrailer(movie);
              setPlaying(!playing);
            }}><Play size={15} /> {playing ? "Свернуть трейлер" : "Смотреть трейлер"}</button>}
            <button type="button" className="button" onClick={() => details(movie)}>О фильме</button>
            <button type="button" className="button" aria-pressed={saved} onClick={() => save(movie)}><Bookmark size={15} fill={saved ? "currentColor" : "none"} /> {saved ? "Сохранено" : "Сохранить"}</button>
          </div>
          <div className="peek-action-row">
            <button type="button" className="button" aria-pressed={planned} onClick={() => plan(movie)}>
              {planned ? <Check size={15} /> : <Plus size={15} />}{planned ? "В списке на вечер" : "На вечер"}
            </button>
            <button type="button" className="button" onClick={() => compare(movie)}><PanelsTopLeft size={15} /> Сравнить</button>
          </div>
        </div>
        <FilmRating id={movie.id} user={user} login={login} onUpdate={onUpdate} compact />
        {playing && media && <TrailerPanel title={movie.title} trailer={media.trailer} panelRef={player} close={() => {
          setPlaying(false);
          play.current?.focus({ preventScroll: true });
        }} />}
        <FilmFrames movie={movie} media={media} compact />
      </div>
    </div>
  );
}

export default function QuickFilm({ position, total, close, step, ...props }: Props) {
  const dismiss = useRef<HTMLButtonElement>(null);
  const scroll = useRef<HTMLDivElement>(null);
  useEffect(() => { dismiss.current?.focus({ preventScroll: true }); }, []);
  useEffect(() => {
    if (scroll.current) scroll.current.scrollTop = 0;
  }, [props.movie.id]);
  return (
    <aside className="film-peek" aria-label="Быстрый просмотр фильма">
      <header className="peek-bar">
        <span title={props.movie.title}>{props.movie.title}</span>
        {total > 1 && <div className="peek-navigation" role="group" aria-label="Перебор фильмов">
          <button type="button" className="icon-button" disabled={position === 0} onClick={() => step(-1)} aria-label="Предыдущий фильм"><ChevronLeft size={19} /></button>
          <span>{position + 1} / {total}</span>
          <button type="button" className="icon-button" disabled={position === total - 1} onClick={() => step(1)} aria-label="Следующий фильм"><ChevronRight size={19} /></button>
        </div>}
        <button type="button" className="icon-button" ref={dismiss} onClick={close} aria-label="Закрыть быстрый просмотр"><X size={20} /></button>
      </header>
      <div className="peek-scroll" ref={scroll}><FilmPreview key={props.movie.id} {...props} /></div>
    </aside>
  );
}
