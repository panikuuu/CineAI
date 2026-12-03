import { useId, useRef, useState } from "react";
import { api, type UserState } from "./client";
import { RatingFields } from "./RatingFields";
import { isCompleteRating, personalScore, ratingTotal, type RatingDraft } from "./ratings";

type RatingMode = "quick" | "detailed";

const ratingModes: { value: RatingMode; label: string }[] = [
  { value: "quick", label: "Быстрая оценка" },
  { value: "detailed", label: "По пяти критериям" },
];
const quickScores = Array.from({ length: 10 }, (_, index) => index + 1);

export function FilmRating({ id, user, login, onUpdate, compact = false }: {
  id: number;
  user: UserState;
  login: () => void;
  onUpdate: (user: UserState) => void;
  compact?: boolean;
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
  const editing = !!user.username && (editorOpen ?? (!saved && !compact));
  const ready = mode === "quick" ? score !== null : isCompleteRating(fields);

  function openEditor(initial: RatingMode) {
    if (!user.username) {
      login();
      return;
    }
    setMode(initial);
    setScore(saved?.score ?? (saved && !saved.criteria ? saved.total : null));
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
      selection = { id, score, mode: "impression" as const };
    } else {
      if (!isCompleteRating(fields)) return;
      selection = { id, criteria: fields, mode: "breakdown" as const };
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
    <section className={`film-rating${compact ? " film-rating-compact" : ""}`} aria-label="Ваша оценка">
      <div className="film-rating-heading">
        <strong>Ваша оценка</strong>
        <span className="rating" aria-live="polite">{saved && personalScore(saved.total)}</span>
        {!editing && (
          <button ref={editButton} type="button" className="button" onClick={() => openEditor(saved?.criteria && saved.score === undefined ? "detailed" : "quick")}>
            {saved ? "Изменить оценку" : "Оценить"}
          </button>
        )}
      </div>
      {saved && !editing && (
        <div className="rating-breakdown-summary">
          {saved.criteria && saved.score !== undefined && (
            <span className="muted">Среднее по критериям {personalScore(ratingTotal(saved.criteria))}</span>
          )}
          <button type="button" className="rating-breakdown-link" onClick={() => openEditor("detailed")}>
            {saved.criteria ? "Посмотреть пять оценок" : "Оценить по пяти критериям"}
          </button>
        </div>
      )}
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
            </>
          ) : (
            <>
              <RatingFields draft={fields} onChange={setFields} disabled={pending} />
              {(saved?.score !== undefined || (saved && !saved.criteria)) && (
                <p className="muted">Общая оценка {personalScore(saved.total)} сохранится отдельно.</p>
              )}
            </>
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
