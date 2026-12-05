import { useEffect, useRef, useState, type CSSProperties } from "react";
import { ArrowLeft, ArrowUpRight, ChevronDown, Clapperboard, RotateCcw } from "lucide-react";
import { api, type FilmMetadata, type FilmMetric, type Movie } from "./client";
import { axisDifference, comparisonQuestions, metricLevel, quizDecision, storyAxes, type QuizQuestion } from "./compare-story";
import "./compare-story.css";

const sources: Record<FilmMetric["evidence"][number]["source"], string> = {
  genre: "жанр",
  tag: "тег",
  plot_tag: "сюжетная метка MPST",
  overview: "синопсис",
  public_review: "отзывы из открытого набора",
  local_review: "отзывы в CineAI",
};

function Quiz({ movies, questions, open }: {
  movies: [Movie, Movie];
  questions: readonly QuizQuestion[];
  open: (movie: Movie) => void;
}) {
  const [answers, setAnswers] = useState<(number | null)[]>([]);
  const heading = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);
  const index = answers.length;
  const question = questions[index];
  const { winner, reasons } = quizDecision([movies[0].id, movies[1].id], questions, answers);
  const film = movies.find((item) => item.id === winner);
  const answered = answers.some((answer) => answer != null);

  useEffect(() => {
    if (moved.current) heading.current?.focus({ preventScroll: true });
  }, [index]);

  const update = (next: (number | null)[]) => {
    moved.current = true;
    setAnswers(next);
  };

  return (
    <section className="compare-quiz" aria-labelledby="compare-quiz-title">
      <header className="compare-quiz-head">
        <h2 id="compare-quiz-title"><Clapperboard size={17} /> Тест на вечер</h2>
        {questions.length > 0 && <div className="compare-quiz-step" aria-label={question ? `Вопрос ${index + 1} из ${questions.length}` : "Тест завершён"}>
          {questions.map(({ id }, step) => <i key={id} data-done={step <= index} aria-hidden="true" />)}
          <span aria-hidden="true">{Math.min(index + 1, questions.length)} / {questions.length}</span>
        </div>}
      </header>
      {question ? (
        <div className="compare-quiz-body" key={question.id}>
          <h3 ref={heading} tabIndex={-1}>{question.title}</h3>
          <div className="compare-quiz-options">
            {question.options.map((option, choice) => (
              <button type="button" key={option.label} onClick={() => update([...answers, choice])}>{option.label}</button>
            ))}
          </div>
          <div className="compare-quiz-actions">
            <button type="button" className="subtle" onClick={() => update(answers.slice(0, -1))} disabled={!index}>
              <ArrowLeft size={14} /> Назад
            </button>
            <button type="button" className="subtle" onClick={() => update([...answers, null])}>Неважно</button>
          </div>
        </div>
      ) : questions.length > 0 ? (
        <div className="compare-quiz-body compare-quiz-result" key="result">
          <h3 ref={heading} tabIndex={-1}>
            {film ? `На этот вечер — «${film.title}»` : !answered ? "Выбор открыт" : "Оба фильма подходят примерно одинаково"}
          </h3>
          {film ? (
            <ul aria-label="Что перевесило">
              {reasons.map(({ id, label }) => <li key={id}>{label}</li>)}
            </ul>
          ) : (
            <p>{!answered ? "Ответьте на существенные для вас вопросы." : "По вашим ответам ни у одного фильма нет заметного преимущества."}</p>
          )}
          <div className="compare-quiz-actions">
            <button type="button" className="subtle" onClick={() => update([])}><RotateCcw size={14} /> Пройти заново</button>
            {film && <button type="button" className="button accent" onClick={() => open(film)}>О фильме <ArrowUpRight size={15} /></button>}
          </div>
        </div>
      ) : <p className="compare-quiz-note">У этой пары пока мало подтверждённых различий. Можно сравнить фильмы по шкалам ниже.</p>}
    </section>
  );
}

export function CompareStory({ movies, open, version }: {
  movies: [Movie, Movie];
  open: (movie: Movie) => void;
  version: number;
}) {
  const [first, second] = movies;
  const [attempt, retry] = useState(0);
  const [result, setResult] = useState<{ key: string; data?: FilmMetadata[] }>();
  const key = `${first.id}:${second.id}:${version}:${attempt}`;
  useEffect(() => {
    let active = true;
    api("film_metadata", { ids: [first.id, second.id] }).then(
      (data) => { if (active) setResult({ key, data }); },
      () => { if (active) setResult({ key }); },
    );
    return () => { active = false; };
  }, [key, first.id, second.id]);

  const current = result?.key === key ? result : undefined;
  const profiles = [first, second].map((movie) => result?.data?.find((row) => row.id === movie.id));
  const questions = comparisonQuestions(movies, [profiles[0], profiles[1]]);
  const quizKey = JSON.stringify(questions.map(({ id, options }) => [id, ...options.map(({ label }) => label)]));
  return (
    <>
      {result ? <Quiz key={quizKey} movies={movies} questions={questions} open={open} /> : (
        <section className="compare-quiz" aria-label="Тест на вечер" aria-busy="true">
          <p role="status">Подбираем вопросы для этой пары…</p>
        </section>
      )}
      <section className="story-profile" aria-labelledby="story-profile-title" aria-busy={!current}>
        <header>
          <h2 id="story-profile-title">Как устроены фильмы</h2>
          <p>Раскройте шкалу, чтобы увидеть, на чём основан вывод.</p>
        </header>
        {!current ? (
          <p className="muted" role="status">Сопоставляем жанры, сюжеты и отзывы…</p>
        ) : !current.data ? (
          <button type="button" className="subtle" onClick={() => retry((n) => n + 1)}>Повторить загрузку шкал</button>
        ) : (
          <>
            <div className="balance-head">
              {movies.map((movie) => <span key={movie.id}><i />{movie.title}</span>)}
            </div>
            {storyAxes.map(({ id, label }) => {
              const measures = profiles.map((movie) => movie?.metrics[id]);
              const gap = axisDifference(measures[0], measures[1]);
              const marker = 50 + (gap ?? 0) * 46;
              const style = {
                "--marker": `${marker}%`,
                "--left": Math.max(0, 1 - marker / 50),
                "--right": Math.max(0, marker / 50 - 1),
              } as CSSProperties;
              return (
                <details key={id} className="story-metric">
                  <summary data-side={gap && gap > 0 ? "right" : gap && gap < 0 ? "left" : "even"} className="balance-row">
                    <span className="balance-value">{metricLevel(measures[0])}</span>
                    <span className="balance-mid">
                      <span className="balance-label">{label} <ChevronDown size={13} /></span>
                      <span className="balance-track" style={style} aria-hidden="true">
                        <span className="balance-center" />
                        {gap !== null && (
                          <>
                            <span className="balance-fill from-left" />
                            <span className="balance-fill from-right" />
                            <span className="balance-dot" />
                          </>
                        )}
                      </span>
                    </span>
                    <span className="balance-value">{metricLevel(measures[1])}</span>
                  </summary>
                  <div className="story-metric-notes">
                    <p>{gap === null ? "Для наклона шкалы нужны данные по обоим фильмам." : gap === 0 ? "По доступным сведениям заметной разницы нет." : "Наклон учитывает выраженность признаков и надёжность сведений."}</p>
                    <dl>
                      {measures.map((metric, side) => (
                        <div key={movies[side].id}>
                          <dt>{movies[side].title}</dt>
                          <dd>
                            {metric?.evidence.length ? (
                              <ul>{metric.evidence.map((item) => <li key={`${item.source}:${item.label}`}>{item.label} <small>({sources[item.source]})</small></li>)}</ul>
                            ) : "Для этой шкалы мало сведений."}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  </div>
                </details>
              );
            })}
          </>
        )}
      </section>
    </>
  );
}
