import { useEffect, useState } from "react";
import { ArrowUpRight, Check, Clock3, PanelsTopLeft, Play, X } from "lucide-react";
import type { Movie } from "./client";
import { duration, Modal, Poster } from "./components";
import { eveningLimit, type EveningPlan } from "./evening-plan";
import { movieMedia } from "./film-media";
import type { OpenMovie } from "./movie-actions";

export function TonightChoice({ movie, open, change, trailer }: {
  movie: Movie;
  open: () => void;
  change: () => void;
  trailer: () => void;
}) {
  const [withTrailer, setWithTrailer] = useState(false);
  useEffect(() => {
    let live = true;
    void movieMedia(movie.id).then((media) => { if (live) setWithTrailer(!!media); }).catch(() => {});
    return () => { live = false; };
  }, [movie.id]);
  return (
    <section className="today-choice" aria-labelledby="today-choice-title">
      <Poster movie={movie} />
      <div>
        <h2 id="today-choice-title">Сегодня смотрим</h2>
        <p>{movie.title}{movie.runtime ? <span> · {duration(movie.runtime)}</span> : null}</p>
      </div>
      <div className="today-actions">
        {withTrailer && <button type="button" className="button" onClick={trailer}><Play size={14} /> Трейлер</button>}
        <button type="button" className="button" onClick={open}>О фильме <ArrowUpRight size={14} /></button>
        <button type="button" className="subtle" onClick={change}>Заменить</button>
      </div>
    </section>
  );
}

export default function EveningQueue({ plan, close, open, toggle, choose, compare }: {
  plan: EveningPlan;
  close: () => void;
  open: OpenMovie;
  toggle: (movie: Movie) => void;
  choose: (movie: Movie) => void;
  compare: (movies: Movie[]) => void;
}) {
  const [selection, setSelection] = useState<number[]>([]);
  const films = plan.films;
  const selected = films.filter((movie) => selection.includes(movie.id));
  function check(id: number) {
    setSelection((current) => current.includes(id) ? current.filter((key) => key !== id)
      : [...current.filter((key) => films.some((movie) => movie.id === key)), id].slice(-2));
  }
  return (
    <Modal title="На вечер" close={close}>
      <div className="modal-body evening-queue">
        {!films.length ? <p className="muted">Добавьте до {eveningLimit} фильмов кнопкой «На вечер» на карточке или в быстром просмотре.</p> : (
          <>
            <p className="muted">{films.length} из {eveningLimit} · Отметьте два фильма для сравнения.</p>
            <ul>
              {films.map((movie) => (
                <li key={movie.id} data-chosen={movie.id === plan.chosen}>
                  <div className="evening-queue-film">
                    <Poster movie={movie} />
                    <div>
                      <button className="evening-queue-title" type="button" onClick={() => open(movie, films)}>{movie.title}</button>
                      {movie.runtime && <small><Clock3 size={13} />{duration(movie.runtime)}</small>}
                    </div>
                    <button type="button" className="icon-button" aria-label={`Убрать из списка «${movie.title}»`} onClick={() => toggle(movie)}><X size={16} /></button>
                  </div>
                  <div className="evening-queue-actions">
                    <label><input type="checkbox" checked={selection.includes(movie.id)} onChange={() => check(movie.id)} aria-label={`Сравнить «${movie.title}»`} /> Сравнить</label>
                    {movie.id === plan.chosen ? <span><Check size={14} /> Сегодня смотрим</span>
                      : <button type="button" className="button" onClick={() => choose(movie)}>Выбрать на вечер</button>}
                  </div>
                </li>
              ))}
            </ul>
            <button type="button" className="button accent" disabled={selected.length !== 2} onClick={() => compare(selected)}><PanelsTopLeft size={15} /> Сравнить два фильма</button>
          </>
        )}
      </div>
    </Modal>
  );
}
