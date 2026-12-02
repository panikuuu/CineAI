import { useId, type CSSProperties } from "react";
import { Info } from "lucide-react";
import { criteria, isCompleteRating, personalScore, ratingTotal, type RatingDraft } from "./ratings";
import "./ratings.css";

function RatingHelp() {
  return (
    <details className="rating-help">
      <summary><Info size={14} aria-hidden="true" /> Критерии оценки</summary>
      <div className="rating-help-panel">
        <p>Выберите от 1 до 10 для каждого критерия. Сумма пяти баллов делится на пять.</p>
        <p>(8 + 7 + 9 + 6 + 8) ÷ 5 = <b>7.6 / 10</b></p>
        {criteria.map(({ key, label, description }) => (
          <details key={key}>
            <summary>{label}</summary>
            <p>{description}</p>
          </details>
        ))}
      </div>
    </details>
  );
}

export function RatingFields({ draft, onChange, disabled }: {
  draft: RatingDraft;
  onChange: (draft: RatingDraft) => void;
  disabled: boolean;
}) {
  const id = useId();
  const total = isCompleteRating(draft) ? ratingTotal(draft) : undefined;

  function field({ key, label }: (typeof criteria)[number]) {
    const inputId = `${id}-${key}`;
    const selected = draft[key];
    const value = selected ?? 1;
    const choose = (next: number) => onChange({ ...draft, [key]: next });
    return (
      <div className="rating-field" key={key} data-selected={selected !== undefined}>
        <label htmlFor={inputId}>{label}</label>
        <input
          id={inputId} type="range" min={1} max={10} step={1} value={value}
          aria-valuetext={selected === undefined ? "Балл ещё не выбран" : `${value} из 10`}
          style={{ "--fill": `${(value - 1) * 100 / 9}%` } as CSSProperties}
          onChange={(event) => choose(event.currentTarget.valueAsNumber)}
          onClick={(event) => { if (selected === undefined) choose(event.currentTarget.valueAsNumber); }}
          onKeyDown={(event) => {
            // A range at its minimum emits no change event when choosing 1 again.
            if (event.key === " " || event.key === "Enter" ||
                (selected === undefined && ["Home", "ArrowLeft", "ArrowDown"].includes(event.key))) {
              event.preventDefault();
              choose(value);
            }
          }}
        />
        <span className="rating-field-value" aria-hidden="true">{selected ?? "—"}</span>
      </div>
    );
  }

  return (
    <div className="rating-fields">
      <fieldset className="rating-sliders" aria-label="Пять критериев, от 1 до 10" disabled={disabled}>
        {criteria.map(field)}
      </fieldset>
      <div className="rating-field-footer">
        <RatingHelp />
        <output className={total === undefined ? "muted" : "rating"}>
          {total === undefined ? "Выберите все пять баллов" : `Среднее · ${personalScore(total)}`}
        </output>
      </div>
    </div>
  );
}
