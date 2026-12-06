import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowUpRight, ChevronLeft, ChevronRight } from "lucide-react";
import { artwork, type Movie } from "./client";
import { Modal } from "./components";
import { trailerStillUrl, type MovieMedia } from "./film-media";
import galleryData from "../../data/film-gallery.json";
import "./film-frames.css";

type Frame = { image: string; thumb: string; caption: string; width: number; height: number };
type Gallery = { source: string; credit: string; frames: Frame[] };
const galleries: Record<string, Gallery> = galleryData;
const minWideEquivalent = 960;
const minHeight = 400;

function FrameThumb({ frame, active, choose, opensGallery = false }: {
  frame: Frame; active: boolean; choose: () => void; opensGallery?: boolean;
}) {
  const [broken, setBroken] = useState(false);
  return (
    <button type="button" aria-label={frame.caption} aria-pressed={opensGallery ? undefined : active}
      aria-haspopup={opensGallery ? "dialog" : undefined} onClick={choose}>
      {!broken && <img src={frame.thumb} alt="" loading="lazy" decoding="async" onError={() => setBroken(true)} />}
      {(broken || opensGallery) && <span>{frame.caption}</span>}
    </button>
  );
}

export default function FilmFrames({ movie, media, compact = false, panorama = false }: {
  movie: Movie; media?: MovieMedia; compact?: boolean; panorama?: boolean;
}) {
  const fromTrailer = useMemo(() => {
    const image = trailerStillUrl(media);
    if (!image || !media?.still) return undefined;
    const { width, height } = media.still;
    return {
      source: `https://www.youtube.com/watch?v=${media.trailer}`,
      credit: "Трейлер на YouTube",
      frames: [{ image, thumb: image, caption: "Кадр из трейлера", width, height }],
    };
  }, [media]);
  const gallery = galleries[movie.id] ?? fromTrailer;
  const section = useRef<HTMLElement>(null);
  const [visible, setVisible] = useState(false);
  const [galleryOpen, setGalleryOpen] = useState(false);
  const [failed, setFailed] = useState<string[]>([]);
  const [requested, setRequested] = useState<string>();
  const [displayed, setDisplayed] = useState<Frame>();
  const fallbacks = [media?.backdrop, artwork(movie, "backdrop"), movie.backdrop_url];
  const fallback = fallbacks.find((url) => url && !failed.includes(url));
  const frames = gallery?.frames.filter((frame) => !failed.includes(frame.image)) ?? [];
  const index = Math.max(0, frames.findIndex((frame) => frame.image === requested));
  const selected = frames[index];
  const next = frames[(index + 1) % frames.length];
  const show = (offset: number) => setRequested(frames[(index + offset + frames.length) % frames.length]?.image);
  const readyPosition = frames.findIndex((frame) => frame.image === displayed?.image);
  const showPreview = panorama ? galleryOpen : visible;

  useEffect(() => {
    if (panorama || !section.current || !gallery) return;
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        setVisible(true);
        observer.disconnect();
      }
    });
    observer.observe(section.current);
    return () => observer.disconnect();
  }, [gallery, panorama]);

  useEffect(() => {
    if (!showPreview || !selected) return;
    let active = true;
    const image = new Image();
    const reject = () => {
      if (!active) return;
      active = false;
      setFailed((list) => [...list, selected.image]);
    };
    const timeout = window.setTimeout(reject, 6000);
    image.decoding = "async";
    image.src = selected.image;
    image.decode().then(() => {
      if (!active) return;
      const wideEquivalent = Math.max(image.naturalWidth, image.naturalHeight * 16 / 9);
      if (wideEquivalent < minWideEquivalent || image.naturalHeight < minHeight) {
        reject();
        return;
      }
      setDisplayed(selected);
    }, reject).finally(() => window.clearTimeout(timeout));
    return () => {
      active = false;
      window.clearTimeout(timeout);
    };
  }, [selected, showPreview]);

  useEffect(() => {
    if (!showPreview || !displayed || displayed !== selected || !next || next === selected) return;
    const image = new Image();
    image.fetchPriority = "low";
    image.src = next.image;
  }, [displayed, next, selected, showPreview]);

  const main = displayed?.image || (!compact && !panorama ? fallback : undefined);
  if (!main && !selected) return null;
  const viewer = (
    <figure className="frame-gallery">
        <div className="frame-view">
          {main && (
            <img
              key={main}
              src={main}
              alt={displayed ? `${movie.title}. ${displayed.caption}` : `Изображение к фильму «${movie.title}»`}
              loading={displayed ? "eager" : "lazy"}
              decoding="async"
              style={displayed ? { maxWidth: displayed.width, maxHeight: displayed.height } : undefined}
              onError={() => {
                setFailed((list) => [...list, main]);
                if (displayed?.image === main) setDisplayed(undefined);
              }}
            />
          )}
          {!main && selected && <span className="frame-wait">Загружаем кадры…</span>}
          {showPreview && frames.length > 1 && (
            <div className="frame-controls" role="group" aria-label="Переключение кадров">
              <button type="button" className="icon-button" aria-label="Предыдущий кадр" onClick={() => show(-1)}><ChevronLeft size={18} /></button>
              <span>{Math.max(0, readyPosition) + 1} / {frames.length}</span>
              <button type="button" className="icon-button" aria-label="Следующий кадр" onClick={() => show(1)}><ChevronRight size={18} /></button>
            </div>
          )}
        </div>
        <figcaption aria-live="polite">{displayed?.caption || (main ? "Изображение из каталога" : "")}</figcaption>
    </figure>
  );
  return (
    <section className={`film-frames${compact ? " film-frames-compact" : ""}${panorama ? " film-frames-panorama" : ""}`} aria-label={gallery ? "Кадры фильма" : "Изображение фильма"} ref={section}
      onKeyDown={(event) => {
        if (frames.length < 2 || !["ArrowLeft", "ArrowRight"].includes(event.key)) return;
        if (!galleryOpen && (!(event.target instanceof HTMLElement) || !event.target.closest(".frame-controls, .frame-thumbnails"))) return;
        event.preventDefault();
        show(event.key === "ArrowLeft" ? -1 : 1);
      }}>
      <header className="film-extra-heading">
        <h3>{gallery ? "Кадры" : "Изображение фильма"}</h3>
        {gallery && (
          <a href={gallery.source} target="_blank" rel="noreferrer">{gallery.credit} <ArrowUpRight size={13} /></a>
        )}
      </header>
      {panorama ? galleryOpen && (
        <Modal title={`Кадры · ${movie.title}`} close={() => setGalleryOpen(false)} wide>
          <div className="modal-body film-frame-viewer">{viewer}</div>
        </Modal>
      ) : viewer}
      {(panorama || (visible && frames.length > 1)) && (
        <div className="frame-thumbnails">
          {frames.map((frame) => (
            <FrameThumb key={frame.image} frame={frame} active={frame === displayed} opensGallery={panorama} choose={() => {
              setRequested(frame.image);
              if (panorama) setGalleryOpen(true);
            }} />
          ))}
        </div>
      )}
    </section>
  );
}
