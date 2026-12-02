import { useId, useRef, useState } from "react";
import { api, type UserState } from "./client";
import { RatingFields } from "./RatingFields";
import { isCompleteRating, personalScore, type RatingDraft } from "./ratings";

type RatingMode = "quick" | "detailed";

const ratingModes: { value: RatingMode; label: string }[] = [
  { value: "quick", label: "Быстрая оценка" },
  { value: "detailed", label: "По пяти критериям" },
];
const quickScores = Array.from({ length: 10 }, (_, index) => index + 1);

export function FilmRating({ id, user, login, onUpdate }: {
  id: number;
  user: UserState;
  login: () => void;
  onUpdate: (user: UserState) => void;
}) {
  const saved = user.rating_details[id];
  const fieldId = useId();
  const [editorOpen, setEditorOpen] = useState<boolean | null>(null);
  const [mode, setMode] = useState<RatingMode>("quick");
  const [score, setScore] = useState<number | null>(null);
  const [fields, setFields] = useState<RatingDraft>({});
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const editButton = useRef<HTMLButtonElement>(null);
  const form = useRef<HTMLFormElement>(null);
  const editing = !!user.username && (editorOpen ?? !saved);
  const ready = mode === "quick" ? score !== null : isCompleteRating(fields);

  function openEditor() {
    if (!user.username) {
      login();
      return;
    }
    setMode(saved?.criteria ? "detailed" : "quick");
    setScore(saved && !saved.criteria ? saved.total : null);
    setFields(saved?.criteria ?? {});
    setEditorOpen(true);
    requestAnimationFrame(() => form.current?.querySelector<HTMLInputElement>("input:checked")?.focus());
  }

  function closeEditor() {
    setEditorOpen(false);
    setError("");
    requestAnimationFrame(() => editButton.current?.focus());
  }

  async function save() {
    if (pending) return;
    let selection;
    if (mode === "quick") {
      if (score === null) return;
      selection = { id, score };
    } else {
      if (!isCompleteRating(fields)) return;
      selection = { id, criteria: fields };
    }
    setPending(true);
    setError("");
    try {
      onUpdate(await api("rate", selection));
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
          <button ref={editButton} type="button" className="button" onClick={openEditor}>
            {saved ? "Изменить оценку" : "Оценить"}
          </button>
        )}
      </div>
      {saved && !saved.criteria && !editing && <p className="muted">Быстрая оценка.</p>}
      {editing && (
        <form ref={form} onSubmit={(event) => { event.preventDefault(); void save(); }}>
          <fieldset className="rating-mode-options" aria-label="Способ оценки" disabled={pending}>
            {ratingModes.map(({ value, label }) => (
              <label className="rating-option" key={value}>
                <input
                  type="radio" name={`${fieldId}-mode`} value={value}
                  checked={mode === value}
                  onChange={() => { setMode(value); setError(""); }}
                />
                <span>{label}</span>
              </label>
            ))}
          </fieldset>
          {mode === "quick" ? (
            <>
              <fieldset className="quick-rating-options" aria-label="Общий балл от 1 до 10" disabled={pending}>
                {quickScores.map((value) => (
                  <label className="rating-option" key={value}>
                    <input
                      type="radio" name={`${fieldId}-score`} value={value}
                      checked={score === value} onChange={() => setScore(value)}
                    />
                    <span>{value}</span>
                  </label>
                ))}
              </fieldset>
              {saved?.criteria && <p className="muted">Быстрый балл заменит сохранённую разбивку по критериям.</p>}
            </>
          ) : (
            <RatingFields draft={fields} onChange={setFields} disabled={pending} />
          )}
          {error && <p className="error" role="alert">{error}</p>}
          <div className="actions">
            <button className="button accent" type="submit" disabled={pending || !ready}>
              Сохранить оценку
            </button>
            <button className="button" type="button" disabled={pending} onClick={closeEditor}>Отмена</button>
          </div>
        </form>
      )}
    </section>
  );
}
