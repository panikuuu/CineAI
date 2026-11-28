import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from "react";
import {
  ArrowLeft,
  ArrowRight,
  Heart,
  LoaderCircle,
  SkipForward,
  X,
} from "lucide-react";
import { api, type Movie, type UserState } from "./client";
import { duration, Modal, parts, Poster } from "./components";
import "./swipe.css";

const MAX_ANSWERS = 12;
const SWIPE_THRESHOLD = 66;
const ANIMATION_MS = 145;

type Vote = "likes" | "dislikes" | "passed";
type Answers = Record<Vote, number[]>;

const initialAnswers: Answers = { likes: [], dislikes: [], passed: [] };

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : String(error);
}

export default function SwipeOnboarding({
  complete,
}: {
  complete: (state: UserState) => void;
}) {
  const [answers, setAnswers] = useState<Answers>(initialAnswers);
  const [movie, setMovie] = useState<Movie | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [finished, setFinished] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [exit, setExit] = useState<Vote | null>(null);
  const [dragOffset, setDragOffset] = useState(0);
  const [dragging, setDragging] = useState(false);
  const pointer = useRef<{ x: number; id: number } | null>(null);
  const busy = useRef(true);
  const submitting = useRef(false);
  const mounted = useRef(false);
  const count =
    answers.likes.length + answers.dislikes.length + answers.passed.length;

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    let arrival: ReturnType<typeof setTimeout> | undefined;
    const reducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    const renderAt =
      performance.now() + (count && !reducedMotion ? ANIMATION_MS : 0);

    function settle(fn: () => void) {
      if (cancelled) return;
      const wait = renderAt - performance.now();
      if (wait > 0) arrival = setTimeout(fn, wait);
      else fn();
    }

    const request =
      count >= MAX_ANSWERS
        ? Promise.resolve(null)
        : api("onboarding_next", answers);

    void request.then(
      (next) =>
        settle(() => {
          setMovie(next);
          setFinished(!next);
          setLoading(false);
          setExit(null);
          setDragOffset(0);
          busy.current = false;
        }),
      (failure) =>
        settle(() => {
          setError(errorMessage(failure));
          setLoading(false);
          setExit(null);
          setMovie(null);
          setDragOffset(0);
          busy.current = false;
        }),
    );

    return () => {
      cancelled = true;
      clearTimeout(arrival);
    };
  }, [answers, attempt, count]);

  const vote = useCallback(
    (value: Vote) => {
      if (!movie || busy.current || submitting.current) return;
      busy.current = true;
      setError("");
      setLoading(true);
      setExit(value);
      setAnswers((current) => ({
        ...current,
        [value]: [...current[value], movie.id],
      }));
    },
    [movie],
  );

  async function finish() {
    if (submitting.current) return;
    submitting.current = true;
    setSaving(true);
    setError("");
    try {
      const state = await api("onboard_swipes", {
        likes: answers.likes,
        dislikes: answers.dislikes,
      });
      if (mounted.current) complete(state);
    } catch (failure) {
      if (!mounted.current) return;
      setError(errorMessage(failure));
      setSaving(false);
      submitting.current = false;
    }
  }

  useEffect(() => {
    function handleKey(event: KeyboardEvent) {
      if (
        event.defaultPrevented ||
        event.repeat ||
        event.altKey ||
        event.ctrlKey ||
        event.metaKey
      )
        return;
      const pressed = event.key;
      if (pressed === "ArrowLeft" || pressed === "ArrowRight") {
        event.preventDefault();
        vote(pressed === "ArrowLeft" ? "dislikes" : "likes");
      }
    }
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [vote]);

  function startDrag(event: ReactPointerEvent<HTMLDivElement>) {
    if (
      busy.current ||
      submitting.current ||
      !event.isPrimary ||
      event.button !== 0
    )
      return;
    const { pointerId, clientX } = event;
    pointer.current = { id: pointerId, x: clientX };
    event.currentTarget.setPointerCapture(pointerId);
    setDragging(true);
  }

  function moveDrag(event: ReactPointerEvent<HTMLDivElement>) {
    const start = pointer.current;
    if (start?.id !== event.pointerId) return;
    setDragOffset(Math.max(-220, Math.min(220, event.clientX - start.x)));
  }

  function endDrag(
    event: ReactPointerEvent<HTMLDivElement>,
    cancelled = false,
  ) {
    const start = pointer.current;
    if (start?.id !== event.pointerId) return;
    pointer.current = null;
    setDragging(false);
    const distance = event.clientX - start.x;
    if (cancelled || Math.abs(distance) < SWIPE_THRESHOLD) setDragOffset(0);
    else vote(distance < 0 ? "dislikes" : "likes");
  }

  function retry() {
    busy.current = true;
    setError("");
    setLoading(true);
    setAttempt((previous) => previous + 1);
  }

  const hint =
    dragOffset >= SWIPE_THRESHOLD
      ? "likes"
      : dragOffset <= -SWIPE_THRESHOLD
        ? "dislikes"
        : undefined;
  const available = Boolean(movie && !loading && !saving);
  const ratingCount = answers.likes.length + answers.dislikes.length;

  return (
    <Modal title="Настроим ваш вкус" wide close={() => void finish()}>
      <div className="swipe-onboarding modal-body">
        <p className="swipe-intro">
          Отметьте знакомые фильмы. Следующая карточка подстроится под ваши
          ответы.
        </p>
        <div className="swipe-progress">
          <progress
            max={MAX_ANSWERS}
            value={count}
            aria-label="Обработано карточек"
          />
          <span>
            {count} из {MAX_ANSWERS}
          </span>
        </div>

        <div className="swipe-stage" aria-busy={loading}>
          {movie ? (
            <div
              key={movie.id}
              className="swipe-card"
              data-dragging={dragging}
              data-exit={exit || undefined}
              style={{
                translate: `${dragOffset}px 0`,
                rotate: `${dragOffset / 24}deg`,
              }}
              onPointerDown={startDrag}
              onPointerMove={moveDrag}
              onPointerUp={endDrag}
              onPointerCancel={(event) => endDrag(event, true)}
              onLostPointerCapture={(event) => endDrag(event, true)}
            >
              <Poster movie={movie} eager />
              <div className="swipe-film">
                <div className="swipe-meta">
                  {[movie.year, duration(movie.runtime)]
                    .filter(Boolean)
                    .join(" · ")}
                </div>
                <h3>{movie.title}</h3>
                {movie.original_title &&
                  movie.original_title !== movie.title && (
                    <p className="swipe-original">{movie.original_title}</p>
                  )}
                <div className="swipe-genres">
                  {parts(movie.genres)
                    .slice(0, 3)
                    .map((genre) => (
                      <span key={genre}>{genre}</span>
                    ))}
                </div>
                {movie.overview && (
                  <p className="swipe-synopsis">{movie.overview}</p>
                )}
              </div>
              {(hint || (exit && exit !== "passed")) && (
                <span
                  aria-hidden="true"
                  className="swipe-stamp"
                  data-vote={exit || hint}
                >
                  {(exit || hint) === "likes" ? "Понравился" : "Не моё"}
                </span>
              )}
            </div>
          ) : (
            <div className="swipe-status">
              {loading ? (
                <>
                  <LoaderCircle className="spin" size={23} aria-hidden="true" />
                  <span>Подбираем фильм…</span>
                </>
              ) : finished ? (
                <>
                  <Heart size={25} aria-hidden="true" />
                  <strong>Готово</strong>
                  <span>Можно открыть рекомендации.</span>
                </>
              ) : (
                <button className="button" onClick={retry}>
                  Повторить загрузку
                </button>
              )}
            </div>
          )}
          {movie && loading && (
            <div className="swipe-status swipe-awaiting" aria-hidden="true">
              <LoaderCircle className="spin" size={22} />
              <span>Подбираем следующий фильм…</span>
            </div>
          )}
        </div>

        {!finished && (
          <div className="swipe-actions">
            <button
              className="button swipe-negative"
              aria-keyshortcuts="ArrowLeft"
              disabled={!available}
              onClick={() => vote("dislikes")}
            >
              <X size={18} aria-hidden="true" />
              Не моё
            </button>
            <button
              className="button swipe-skip"
              disabled={!available}
              onClick={() => vote("passed")}
            >
              <SkipForward size={16} aria-hidden="true" />
              Не смотрел
            </button>
            <button
              className="button swipe-positive"
              aria-keyshortcuts="ArrowRight"
              disabled={!available}
              onClick={() => vote("likes")}
            >
              <Heart size={18} aria-hidden="true" />
              Понравился
            </button>
          </div>
        )}
        <p className="swipe-help">
          <ArrowLeft size={14} aria-hidden="true" />{" "}
          <ArrowRight size={14} aria-hidden="true" /> Перетащите карточку или
          используйте стрелки
        </p>
        {error && (
          <p role="alert" className="swipe-error">
            {error}
          </p>
        )}
      </div>
      <div className="modal-foot swipe-footer">
        <span>
          {ratingCount
            ? `Отмечено ${ratingCount}`
            : "Можно закончить в любой момент"}
        </span>
        <button
          className={ratingCount ? "button accent" : "button"}
          disabled={saving}
          onClick={() => void finish()}
        >
          {saving
            ? "Сохраняем…"
            : ratingCount || finished
              ? "Открыть рекомендации"
              : "Пропустить"}
        </button>
      </div>
    </Modal>
  );
}
