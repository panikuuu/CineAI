export const criteria = [
  {
    key: "story",
    label: "Сюжет и сценарий",
    description: "Насколько интересно и убедительно написана история. Учитывай логику событий, мотивацию персонажей, диалоги и развитие сюжетных линий. В сериале оцени также, как эти линии развиваются между эпизодами.",
  },
  {
    key: "acting",
    label: "Актёрская игра",
    description: "Насколько убедительны персонажи, их эмоции и взаимодействие. В анимации учитывай озвучку и выразительность исполнения персонажей.",
  },
  {
    key: "direction",
    label: "Режиссура и темп",
    description: "Насколько последовательно произведение управляет твоим вниманием. Учитывай постановку сцен, монтаж, ритм и то, как отдельные эпизоды складываются в целое.",
  },
  {
    key: "visual_sound",
    label: "Визуал и звук",
    description: "Насколько изображение и звук работают на историю. Учитывай операторскую работу, свет, декорации, анимацию или эффекты, музыку и звуковое оформление в пределах выбранного жанра и стиля.",
  },
  {
    key: "atmosphere",
    label: "Атмосфера / вайб",
    description: "Твоё личное впечатление. Насколько легко было погрузиться в мир истории, почувствовать её настроение и сохранить это ощущение после просмотра.",
  },
] as const;

export type RatingCriteria = Record<(typeof criteria)[number]["key"], number>;
export type RatingDraft = Partial<RatingCriteria>;
export type PersonalRating = { total: number; criteria: RatingCriteria | null; score?: number };

export function isCompleteRating(draft: RatingDraft): draft is RatingCriteria {
  return criteria.every(({ key }) => {
    const value = draft[key];
    return value !== undefined && Number.isInteger(value) && value >= 1 && value <= 10;
  });
}

export function ratingTotal(draft: RatingCriteria) {
  return criteria.reduce((sum, { key }) => sum + draft[key], 0) / criteria.length;
}

export function personalScore(total: number) {
  return `${total} / 10`;
}
