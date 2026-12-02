import { useId, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { ChevronUp } from "lucide-react";

type Props = {
  label: string;
  value: string;
  min?: number;
  max?: number;
  onChange: (year: string) => void;
};

export default function CatalogYearField({ label, value, min = 1870, max = 2100, onChange }: Props) {
  const id = useId();
  const listId = `${id}-years`;
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const [activeYear, setActiveYear] = useState<number | null>(null);
  const first = Math.max(1870, min);
  const last = Math.min(new Date().getFullYear(), max);
  const expanded = activeYear !== null;

  useLayoutEffect(() => {
    const invalid = value !== "" && (Number(value) < first || Number(value) > Math.min(max, 2100));
    input.current?.setCustomValidity(invalid ? "Проверьте границы периода." : "");
  }, [value, first, max]);

  useLayoutEffect(() => {
    const menu = list.current;
    if (!menu || activeYear === null) return;
    const option = menu.children[activeYear - first] as HTMLElement | undefined;
    if (!option) return;
    const bottom = option.offsetTop + option.offsetHeight;
    if (option.offsetTop < menu.scrollTop) menu.scrollTop = option.offsetTop;
    else if (bottom > menu.scrollTop + menu.clientHeight) menu.scrollTop = bottom - menu.clientHeight;
  }, [activeYear, first]);

  function choose(year: number) {
    onChange(String(year));
    setActiveYear(null);
  }

  function navigate(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      event.preventDefault();
      if (first <= last) {
        const step = event.key === "ArrowUp" ? -1 : 1;
        setActiveYear(activeYear === null ? last : Math.min(last, Math.max(first, activeYear + step)));
      }
    } else if (activeYear !== null && event.key === "Enter") {
      event.preventDefault();
      choose(activeYear);
    } else if (expanded && event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      setActiveYear(null);
    }
  }

  return (
    <div className="catalog-year-field">
      <label htmlFor={id}>
        {label}
        <input
          id={id} ref={input} type="text" inputMode="numeric" pattern="[0-9]{4}" maxLength={4}
          autoComplete="off" role="combobox" aria-expanded={expanded} aria-controls={listId}
          aria-activedescendant={expanded ? `${listId}-${activeYear}` : undefined}
          value={value}
          onClick={() => setActiveYear(expanded || first > last ? null : last)}
          onBlur={() => setActiveYear(null)}
          onKeyDown={navigate}
          onChange={(event) => {
            setActiveYear(null);
            onChange(event.target.value);
          }}
        />
      </label>
      <ChevronUp className="catalog-year-chevron" size={15} aria-hidden="true" />
      <ul ref={list} id={listId} className="catalog-year-list" role="listbox" aria-label={label}
        hidden={!expanded} onMouseDown={(event) => event.preventDefault()}>
        {expanded && Array.from({ length: last - first + 1 }, (_, index) => {
          const year = first + index;
          return (
            <li key={year} id={`${listId}-${year}`} role="option"
              aria-selected={String(year) === value} data-active={year === activeYear}
              onClick={() => choose(year)}>
              {year}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
