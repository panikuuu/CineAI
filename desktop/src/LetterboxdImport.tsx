import { useRef, useState, type ChangeEvent } from "react";
import { FileUp } from "lucide-react";
import { api, type LetterboxdReport, type UserState } from "./client";
import { Modal } from "./components";
import "./letterboxd-import.css";

const maxFileBytes = 16 * 1024 * 1024;

const skippedLabels = [
  ["existing", "Уже оценены в CineAI"],
  ["missing", "Отсутствуют в каталоге"],
  ["ambiguous", "Есть несколько совпадений"],
  ["duplicates", "Повторы с одинаковой оценкой"],
  ["conflicts", "Строки с разными оценками одного фильма"],
  ["invalid", "Строки с некорректными данными"],
] as const;

const exampleLabels = {
  missing: "отсутствует в каталоге",
  ambiguous: "несколько совпадений",
  conflict: "разные оценки в файле",
} as const;

function readData(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const url = reader.result;
      if (typeof url === "string" && url.includes(",")) resolve(url.split(",", 2)[1]);
      else reject(new Error("Не удалось прочитать файл."));
    };
    reader.onerror = () => reject(new Error("Не удалось прочитать файл."));
    reader.readAsDataURL(file);
  });
}

export default function LetterboxdImport({ close, onUpdate }: {
  close: () => void;
  onUpdate: (user: UserState) => void;
}) {
  const [picked, setPicked] = useState<{ name: string; data: string }>();
  const [report, setReport] = useState<LetterboxdReport>();
  const [applied, setApplied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);

  async function preview(event: ChangeEvent<HTMLInputElement>) {
    const file = event.currentTarget.files?.[0];
    event.currentTarget.value = "";
    if (!file || busy) return;
    setReport(undefined);
    setPicked(undefined);
    setApplied(false);
    setError("");
    if (file.size > maxFileBytes) {
      setError("Выберите файл размером до 16 МБ.");
      return;
    }
    setBusy(true);
    try {
      const data = await readData(file);
      const result = await api("letterboxd_import", { data });
      setPicked({ name: file.name, data });
      setReport(result.report);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  }

  async function applyRatings() {
    if (!picked || !report?.ready || busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await api("letterboxd_import", { data: picked.data, apply: true });
      if (result.user) onUpdate(result.user);
      setPicked({ ...picked, data: "" });
      setReport(result.report);
      setApplied(true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Импорт из Letterboxd" close={() => { if (!busy) close(); }}>
      <div className="modal-body form letterboxd-import" aria-busy={busy}>
        <p>В настройках Letterboxd откройте Data → Export your data. Выберите полученный ZIP или файл ratings.csv.</p>
        <input ref={fileInput} hidden type="file" accept=".zip,.csv,application/zip,text/csv" onChange={preview} disabled={busy} />
        <div className="letterboxd-file">
          <button type="button" className="button" disabled={busy} onClick={() => fileInput.current?.click()}>
            <FileUp size={16} aria-hidden="true" /> {picked ? "Выбрать другой файл" : "Выбрать файл"}
          </button>
          <span className="muted">{picked?.name ?? "ZIP или CSV"}</span>
        </div>
        {busy && <p role="status">{report?.ready ? "Добавляем оценки…" : "Проверяем оценки…"}</p>}
        {error && <p className="error" role="alert">{error}</p>}
        {report && (
          <>
            <p className="letterboxd-result" role="status">
              {applied ? `Добавлено оценок · ${report.imported}` : `Готово к импорту · ${report.ready} из ${report.rows}`}
            </p>
            {skippedLabels.some(([key]) => report[key] > 0) && (
              <ul>
                {skippedLabels.filter(([key]) => report[key] > 0).map(([key, label]) => (
                  <li key={key}>{label} · {report[key]}</li>
                ))}
              </ul>
            )}
            {report.examples.length > 0 && (
              <details>
                <summary>Примеры пропущенных фильмов</summary>
                <ul>
                  {report.examples.map(({ name, year, reason }, index) => (
                    <li key={index}>{name} ({year}) · {exampleLabels[reason]}</li>
                  ))}
                </ul>
              </details>
            )}
          </>
        )}
        <div className="actions">
          {!applied && report && report.ready > 0 && (
            <button type="button" className="button accent" disabled={busy} onClick={() => void applyRatings()}>
              Добавить оценки
            </button>
          )}
          <button type="button" className="button" disabled={busy} onClick={close}>{applied ? "Готово" : "Закрыть"}</button>
        </div>
      </div>
    </Modal>
  );
}
