import type { FilmMetadata, FilmMetric, FilmMetricKey } from "./client";

export const questions = [
  {
    id: "depth",
    label: "Глубина сюжета",
    title: "Какую историю хочется смотреть?",
    options: [
      { label: "Прямую и понятную", target: 0.2 },
      { label: "С вопросами для размышления", target: 0.55 },
      { label: "Такую, которую хочется разбирать", target: 0.9 },
    ],
  },
  {
    id: "action",
    label: "Действие",
    title: "Сколько действия хочется сегодня?",
    options: [
      { label: "Спокойный темп", target: 0.15 },
      { label: "Движение с паузами", target: 0.55 },
      { label: "Побольше экшена", target: 0.9 },
    ],
  },
  {
    id: "tension",
    label: "Напряжение",
    title: "Насколько напряжённым может быть фильм?",
    options: [
      { label: "Хочу расслабиться", target: 0.15 },
      { label: "Немного интриги", target: 0.55 },
      { label: "Пусть держит в напряжении", target: 0.9 },
    ],
  },
  {
    id: "relationships",
    label: "Эмоции и отношения",
    title: "Что должно быть в центре истории?",
    options: [
      { label: "События и мир фильма", target: 0.2 },
      { label: "И герои, и события", target: 0.55 },
      { label: "Переживания и отношения героев", target: 0.9 },
    ],
  },
] as const;

type SupportedMetric = FilmMetric & { score: number };

function supported(metric: FilmMetric | undefined): metric is SupportedMetric {
  return metric?.score != null && metric.confidence >= 0.45;
}

export function comparable(left?: FilmMetric, right?: FilmMetric): [SupportedMetric, SupportedMetric] | null {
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

export function quizDecision(left: FilmMetadata | undefined, right: FilmMetadata | undefined, answers: (number | null)[]) {
  let total = 0;
  let weight = 0;
  let compared = 0;
  const reasons: { axis: FilmMetricKey; label: string; difference: number }[] = [];
  for (const [index, question] of questions.entries()) {
    const answer = answers[index];
    if (answer == null) continue;
    const choice = question.options[answer];
    const pair = comparable(left?.metrics[question.id], right?.metrics[question.id]);
    if (!choice || !pair) continue;
    compared++;
    const [first, second] = pair;
    const distance = Math.abs(first.score - choice.target) - Math.abs(second.score - choice.target);
    const proof = Math.min(first.confidence, second.confidence);
    const difference = Math.sign(distance) * Math.max(0, Math.abs(distance) - margin(first, second));
    weight += proof;
    total += difference * proof;
    if (difference) reasons.push({ axis: question.id, label: choice.label, difference });
  }
  const advantage = weight ? total / weight : 0;
  const winner = advantage > 0.035 ? right : advantage < -0.035 ? left : undefined;
  return {
    winner: winner?.id,
    compared,
    reasons: winner
      ? reasons.filter((reason) => Math.sign(reason.difference) === Math.sign(advantage))
        .sort((a, b) => Math.abs(b.difference) - Math.abs(a.difference)).slice(0, 3)
      : [],
  };
}
