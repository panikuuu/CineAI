export const moods = {
  Лёгкое: ["Комедия", "Семейный", "Музыка"],
  Напряжённое: ["Триллер", "Ужасы", "Криминал"],
  "На подумать": ["Детектив", "Фантастика", "Документальный"],
};
export type Mood = keyof typeof moods;
export const moodOptions = Object.keys(moods) as Mood[];
