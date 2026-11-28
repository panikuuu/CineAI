import { useEffect, useRef, useState, type CSSProperties } from "react";
import { ArrowLeft, ArrowUpRight, ChevronDown, Clapperboard, RotateCcw } from "lucide-react";
import type { Movie } from "./client";
import { compareStory, quizDecision, type Question } from "./compare-story";
import "./compare-story.css";

function Quiz({
  questions,
  movies,
  open,
}: {
  questions: Question[];
  movies: [Movie, Movie];
  open: (movie: Movie) => void;
}) {
  const [answers, setAnswers] = useState<(number | null)[]>([]);
  const heading = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);
  const index = answers.length;
  const question = questions[index];
  const { winner, answered } = quizDecision(questions, answers);
  const film = winner && movies.find((item) => item.id === winner[0]);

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
        <div className="compare-quiz-step" aria-label={question ? `Вопрос ${index + 1} из ${questions.length}` : "Тест завершён"}>
          {questions.map(({ id }, step) => <i key={id} data-done={step <= index} aria-hidden="true" />)}
          <span aria-hidden="true">{Math.min(index + 1, questions.length)} / {questions.length}</span>
        </div>
      </header>
      {question ? (
        <div className="compare-quiz-body" key={question.id}>
          <h3 ref={heading} tabIndex={-1}>{question.title}</h3>
          <div className="compare-quiz-options">
            {question.options.map((option) => (
              <button type="button" key={option.filmId} onClick={() => update([...answers, option.filmId])}>
                <span>{option.label}</span>
              </button>
            ))}
          </div>
          <div className="compare-quiz-actions">
            <button type="button" className="subtle" onClick={() => update(answers.slice(0, -1))} disabled={!index}>
              <ArrowLeft size={14} /> Назад
            </button>
            <button type="button" className="subtle" onClick={() => update([...answers, null])}>Пропустить</button>
          </div>
        </div>
      ) : (
        <div className="compare-quiz-body compare-quiz-result" key="result">
          <h3 ref={heading} tabIndex={-1}>
            {film ? `На этот вечер — «${film.title}»` : answered ? "Оба фильма подходят" : "Нужен хотя бы один ответ"}
          </h3>
          {film && winner ? (
            <ul aria-label="Что перевесило">{winner[1].map((label) => <li key={label}>{label}</li>)}</ul>
          ) : (
            <p>{answered ? "Ваши предпочтения разделились поровну." : "Ответьте на вопрос, который для вас важен."}</p>
          )}
          <div className="compare-quiz-actions">
            <button type="button" className="subtle" onClick={() => update([])}><RotateCcw size={14} /> Пройти заново</button>
            {film && <button type="button" className="button accent" onClick={() => open(film)}>О фильме <ArrowUpRight size={15} /></button>}
          </div>
        </div>
      )}
    </section>
  );
}

export function CompareStory({ movies, open }: { movies: [Movie, Movie]; open: (movie: Movie) => void }) {
  const { axes, questions } = compareStory(...movies);
  return (
    <>
      {questions.length > 0 && <Quiz questions={questions} movies={movies} open={open} />}
      <section className="story-profile" aria-labelledby="story-profile-title">
        <header>
          <h2 id="story-profile-title">Как устроены фильмы</h2>
          <p>Шкалы отражают признаки из жанров и тем каталога. Выберите строку, чтобы увидеть пояснение.</p>
        </header>
        <div className="balance-head">
          {movies.map((movie) => <span key={movie.id}><i />{movie.title}</span>)}
        </div>
        {axes.map(({ id, label, description, left, right }) => {
          const gap = left.length && right.length ? left.length - right.length : 0;
          const marker = 50 - Math.sign(gap) * (14 + Math.min(25, Math.abs(gap) * 8));
          const track = {
            "--marker": `${marker}%`,
            "--left": Math.max(0, 1 - marker / 50),
            "--right": Math.max(0, marker / 50 - 1),
          } as CSSProperties;
          return (
            <details key={id} className="story-metric">
              <summary data-side={gap > 0 ? "left" : gap < 0 ? "right" : "even"} className="balance-row">
                <span className="balance-value">{left[0] || "Мало данных"}</span>
                <span className="balance-mid">
                  <span className="balance-label">{label} <ChevronDown size={13} /></span>
                  <span className="balance-track" style={track} aria-hidden="true">
                    <span className="balance-center" />
                    {left.length > 0 && right.length > 0 && (
                      <>
                        <span className="balance-fill from-left" />
                        <span className="balance-fill from-right" />
                        <span className="balance-dot" />
                      </>
                    )}
                  </span>
                </span>
                <span className="balance-value">{right[0] || "Мало данных"}</span>
              </summary>
              <div className="story-metric-notes">
                <p>{description}</p>
                <dl>
                  {[left, right].map((signals, side) => (
                    <div key={movies[side].id}>
                      <dt>{movies[side].title}</dt>
                      <dd>{signals.length ? signals.join(", ") : "В каталоге мало сведений для этой шкалы."}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            </details>
          );
        })}
      </section>
    </>
  );
}
