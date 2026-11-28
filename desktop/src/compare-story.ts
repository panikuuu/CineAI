import type { Movie } from "./client";

type Signal = readonly [label: string, ...tags: string[]];

const themes: Signal[] = [
  ["Семейные отношения", "family relationships", "parent child relationship", "father daughter relationship", "mother son relationship", "single father", "single mother", "семья"],
  ["Дружба", "friendship", "school friend", "buddy", "дружба"],
  ["Любовь и отношения", "romance", "falling in love", "love story", "unrequited love", "любовь"],
  ["Искупление", "redemption", "second chance", "искупление"],
  ["Память и личность", "memory", "memory loss", "amnesia", "identity crisis", "память"],
  ["Поиски смысла", "philosophy", "existentialism", "meaning of life", "философия"],
  ["Выживание", "survival", "survivalist", "выживание"],
  ["Власть и общество", "social commentary", "politics", "social class", "dystopia", "политика"],
  ["Взросление", "coming of age", "adolescence", "взросление"],
  ["Утрата и её переживание", "grief", "loss of loved one", "bereavement", "утрата"],
  ["Выбор и его последствия", "moral dilemma", "self sacrifice", "revenge", "moral ambiguity"],
  ["Поиски правды", "investigation", "truth", "conspiracy", "детектив"],
];

const worlds: Signal[] = [
  ["Космос", "space", "nasa", "space travel", "spacecraft", "astronaut", "космос"],
  ["Магический мир", "magic", "wizarding world", "sword and sorcery", "fantasy world", "магия"],
  ["Сны и виртуальные миры", "dream world", "virtual reality", "simulated reality", "subconscious"],
  ["Будущее и технологии", "future", "cyberpunk", "artificial intelligence (a.i.)", "robot", "будущее"],
  ["Преступный мир", "organized crime", "crime boss", "drug dealer", "mafia", "heist", "мафия"],
  ["Война и её эпоха", "world war ii", "vietnam war", "world war i", "war", "military", "война"],
  ["Школа и учёба", "school", "high school", "boarding school", "college", "школа"],
  ["Мифы и фольклор", "mythology", "japanese mythology", "greek mythology", "fairy tale", "мифология"],
  ["Мир спорта", "sports", "boxing", "football (soccer)", "college american football", "спорт"],
];

const metrics = [
  {
    id: "depth", label: "Глубина сюжета",
    description: "Как много признаков сложной структуры или выраженных тем есть у сюжета.",
    prompt: "Какая подача истории интереснее?",
    signals: [
      ["Нелинейное время", "nonlinear timeline", "time warp", "time paradox", "time manipulation", "time travel"],
      ["Несколько сюжетных линий", "multiple storylines", "ensemble cast", "parallel stories"],
      ["Неоднозначная реальность", "dream world", "unreliable narrator", "subconscious", "multiple realities"],
      ["Философские темы", "philosophy", "existentialism", "allegory", "meaning of life"],
      ["Этический конфликт", "moral dilemma", "moral ambiguity", "ethical dilemma"],
      ["Социальный подтекст", "social commentary", "social satire", "class struggle"],
    ],
  },
  {
    id: "action", label: "Действие",
    description: "Насколько в метаданных заметны погони, сражения и другие признаки активного действия.",
    prompt: "Какое действие хочется увидеть?",
    signals: [
      ["Экшен", "боевик", "action"],
      ["Погони и гонки", "chase", "car chase", "race against time", "car race"],
      ["Сражения", "battle", "martial arts", "fight", "sword fight", "shootout"],
      ["Опасная миссия", "mission", "rescue mission", "heist", "escape"],
    ],
  },
  {
    id: "tension", label: "Напряжение",
    description: "Какие жанры и темы указывают на тревожную, загадочную или напряжённую атмосферу.",
    prompt: "Какая атмосфера сейчас ближе?",
    signals: [
      ["Триллер", "триллер", "thriller", "suspense"],
      ["Ужасы и тревога", "ужасы", "horror", "dread", "paranoia", "psychological horror"],
      ["Тайна и расследование", "детектив", "mystery", "investigation", "conspiracy"],
      ["Угроза и выживание", "hostage", "survival", "kidnapping", "serial killer"],
    ],
  },
  {
    id: "relationships", label: "Эмоции и отношения",
    description: "Насколько заметны личные связи и переживания в темах фильма.",
    prompt: "За какими отношениями хочется наблюдать?",
    signals: [themes[0], themes[1], themes[2], themes[8], themes[9]],
  },
] satisfies { id: string; label: string; description: string; prompt: string; signals: Signal[] }[];

type Option = { filmId: number; label: string };
export type Question = { id: string; title: string; options: [Option, Option] };

function terms(text: string | null) {
  return [...new Set((text ?? "").split("|").map((term) => term.trim()).filter(Boolean))];
}

function labels(values: Set<string>, signals: Signal[]) {
  return signals.filter(([, ...keys]) => keys.some((key) => values.has(key))).map(([label]) => label);
}

function distinct(left: string[], right: string[]) {
  return left.find((item) => !right.includes(item));
}

export function compareStory(left: Movie, right: Movie) {
  const vocabulary = (movie: Movie) => new Set(terms(`${movie.tags ?? ""}|${movie.genres ?? ""}`.toLowerCase()));
  const leftTerms = vocabulary(left);
  const rightTerms = vocabulary(right);
  const axes = metrics.map((metric) => ({
    ...metric,
    left: labels(leftTerms, metric.signals),
    right: labels(rightTerms, metric.signals),
  }));
  const questions: Question[] = [];
  const add = (id: string, title: string, a: string[], b: string[]) => {
    const first = distinct(a, b);
    const second = distinct(b, a);
    if (first && second && !questions.some((q) =>
      q.options.some((option) => option.label === first || option.label === second),
    )) {
      questions.push({ id, title, options: [{ filmId: left.id, label: first }, { filmId: right.id, label: second }] });
    }
  };
  add("theme", "Какая тема интереснее сегодня?", labels(leftTerms, themes), labels(rightTerms, themes));
  add("world", "В какой мир хочется погрузиться?", labels(leftTerms, worlds), labels(rightTerms, worlds));
  for (const axis of axes) add(axis.id, axis.prompt, axis.left, axis.right);
  add("genre", "Какой жанр больше подходит на вечер?", terms(left.genres), terms(right.genres));
  if (questions.length < 2) {
    add("director", "Чью работу хочется посмотреть?", terms(left.director), terms(right.director));
    add("cast", "Кого хочется увидеть в кадре?", terms(left.cast), terms(right.cast));
  }
  if (!questions.length) add("title", "Какая история интересует вас больше?",
    [`${left.title}${left.year ? ` (${left.year})` : ""}`],
    [`${right.title}${right.year ? ` (${right.year})` : ""}`]);
  return { axes, questions: questions.slice(0, 4) };
}

export function quizDecision(questions: Question[], answers: (number | null)[]) {
  const votes = new Map<number, string[]>();
  questions.forEach((question, index) => {
    const option = question.options.find((item) => item.filmId === answers[index]);
    if (option) votes.set(option.filmId, [...(votes.get(option.filmId) ?? []), option.label]);
  });
  const [lead, other] = [...votes].sort((a, b) => b[1].length - a[1].length);
  return { winner: lead && lead[1].length > (other?.[1].length ?? 0) ? lead : undefined, answered: votes.size > 0 };
}
