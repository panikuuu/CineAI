import { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  Film,
  Pause,
  Play,
  Star,
} from "lucide-react";
import { artwork, type Movie } from "./client";
import { duration, parts, rating } from "./components";
import "./spotlight.css";

const slides = new Map<number, Promise<string>>();
function readyBackdrop(movie: Movie) {
  const cached = slides.get(movie.id);
  if (cached) return cached;
  const urls = [
    ...new Set(
      [artwork(movie, "backdrop"), movie.backdrop_url].filter(Boolean),
    ),
  ];
  const request = new Promise<string>((resolve) => {
    const image = new Image();
    let candidate = 0;
    const timeout = window.setTimeout(() => resolve(""), 5000);
    image.onload = () => {
      window.clearTimeout(timeout);
      resolve(image.src);
    };
    image.onerror = () => {
      candidate++;
      if (candidate < urls.length) image.src = urls[candidate];
      else {
        window.clearTimeout(timeout);
        resolve("");
      }
    };
    if (urls.length) image.src = urls[0];
    else {
      window.clearTimeout(timeout);
      resolve("");
    }
  }).then((url) => {
    if (!url) slides.delete(movie.id);
    return url;
  });
  slides.set(movie.id, request);
  return request;
}

type Slide = { movie: Movie; index: number; url: string };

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
  const [current, setCurrent] = useState<Slide>();
  const [previous, setPrevious] = useState<Slide>();
  const [playing, setPlaying] = useState(
    () => !matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const [active, setActive] = useState(!document.hidden);
  const [visible, setVisible] = useState(true);
  const root = useRef<HTMLElement>(null);
  const nextSlide = films[index];
  const paused = !playing || hovered || focused || !active || !visible;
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
    if (!nextSlide) return;
    let mounted = true;
    readyBackdrop(nextSlide).then((url) => {
      if (mounted) setCurrent({ movie: nextSlide, index, url });
    });
    return () => {
      mounted = false;
    };
  }, [nextSlide, index]);
  useEffect(() => {
    if (!current) return;
    const following = films[(current.index + 1) % films.length];
    if (following && following.id !== current.movie.id)
      void readyBackdrop(following);
    const timer = window.setTimeout(() => setPrevious(current), 530);
    return () => {
      window.clearTimeout(timer);
    };
  }, [current, films]);
  if (!nextSlide) return null;
  const shown = current ?? { movie: nextSlide, index, url: "" };
  const movie = shown.movie;
  return (
    <section
      ref={root}
      className="hero spotlight"
      aria-label="Фильм дня"
      onPointerEnter={() => setHovered(true)}
      onPointerLeave={() => setHovered(false)}
      onFocusCapture={() => setFocused(true)}
      onBlurCapture={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node))
          setFocused(false);
      }}
    >
      {previous?.url && previous.movie.id !== shown.movie.id && (
        <img className="spotlight-previous" alt="" src={previous.url} />
      )}
      {shown.url && (
        <img
          key={movie.id}
          className="spotlight-image"
          src={shown.url}
          alt=""
        />
      )}
      <div className="spotlight-shade" />
      <div className="hero-copy spotlight-copy" key={movie.id}>
        <div className="hero-label">
          <Film size={15} />
          Фильм дня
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
            .map((item) => (
              <span key={item}>{item}</span>
            ))}
        </div>
        {movie.overview && <p className="spotlight-synopsis">{preview(movie.overview)}</p>}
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
                aria-current={i === shown.index ? "true" : undefined}
                onClick={() => change(i)}
              >
                {i === shown.index && (
                  <span
                    key={shown.index}
                    className="spotlight-progress"
                    data-paused={paused || index !== shown.index}
                    onAnimationEnd={() => {
                      if (index === shown.index) move(1);
                    }}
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
              aria-label={
                playing
                  ? "Поставить автолистание на паузу"
                  : "Включить автолистание"
              }
              onClick={() => setPlaying((v) => !v)}
            >
              {playing ? <Pause size={15} /> : <Play size={15} />}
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
