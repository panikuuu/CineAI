import type { CinematicFacet, FilmMetadata, FilmMetric, FilmMetricKey, Movie } from "./client";

export const storyAxes = [
  { id: "depth", label: "Глубина сюжета" },
  { id: "action", label: "Действие" },
  { id: "tension", label: "Напряжение" },
  { id: "relationships", label: "Эмоции и отношения" },
] as const;

type Pair<T> = readonly [T, T];
type SupportedMetric = FilmMetric & { score: number };
type QuizMovie = Pick<Movie, "id" | "genres" | "facets"> & Partial<Pick<Movie, "runtime" | "year" | "director" | "cast" | "votes" | "overview" | "tags">>;
type Option = { label: string; advantage: number };
export type QuizQuestion = { id: string; title: string; options: Pair<Option>; weight: number };
const MAX_QUESTIONS = 7;
const MIN_CONTEXT_QUESTIONS = 5;
const CLOSE_MARGIN = 0.035;

// Prefer broad, supported descriptions when distinguishing films by their style.
const facetTopics = {
  story: {
    title: "За каким сюжетом хочется следить?",
    options: {
      philosophy: "История с философскими вопросами",
      morality: "Непростой моральный выбор", social: "История с социальным подтекстом",
      reality: "Мир, в котором трудно отличить реальность от вымысла", psychology: "Психологические мотивы героев",
      mystery: "Тайна и расследование", family: "Отношения внутри семьи", love: "Любовная история",
      friendship: "Дружба и поддержка", coming_of_age: "Взросление и поиск себя", character_drama: "Внутренний мир героя",
      road_story: "Путешествие в дороге", survival_story: "История выживания", heist_story: "Подготовка ограбления",
      real_story: "История с опорой на реальные события", spy_story: "Шпионская история",
      competition_story: "Соревнование", exploration_story: "Экспедиция и открытия", historical_story: "История в контексте эпохи",
    },
  },
  narrative: {
    title: "Как хочется узнавать историю?",
    options: {
      time: "Повествование с нелинейным временем", recollections: "События через воспоминания героев",
      plotlines: "Несколько переплетённых историй", anthology: "Отдельные новеллы в одном фильме",
      found_footage: "Историю через найденные записи", mockumentary: "Псевдодокументальную историю",
      archive: "Историю через архивные кадры и интервью",
    },
  },
  acting: {
    title: "Какая актёрская игра сегодня интереснее?",
    options: {
      ensemble: "Работа актёрского ансамбля", duet: "Камерный актёрский дуэт", improvised_acting: "Импровизация в сценах",
      voice_acting: "Выразительное голосовое исполнение", solo_performance: "Одна центральная роль",
    },
  },
  direction: {
    title: "Какую режиссёрскую подачу выбираете?",
    options: {
      slow_burn: "Постепенное нарастание напряжения", contemplative: "Созерцательный ритм", fast_pace: "Быстрый темп",
      chamber: "Камерную постановку", long_takes: "Длинные планы", choreographed_fights: "Хореографию боевых сцен",
      action_staging: "Акцент на экшене", chase_sequences: "Сцены погонь",
    },
  },
  visual_sound: {
    title: "Что хочется заметить в кадре или услышать?",
    options: {
      monochrome: "Чёрно-белую съёмку", animation_style: "Анимацию", stop_motion: "Покадровую анимацию",
      anime: "Стилистику аниме", music_in_story: "Музыкальные номера", silent_cinema: "Выразительность немого кино",
      notable_music: "Выразительный саундтрек", noir: "Нуарную стилистику", stylized_image: "Стилизованное изображение",
      practical_effects: "Практические спецэффекты", concert: "Концертные выступления",
    },
  },
  atmosphere: {
    title: "В какое настроение хочется погрузиться?",
    options: {
      tense: "В тревожное ожидание", horror_mood: "В атмосферу ужаса", melancholy: "В меланхолию",
      warm: "В тёплое, жизнеутверждающее настроение", humorous: "В лёгкую комедийную атмосферу", dark_humour: "В чёрный юмор",
      surreal: "В сюрреалистический мир", whimsical: "В сказочную атмосферу", nostalgic: "В ностальгию",
      romantic: "В романтическую атмосферу", bleak: "В мрачную атмосферу", holiday: "В праздничную атмосферу", pastoral: "В сельский антураж",
    },
  },
} as const;

// TMDB keywords can mark an individual scene. Ask about the element itself.
const settingLabels: Record<string, string> = {
  journey: "Путешествие через незнакомые места", siege: "Осаду крепости", tournament: "Турнир",
  "space travel": "Космическое путешествие", desert: "Пустынные пейзажи",
  "artificial intelligence": "Искусственный интеллект", robot: "Роботов", dinosaur: "Динозавров",
  "boarding school": "Школу-интернат", "black magic": "Тёмную магию",
  hacker: "Историю хакера", "underground world": "Подземный мир",
  submarine: "Подводную лодку", "treasure hunt": "Поиски сокровищ", "car race": "Автомобильные гонки",
  "police investigation": "Полицейское расследование", "small town": "Жизнь небольшого города",
  prison: "Тюремную среду", "political intrigue": "Политические интриги", newsroom: "Работу редакции",
  "court case": "Судебный процесс", "parallel world": "Параллельный мир", "haunted house": "Дом с привидениями",
  spaceship: "Космический корабль", pirates: "Пиратов", circus: "Цирк", monastery: "Монастырь",
};

const metricTopics: Record<FilmMetricKey, { title: string; options: Pair<string> }> = {
  depth: { title: "Сколько внимания готовы отдать сюжету?", options: ["Хочется следить за простой линией", "Хочется вникать в детали и связи"] },
  action: { title: "Сколько места в истории оставить действию?", options: ["Больше времени на героев и разговоры", "Больше динамичных сцен"] },
  tension: { title: "Насколько острых ощущений хочется?", options: ["Спокойнее, с паузами для отдыха", "Напряжение, которое держит у экрана"] },
  relationships: { title: "К чему сегодня больше тянет?", options: ["К событиям и миру фильма", "К чувствам и отношениям героев"] },
};

const coveredMetric: Record<FilmMetricKey, CinematicFacet["criterion"]> = {
  depth: "story", relationships: "story", action: "direction", tension: "atmosphere",
};

function supported(metric: FilmMetric | undefined): metric is SupportedMetric {
  return metric?.score != null && metric.confidence >= 0.45;
}

function comparable(left?: FilmMetric, right?: FilmMetric): Pair<SupportedMetric> | null {
  return supported(left) && supported(right) ? [left, right] : null;
}

export function metricLevel(metric?: FilmMetric) {
  if (!supported(metric)) return "Мало данных";
  if (metric.score < 0.34) return "Слабо выражено";
  return metric.score < 0.67 ? "Умеренно" : "Сильно выражено";
}

function margin(left: SupportedMetric, right: SupportedMetric) {
  return Math.max(0.07, Math.hypot(left.uncertainty, right.uncertainty) * 0.58);
}

export function axisDifference(left?: FilmMetric, right?: FilmMetric) {
  const pair = comparable(left, right);
  if (!pair) return null;
  const [first, second] = pair;
  const gap = second.score - first.score;
  return Math.abs(gap) > margin(first, second) ? gap : 0;
}

function bestExclusive(facets: CinematicFacet[], other: CinematicFacet[], labels: Record<string, string>) {
  const shared = new Set(other.map(({ key }) => key));
  return facets.filter(({ key, confidence, sources }) =>
    Object.hasOwn(labels, key) && confidence >= 0.6 && !shared.has(key)
    // An isolated plot keyword can describe a single scene rather than the film's style.
    && !(sources?.length === 1 && sources[0] === "plot_tag"))
    .sort((a, b) => b.confidence - a.confidence || a.key.localeCompare(b.key))[0];
}

function categorical(id: string, title: string, left: string, right: string, weight: number): QuizQuestion {
  const leftOption = { label: left, advantage: -0.22 };
  const rightOption = { label: right, advantage: 0.22 };
  // Keep the visible option order stable when the two cards trade places.
  const options = left.localeCompare(right, "ru") < 0 ? [leftOption, rightOption] : [rightOption, leftOption];
  return { id, title, options: [options[0], options[1]], weight };
}

function normalized(label: string) {
  return label.toLocaleLowerCase("ru").replaceAll("ё", "е");
}

function strongestGenre(film: QuizMovie, other: QuizMovie, profile?: FilmMetadata, otherProfile?: FilmMetadata) {
  const names = (movie: QuizMovie, metadata?: FilmMetadata) => [
    ...movie.genres.split("|").map((name) => name.trim()).filter(Boolean),
    ...(metadata?.facets ?? movie.facets ?? []),
  ];
  const otherGenres = new Set(names(other, otherProfile).map(normalized));
  const unique = names(film, profile).filter((label) => !otherGenres.has(normalized(label)));
  return unique.find((label) => !["драма", "приключения"].includes(normalized(label))) ?? unique[0];
}

function creditName(film: QuizMovie, other: QuizMovie, field: "director" | "cast") {
  const names = (movie: QuizMovie) => (movie[field] ?? "").split("|").map((name) => name.trim()).filter(Boolean);
  const aliases = (name: string) => name.replace(/\s*\)$/, "").split(/\s*\(\s*/).map(normalized);
  const otherNames = new Set(names(other).flatMap(aliases));
  const name = names(film).slice(0, 5).find((credit) => aliases(credit).every((alias) => !otherNames.has(alias)));
  return name?.replace(/\s+\([^()]+\)$/, "");
}

function openingLine(overview?: string) {
  const firstLine = overview?.trim().split(/(?:[.!?](?=\s+|$)|[\r\n]+)/u, 1)[0].replace(/\s+/gu, " ");
  if (!firstLine || firstLine.length < 24) return;
  const excerpt = firstLine.length <= 116 ? firstLine : firstLine.slice(0, 116).replace(/\s+\S*$/u, "") + "…";
  if (/(?:в финале|в конце фильма|оказывается убийц|погибает|умр[её]т|убивает|the killer is|in the end|ending reveals|is killed)/iu.test(excerpt)) return;
  return excerpt;
}

function settingContrast(left: QuizMovie, right: QuizMovie) {
  const keys = (movie: QuizMovie) => (movie.tags ?? "").split("|").map((key) => normalized(key.trim()));
  const a = keys(left);
  const b = keys(right);
  const distinct = (filmKeys: string[], otherKeys: string[]) =>
    filmKeys.find((key) => Object.hasOwn(settingLabels, key) && !otherKeys.includes(key));
  const start = distinct(a, b);
  const end = distinct(b, a);
  if (start && end) {
    return categorical("setting", "Какую деталь истории хочется увидеть?", settingLabels[start], settingLabels[end], 0.53);
  }
}

function durationLabel(minutes: number) {
  const hours = Math.floor(minutes / 60);
  const remainder = minutes % 60;
  return hours && remainder ? `${hours} ч ${remainder} мин` : hours ? `${hours} ч` : `${remainder} мин`;
}

function factualQuestions(left: QuizMovie, right: QuizMovie, sparse: boolean) {
  const questions: QuizQuestion[] = [];
  const { runtime: leftTime, year: leftYear, votes: leftVotes } = left;
  const { runtime: rightTime, year: rightYear, votes: rightVotes } = right;
  if (leftTime && rightTime && leftTime > 0 && rightTime > 0 && Math.abs(leftTime - rightTime) >= (sparse ? 7 : 10)) {
    questions.push(categorical("runtime", "Сколько времени хочется провести за фильмом?", durationLabel(leftTime), durationLabel(rightTime), 0.75));
  }
  if (leftYear && rightYear && leftYear > 0 && rightYear > 0 && Math.abs(leftYear - rightYear) >= 8) {
    questions.push(categorical("year", "К кино какого времени больше тянет?", `Фильм ${leftYear} года`, `Фильм ${rightYear} года`, 0.55));
  }
  if (leftVotes && rightVotes && Math.min(leftVotes, rightVotes) >= 100 && Math.max(leftVotes, rightVotes) >= 3 * Math.min(leftVotes, rightVotes)) {
    const popular = "К фильму с большим числом зрительских голосов";
    const niche = "К фильму, который оценило меньше зрителей";
    const [a, b] = leftVotes > rightVotes ? [popular, niche] : [niche, popular];
    questions.push(categorical("audience", "К какому выбору больше тянет сегодня?", a, b, 0.40));
  }
  return questions;
}

export function comparisonQuestions(movies: Pair<QuizMovie>, profiles: Pair<FilmMetadata | undefined>) {
  const [first, second] = profiles;
  const [left, right] = movies;
  const questions: QuizQuestion[] = [];
  for (const criterion of Object.keys(facetTopics) as (keyof typeof facetTopics)[]) {
    const { title, options } = facetTopics[criterion];
    const labels: Record<string, string> = options;
    const a = first?.cinematic_facets ?? [];
    const b = second?.cinematic_facets ?? [];
    const start = bestExclusive(a, b, labels);
    const end = bestExclusive(b, a, labels);
    if (start && end) {
      questions.push(categorical(criterion, title, labels[start.key], labels[end.key], Math.min(start.confidence, end.confidence)));
    }
  }
  questions.sort((a, b) => b.weight - a.weight);
  const topics = new Set(questions.map(({ id }) => id));
  const differences: QuizQuestion[] = [];
  for (const { id } of storyAxes) {
    if (topics.has(coveredMetric[id]) || (id === "depth" && topics.has("narrative"))) continue;
    const pair = comparable(first?.metrics[id], second?.metrics[id]);
    if (!pair) continue;
    const [a, b] = pair;
    const gap = b.score - a.score;
    const strength = Math.sign(gap) * Math.max(0, Math.abs(gap) - margin(a, b));
    if (Math.abs(strength) <= CLOSE_MARGIN) continue;
    const { title, options } = metricTopics[id];
    differences.push({ id, title, options: [{ label: options[0], advantage: -strength }, { label: options[1], advantage: strength }],
      weight: Math.min(a.confidence, b.confidence) });
  }
  differences.sort((a, b) => Math.abs(b.options[0].advantage) - Math.abs(a.options[0].advantage));
  if (questions.length < MIN_CONTEXT_QUESTIONS) {
    const a = strongestGenre(left, right, first, second);
    const b = strongestGenre(right, left, second, first);
    if (a && b) questions.push(categorical("genre", "Какой жанр или тема больше интересует?", a, b, 0.6));
  }
  questions.push(...differences);
  if (!topics.has("story") && questions.length < MIN_CONTEXT_QUESTIONS) {
    const a = openingLine(left.overview);
    const b = openingLine(right.overview);
    if (a && b && normalized(a) !== normalized(b)) questions.push(categorical("premise", "Какая завязка больше заинтересовала?", a, b, 0.65));
    const setting = settingContrast(left, right);
    if (setting) questions.push(setting);
  }
  questions.push(...factualQuestions(left, right, questions.length < MIN_CONTEXT_QUESTIONS));
  for (const [field, title] of [
    ["director", "Чья режиссура интереснее сегодня?"],
    ["cast", "Кого сегодня хочется увидеть в кадре?"],
  ] as const) {
    if (questions.length >= MIN_CONTEXT_QUESTIONS) break;
    const a = creditName(left, right, field);
    const b = creditName(right, left, field);
    if (a && b) questions.push(categorical(field, title, a, b, 0.45));
  }
  return questions.slice(0, MAX_QUESTIONS);
}

export function quizDecision(ids: Pair<number>, questions: readonly QuizQuestion[], answers: (number | null)[]) {
  let total = 0;
  let weight = 0;
  const reasons = [];
  for (const [index, question] of questions.entries()) {
    const answer = answers[index];
    const option = answer == null ? undefined : question.options[answer];
    if (!option) continue;
    weight += question.weight;
    const difference = option.advantage * question.weight;
    total += difference;
    reasons.push({ id: question.id, label: option.label, difference });
  }
  const advantage = weight ? total / weight : 0;
  const winner = advantage > CLOSE_MARGIN ? ids[1] : advantage < -CLOSE_MARGIN ? ids[0] : undefined;
  const rankedReasons = reasons.sort((a, b) => Math.abs(b.difference) - Math.abs(a.difference));
  const left = rankedReasons.find((reason) => reason.difference < 0);
  const right = rankedReasons.find((reason) => reason.difference > 0);
  return {
    winner,
    compared: reasons.length,
    priorities: winner === undefined && left && right ? [left, right] as const : undefined,
    reasons: winner === undefined ? [] : rankedReasons.filter((reason) => Math.sign(reason.difference) === Math.sign(advantage)).slice(0, 3),
  };
}
