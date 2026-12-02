import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, type EveningProfile, type Movie } from "./client";
import { Modal } from "./components";

export type Seat = {
  key: string;
  movies: Movie[];
  profile?: EveningProfile;
  expected?: string;
};

export const newSeat = (): Seat => ({ key: crypto.randomUUID(), movies: [] });
type SavedSeat = { movies: Movie[]; username?: string };
type Lineup = { id: string; name: string; seats: SavedSeat[] };

export function ConnectProfile({ username, expected, connect, close }: {
  username: string | null;
  expected?: string;
  connect: (profile: EveningProfile) => void;
  close: () => void;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const active = useRef(true);
  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);
  async function submit(credentials: { username: string; password: string } | Record<string, never>) {
    setBusy(true);
    setError("");
    try {
      const profile = await api("duo_connect", credentials);
      if (active.current) connect(profile);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    void submit({ username: String(fields.get("username")).trim(), password: String(fields.get("password")) });
  }
  return <Modal title="Подключить профиль зрителя" close={close}>
    <form className="modal-body form" onSubmit={login}>
      {username && <button className="button" type="button" disabled={busy} onClick={() => void submit({})}>Мой профиль · {username}</button>}
      <label>Имя профиля CineAI<input name="username" defaultValue={expected} autoComplete="username" maxLength={60} required /></label>
      <label>Пароль<input name="password" type="password" autoComplete="current-password" required /></label>
      {error && <p className="error" role="alert">{error}</p>}
      <button className="button accent" disabled={busy}>{busy ? "Подключаем…" : "Подключить"}</button>
    </form>
  </Modal>;
}

function readLineups(key: string): Lineup[] {
  try {
    const stored = JSON.parse(localStorage.getItem(key) ?? "[]");
    if (!Array.isArray(stored)) return [];
    return stored.filter(group => typeof group?.id === "string" && typeof group.name === "string"
      && Array.isArray(group.seats) && group.seats.length >= 2 && group.seats.every((s: SavedSeat) =>
        s && (!s.username || typeof s.username === "string") && Array.isArray(s.movies)
        && s.movies.length <= 5 && s.movies.every(m => m && Number.isInteger(m.id) && typeof m.title === "string")));
  } catch { return []; }
}

export function SavedLineups({ username, seats, restore }: {
  username: string | null; seats: Seat[]; restore: (seats: Seat[]) => void;
}) {
  const key = "cineai.evenings.v1." + JSON.stringify(username);
  const [groups, setGroups] = useState(() => readLineups(key));
  const [name, setName] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  function save(e: FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    const group = { id: crypto.randomUUID(), name: name.trim(), seats: seats.map(s => ({
      movies: s.movies, username: s.profile?.username ?? s.expected,
    })) };
    const updated = [...readLineups(key), group];
    try {
      localStorage.setItem(key, JSON.stringify(updated));
      setGroups(updated);
      setSaving(false);
      setNotice(`Состав «${group.name}» сохранён`);
    } catch { setError("Не удалось сохранить состав на устройстве."); }
  }
  return <div className="duo-lineups">
    <button className="subtle" type="button" onClick={() => { setSaving(true); setName(""); setError(""); }}>Сохранить состав</button>
    {groups.length > 0 && <select aria-label="Загрузить сохранённый состав" value="" onChange={e => {
      const group = groups.find(g => g.id === e.target.value);
      if (group) {
        restore(group.seats.map(s => ({ ...newSeat(), movies: s.movies, expected: s.username,
          profile: s.username ? seats.find(active => active.profile?.username === s.username)?.profile : undefined })));
        setNotice(`Загружен состав «${group.name}»`);
      }
    }}>
      <option value="" disabled>Загрузить состав</option>
      {groups.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}
    </select>}
    <small role="status">{notice}</small>
    {saving && <Modal title="Сохранить состав" close={() => setSaving(false)}>
      <form className="modal-body form" onSubmit={save}>
        <label>Название состава<input autoFocus required maxLength={80} value={name} onChange={e => setName(e.target.value)} /></label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="button accent" disabled={!name.trim()}>Сохранить</button>
      </form>
    </Modal>}
  </div>;
}
