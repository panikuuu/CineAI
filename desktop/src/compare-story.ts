import type { CinematicFacet, FilmMetadata, FilmMetric, FilmMetricKey, Movie } from "./client";

export const storyAxes = [
  { id: "depth", label: "Глубина сюжета" },
  { id: "action", label: "Действие" },
  { id: "tension", label: "Напряжение" },
  { id: "relationships", label: "Эмоции и отношения" },
] as const;

type Pair<T> = readonly [T, T];
type SupportedMetric = FilmMetric & { score: number };
type QuizMovie = Pick<Movie, "id" | "genres" | "facets">;
type Option = { label: string; advantage: number };
export type QuizQuestion = { id: string; title: string; options: Pair<Option>; weight: number };

// Published descriptions are deliberately broad. Credits and cues about plot turns
// can help other screens, but this quiz keeps both answers anonymous and spoiler-free.
const facetTopics = {
  story: {
    title: "За каким сюжетом хочется следить?",
    options: {
      time: "История с нелинейным временем", recollections: "События, которые раскрываются через воспоминания",
      plotlines: "Несколько переплетённых историй", philosophy: "История с философскими вопросами",
      morality: "Непростой моральный выбор", social: "История с социальным подтекстом",
      reality: "Мир, в котором трудно отличить реальность от вымысла", psychology: "Психологические мотивы героев",
      mystery: "Тайна и расследование", family: "Отношения внутри семьи", love: "Любовная история",
      friendship: "Дружба и поддержка", coming_of_age: "Взросление и поиск себя", character_drama: "Внутренний мир героя",
      road_story: "Путешествие в дороге", survival_story: "История выживания", heist_story: "Подготовка ограбления",
      real_story: "История с опорой на реальные события", spy_story: "Шпионская история",
      competition_story: "Соревнование", exploration_story: "Экспедиция и открытия", historical_story: "История в контексте эпохи",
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
      chamber: "Камерную постановку", long_takes: "Длинные планы", found_footage: "Историю через найденные записи",
      mockumentary: "Псевдодокументальную подачу", choreographed_fights: "Хореографию боевых сцен",
      action_staging: "Акцент на экшене", chase_sequences: "Сцены погонь", anthology: "Историю из нескольких новелл",
      archive: "Архивные кадры и интервью",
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
} as const satisfies Record<CinematicFacet["criterion"], { title: string; options: Record<string, string> }>;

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

function strongestGenre(film: QuizMovie, other: QuizMovie, profile?: FilmMetadata, otherProfile?: FilmMetadata) {
  const names = (movie: QuizMovie, metadata?: FilmMetadata) => [
    ...movie.genres.split("|").map((name) => name.trim()).filter(Boolean),
    ...(metadata?.facets ?? movie.facets ?? []),
  ];
  const normalize = (label: string) => label.toLocaleLowerCase("ru").replaceAll("ё", "е");
  const otherGenres = new Set(names(other, otherProfile).map(normalize));
  const unique = names(film, profile).filter((label) => !otherGenres.has(normalize(label)));
  return unique.find((label) => !["драма", "приключения"].includes(normalize(label))) ?? unique[0];
}

export function comparisonQuestions(movies: Pair<QuizMovie>, profiles: Pair<FilmMetadata | undefined>) {
  const [first, second] = profiles;
  const [left, right] = movies;
  const questions: QuizQuestion[] = [];
  for (const criterion of Object.keys(facetTopics) as (keyof typeof facetTopics)[]) {
    const { title, options } = facetTopics[criterion];
    const labels: Record<string, string> = options;
    const a = first?.cinematic_facets?.filter((item) => item.criterion === criterion) ?? [];
    const b = second?.cinematic_facets?.filter((item) => item.criterion === criterion) ?? [];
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
    if (topics.has(coveredMetric[id])) continue;
    const pair = comparable(first?.metrics[id], second?.metrics[id]);
    if (!pair) continue;
    const [a, b] = pair;
    const gap = b.score - a.score;
    const strength = Math.sign(gap) * Math.max(0, Math.abs(gap) - margin(a, b));
    if (Math.abs(strength) <= 0.035) continue;
    const { title, options } = metricTopics[id];
    differences.push({ id, title, options: [{ label: options[0], advantage: -strength }, { label: options[1], advantage: strength }],
      weight: Math.min(a.confidence, b.confidence) });
  }
  differences.sort((a, b) => Math.abs(b.options[0].advantage) - Math.abs(a.options[0].advantage));
  if (questions.length < 2 && !topics.has("story") && !topics.has("atmosphere")) {
    const a = strongestGenre(left, right, first, second);
    const b = strongestGenre(right, left, second, first);
    if (a && b) questions.push(categorical("genre", "Какой жанр выбираете на сегодня?", a, b, 0.6));
  }
  return [...questions, ...differences].slice(0, 4);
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
  const winner = advantage > 0.035 ? ids[1] : advantage < -0.035 ? ids[0] : undefined;
  return {
    winner,
    compared: reasons.length,
    reasons: winner === undefined ? [] : reasons.filter((reason) => Math.sign(reason.difference) === Math.sign(advantage))
      .sort((a, b) => Math.abs(b.difference) - Math.abs(a.difference)).slice(0, 3),
  };
}
