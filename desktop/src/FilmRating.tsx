import { useRef, useState } from "react";
import { api, type UserState } from "./client";
import { RatingFields } from "./RatingFields";
import { isCompleteRating, personalScore, type RatingDraft } from "./ratings";

export function FilmRating({ id, user, login, onUpdate }: {
  id: number;
  user: UserState;
  login: () => void;
  onUpdate: (user: UserState) => void;
}) {
  const saved = user.rating_details[id];
  const [draft, setDraft] = useState<RatingDraft | null>(null);
  const [showFirst, setShowFirst] = useState(true);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const editButton = useRef<HTMLButtonElement>(null);
  const editing = draft !== null || (!!user.username && !saved && showFirst);
  const fields = draft ?? {};

  function closeEditor() {
    setDraft(null);
    setShowFirst(false);
    setError("");
    requestAnimationFrame(() => editButton.current?.focus());
  }

  async function save() {
    if (!isCompleteRating(fields) || pending) return;
    setPending(true);
    setError("");
    try {
      onUpdate(await api("rate", { id, criteria: fields }));
      closeEditor();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="film-rating" aria-label="Ваша оценка">
      <div className="film-rating-heading">
        <strong>Ваша оценка</strong>
        <span className="rating" aria-live="polite">{saved && personalScore(saved.total)}</span>
        {!editing && (
          <button ref={editButton} type="button" className="button" onClick={() => {
            if (!user.username) {
              login();
              return;
            }
            setDraft(saved?.criteria ?? {});
          }}>
            {saved ? "Изменить оценку" : "Оценить"}
          </button>
        )}
      </div>
      {saved && !saved.criteria && <p className="muted">Оценка без разбивки по критериям.</p>}
      {editing && (
        <form onSubmit={(event) => { event.preventDefault(); void save(); }}>
          <RatingFields draft={fields} onChange={setDraft} disabled={pending} />
          {error && <p className="error" role="alert">{error}</p>}
          <div className="actions">
            <button className="button accent" type="submit" disabled={pending || !isCompleteRating(fields)}>
              Сохранить оценку
            </button>
            <button className="button" type="button" disabled={pending} onClick={closeEditor}>Отмена</button>
          </div>
        </form>
      )}
    </section>
  );
}
