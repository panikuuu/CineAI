import { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  Film,
  Star,
} from "lucide-react";
import { artwork, type Movie } from "./client";
import { duration, parts, Poster, rating } from "./components";
import { movieMedia, trailerStillUrl } from "./film-media";
import galleries from "../../data/film-gallery.json";
import "./spotlight.css";

const slides = new Map<number, Promise<string> | string>();
const galleryByFilm: Record<string, { frames: { image: string; width: number; height: number }[] }> = galleries;

function readyBackdrop(movie: Movie) {
  const cached = slides.get(movie.id);
  if (cached !== undefined) return Promise.resolve(cached);
  const request = (async () => {
    const media = await movieMedia(movie.id).catch(() => undefined);
    const frames = galleryByFilm[movie.id]?.frames ?? [];
    const gallery = (movie.id === 13 ? frames[1] : frames.find((frame) => frame.width >= 1600))?.image;
    const original = movie.backdrop_url?.replace(/(image\.tmdb\.org\/t\/p\/)w\d+\//, "$1original/");
    const urls = new Set([movie.id === 157336 ? artwork(movie, "backdrop") : undefined,
      gallery, media?.backdrop, trailerStillUrl(media), original,
      ...frames.filter((frame) => frame.width >= 1280).map((frame) => frame.image)]);
    for (const url of urls) {
      if (!url) continue;
      const image = new Image();
      image.src = url;
      const valid = await new Promise<boolean>((resolve) => {
        const timer = window.setTimeout(() => resolve(false), 2400);
        image.decode().then(() => resolve(image.naturalWidth >= 1280 && image.naturalHeight >= 500),
          () => resolve(false)).finally(() => window.clearTimeout(timer));
      });
      if (valid) return url;
    }
    return "";
  })().then((url) => {
    if (url) slides.set(movie.id, url);
    else slides.set(movie.id, "");
    return url;
  });
  slides.set(movie.id, request);
  if (slides.size > 24) slides.delete(slides.keys().next().value!);
  return request;
}

type Scene = { movie: Movie; url: string };

function preview(overview: string) {
  const text = overview.trim();
  const first = text.match(/^.*?[.!?](?=\s|$)/u)?.[0] ?? text;
  return first.length > 190 ? `${first.slice(0, 190).replace(/\s+\S*$/u, "")}…` : first;
}

export default function Spotlight({
  films,
  index,
  change,
  open,
}: {
  films: Movie[];
  index: number;
  change: (index: number) => void;
  open: (movie: Movie) => void;
}) {
  const [current, setCurrent] = useState<Scene>();
  const [previous, setPrevious] = useState<Scene>();
  const [active, setActive] = useState(!document.hidden);
  const [visible, setVisible] = useState(true);
  const root = useRef<HTMLElement>(null);
  const requested = films[index] ?? films[0];
  const movie = current && films.some((film) => film.id === current.movie.id) ? current.movie : requested;
  const shownIndex = films.findIndex((film) => film.id === movie?.id);
  const paused = !active || !visible;
  const move = (step: number) =>
    change((index + step + films.length) % films.length);

  useEffect(() => {
    const update = () => setActive(!document.hidden);
    document.addEventListener("visibilitychange", update);
    const observer = new IntersectionObserver(
      ([item]) => setVisible(item.intersectionRatio >= 0.2),
      { threshold: 0.2 },
    );
    if (root.current) observer.observe(root.current);
    return () => {
      document.removeEventListener("visibilitychange", update);
      observer.disconnect();
    };
  }, []);
  useEffect(() => {
    if (!requested) return;
    let mounted = true;
    const commit = (url: string) => {
      if (mounted) setCurrent((scene) => scene?.movie.id === requested.id && !url ? scene : { movie: requested, url });
    };
    const timer = window.setTimeout(() => commit(""), 1100);
    readyBackdrop(requested).then((url) => {
      window.clearTimeout(timer);
      commit(url);
    });
    return () => {
      mounted = false;
      window.clearTimeout(timer);
    };
  }, [requested]);
  useEffect(() => {
    if (!requested || films.length < 2) return;
    const next = films[(index + 1) % films.length];
    const prior = films[(index + films.length - 1) % films.length];
    void readyBackdrop(next);
    if (prior !== next) void readyBackdrop(prior);
  }, [films, index, requested]);
  useEffect(() => {
    if (!current) return;
    const timer = window.setTimeout(() => setPrevious(current), 520);
    return () => {
      window.clearTimeout(timer);
    };
  }, [current]);
  if (!movie) return null;
  const backdrop = current?.movie.id === movie.id ? current.url : "";
  return (
    <section
      ref={root}
      className="hero spotlight"
      aria-label="Фильм дня"
    >
      {previous?.url && previous.movie.id !== movie.id && (
        <img className={`spotlight-previous${backdrop ? "" : " leaving"}`} alt="" src={previous.url} />
      )}
      {backdrop && (
        <img
          key={`backdrop-${movie.id}`}
          className="spotlight-image"
          src={backdrop}
          alt=""
        />
      )}
      {!backdrop && <div className="spotlight-poster" key={`poster-${movie.id}`}><Poster movie={movie} eager /></div>}
      <div className="spotlight-shade" />
      <div className="hero-copy spotlight-copy">
        <div className="spotlight-description" key={movie.id}>
          <div className="hero-label">
            <Film size={15} />
            {shownIndex === 0 ? "Фильм дня" : "Ещё на вечер"}
          </div>
          <h2>{movie.title}</h2>
          <div className="spotlight-meta">
            {movie.rating > 0 && (
              <span>
                <Star size={14} fill="currentColor" />
                {rating(movie.rating)}
              </span>
            )}
            {[
              movie.year,
              parts(movie.genres).slice(0, 2).join(", "),
              duration(movie.runtime),
            ]
              .filter(Boolean)
              .map((item) => <span key={item}>{item}</span>)}
          </div>
          {movie.overview && <p className="spotlight-synopsis">{preview(movie.overview)}</p>}
        </div>
        <button className="button light" onClick={() => open(movie)}>
          О фильме <ArrowUpRight size={15} />
        </button>
      </div>
      {films.length > 1 && (
        <div className="spotlight-navigation">
          <div className="spotlight-lanes" aria-label="Выбрать фильм дня">
            {films.map((film, i) => (
              <button
                key={film.id}
                className="spotlight-lane"
                type="button"
                aria-label={film.title}
                aria-current={i === shownIndex ? "true" : undefined}
                onClick={() => change(i)}
              >
                {i === shownIndex && (
                  <span
                    className="spotlight-progress"
                    data-paused={paused}
                    onAnimationEnd={() => move(1)}
                  />
                )}
              </button>
            ))}
          </div>
          <div className="hero-controls spotlight-controls">
            <button
              className="icon-button"
              aria-label="Предыдущий фильм дня"
              onClick={() => move(-1)}
            >
              <ChevronLeft />
            </button>
            <button
              className="icon-button"
              aria-label="Следующий фильм дня"
              onClick={() => move(1)}
            >
              <ChevronRight />
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
