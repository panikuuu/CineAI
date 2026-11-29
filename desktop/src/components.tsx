import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import {
  ArrowUpRight,
  Bookmark,
  Check,
  Eye,
  ThumbsDown,
  ThumbsUp,
  ChevronRight,
  Film,
  Heart,
  Minus,
  Plus,
  Star,
  X,
} from "lucide-react";
import { artwork, type FeedbackKind, type Movie } from "./client";

export function parts(value: string | string[] | undefined | null): string[] {
  return Array.isArray(value)
    ? value
    : (value || "")
        .split("|")
        .map((s) => s.trim())
        .filter(Boolean);
}

export function duration(minutes?: number | null) {
  if (!minutes) return "";
  const h = Math.floor(minutes / 60),
    m = minutes % 60;
  return [h ? `${h} ч` : "", m ? `${m} мин` : ""].filter(Boolean).join(" ");
}

export function rating(value?: number | null) {
  return value
    ? value.toLocaleString("ru-RU", {
        minimumFractionDigits: 1,
        maximumFractionDigits: 1,
      })
    : "—";
}

export function Poster({
  movie,
  eager = false,
}: {
  movie: Movie;
  eager?: boolean;
}) {
  const [broken, setBroken] = useState<string[]>([]);
  const local = artwork(movie, "poster");
  const url = [local, movie.poster_url].find(
    (src) => src && !broken.includes(src),
  );
  return (
    <span className="poster">
      <span className="type-poster" aria-hidden="true">
        <Film size={18} />
        <b>{movie.title}</b>
        <small>{movie.year}</small>
      </span>
      {url && (
        <img
          src={url}
          alt=""
          loading={eager ? "eager" : "lazy"}
          decoding="async"
          onError={() => setBroken((prev) => [...prev, url])}
        />
      )}
    </span>
  );
}

export function MovieCard({
  movie,
  open,
  reason,
  marked,
  save,
  eager,
  selected,
  choose,
  feedback,
}: {
  movie: Movie;
  open: (m: Movie) => void;
  reason?: string;
  marked?: boolean;
  save?: (m: Movie) => void;
  eager?: boolean;
  selected?: boolean;
  choose?: (m: Movie) => void;
  feedback?: (kind: FeedbackKind) => void;
}) {
  const genres = [...new Set([...parts(movie.genres), ...(movie.facets ?? [])])];
  const action = choose || open;
  return (
    <article
      className={`movie-card tint-${movie.id % 6}${selected ? " selected" : ""}`}
    >
      <button
        className="card-hit"
        type="button"
        onClick={() => action(movie)}
        aria-label={
          choose
            ? `${selected ? "Убрать" : "Выбрать"} «${movie.title}»`
            : `Открыть «${movie.title}»`
        }
        aria-pressed={choose ? !!selected : undefined}
      />
      <Poster movie={movie} eager={eager} />
      <div className="card-copy">
        <div className="card-top">
          <span className="card-year">{movie.year || "Фильм"}</span>
          {choose ? (
            <span className={`mark ${selected ? "on" : ""}`}>
              {selected ? <Check size={15} /> : <Plus size={15} />}
            </span>
          ) : (
            save && (
              <button
                className={`mark ${marked ? "on" : ""}`}
                type="button"
                onClick={() => save(movie)}
                aria-pressed={!!marked}
                aria-label={`${marked ? "Убрать из списка" : "Посмотреть позже"}: ${movie.title}`}
                title={marked ? "Убрать из списка" : "Посмотреть позже"}
              >
                <Bookmark size={15} fill={marked ? "currentColor" : "none"} />
              </button>
            )
          )}
        </div>
        <h3 title={movie.title}>{movie.title}</h3>
        {movie.original_title && movie.original_title !== movie.title && (
          <span className="original-line" title={movie.original_title}>
            {movie.original_title}
          </span>
        )}
        <div className="card-tags">
          {genres.slice(0, 4).map((g) => (
            <span key={g}>{g}</span>
          ))}
        </div>
        <div className="card-bottom">
          <span className="rating">
            <Star size={12} fill="currentColor" />
            {rating(movie.rating)}
          </span>
          {movie.runtime ? <span>{movie.runtime} мин</span> : null}
          <ArrowUpRight className="card-open" size={15} />
        </div>
      </div>
      {reason && <p className="card-reason">{reason}</p>}
      {feedback && (
        <div className="card-feedback" aria-label="Уточнить рекомендации">
          <button
            type="button"
            onClick={() => feedback("seen")}
            aria-label={`Уже смотрел: ${movie.title}`}
          >
            <Eye size={14} /> Уже смотрел
          </button>
          <button
            type="button"
            onClick={() => feedback("less")}
            aria-label={`Меньше такого: ${movie.title}`}
          >
            <ThumbsDown size={14} /> Меньше такого
          </button>
          <button type="button" onClick={() => feedback("more")} aria-label={`Больше такого: ${movie.title}`}>
            <ThumbsUp size={14} /> Больше такого
          </button>
        </div>
      )}
    </article>
  );
}

export function Section({
  title,
  children,
  action,
  actionLabel,
  count,
}: {
  title: string;
  children: ReactNode;
  action?: () => void;
  actionLabel?: string;
  count?: number;
}) {
  return (
    <section className="section">
      <div className="section-head">
        <h2>
          {title}
          {count !== undefined && (
            <small>{count.toLocaleString("ru-RU")}</small>
          )}
        </h2>
        {action && (
          <button className="subtle" onClick={action}>
            {actionLabel || "Показать все"}
            <ChevronRight size={15} />
          </button>
        )}
      </div>
      {children}
    </section>
  );
}

export function Modal({
  title,
  close,
  children,
  wide = false,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  const id = useId();
  const ref = useRef<HTMLDialogElement>(null);
  const closeRef = useRef(close);
  closeRef.current = close;
  useEffect(() => {
    const dialog = ref.current;
    const previous = document.activeElement as HTMLElement | null;
    dialog?.showModal();
    const cancel = (event: Event) => {
      event.preventDefault();
      closeRef.current();
    };
    dialog?.addEventListener("cancel", cancel);
    return () => {
      dialog?.removeEventListener("cancel", cancel);
      dialog?.close();
      previous?.focus({ preventScroll: true });
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={`modal ${wide ? "wide-modal" : ""}`}
      aria-labelledby={id}
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          const r = e.currentTarget.getBoundingClientRect();
          if (
            e.clientX < r.left ||
            e.clientX > r.right ||
            e.clientY < r.top ||
            e.clientY > r.bottom
          )
            close();
        }
      }}
    >
      <header className="modal-head">
        <h2 id={id}>{title}</h2>
        <button aria-label="Закрыть" className="icon-button" onClick={close}>
          <X size={19} />
        </button>
      </header>
      {children}
    </dialog>
  );
}

export function Empty({
  title,
  children,
  action,
  label,
}: {
  title: string;
  children?: ReactNode;
  action?: () => void;
  label?: string;
}) {
  return (
    <div className="empty">
      <Film size={24} strokeWidth={1.5} />
      <h3>{title}</h3>
      {children && <p>{children}</p>}
      {action && (
        <button className="button" onClick={action}>
          {label}
        </button>
      )}
    </div>
  );
}

export function MarkButton({
  kind,
  active,
  run,
}: {
  kind: "watch" | "favorite";
  active: boolean;
  run: () => void;
}) {
  const Icon = kind === "watch" ? Bookmark : Heart;
  const title =
    kind === "watch"
      ? active
        ? "В списке"
        : "Посмотреть позже"
      : active
        ? "В избранном"
        : "В избранное";
  return (
    <button
      className={`button ${active ? "marked" : ""}`}
      onClick={run}
      aria-pressed={active}
    >
      <Icon size={16} fill={active ? "currentColor" : "none"} />
      {title}
    </button>
  );
}

export function CompareItem({
  movie,
  remove,
  open,
}: {
  movie: Movie;
  remove: () => void;
  open: () => void;
}) {
  return (
    <div className="compare-film">
      <Poster movie={movie} />
      <div>
        <button className="plain-title" onClick={open}>
          {movie.title}
        </button>
        <p>
          {movie.year} · {duration(movie.runtime)}
        </p>
      </div>
      <button
        className="icon-button"
        title="Убрать из сравнения"
        aria-label={`Убрать ${movie.title} из сравнения`}
        onClick={remove}
      >
        <Minus size={16} />
      </button>
    </div>
  );
}
