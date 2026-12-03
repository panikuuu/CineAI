import type { Movie } from "./client";

export const eveningLimit = 3;
export type EveningPlan = { day: string; films: Movie[]; chosen: number | null };
export type EveningChange =
  | { type: "toggle"; movie: Movie }
  | { type: "choose"; id: number | null }
  | { type: "chooseNew"; movie: Movie; replaceId?: number };

export function localDay(date = new Date()) {
  return `${date.getFullYear()}-${date.getMonth() + 1}-${date.getDate()}`;
}

export function emptyEvening(day: string): EveningPlan {
  return { day, films: [], chosen: null };
}

export function readEvening(value: string | null, day: string): EveningPlan {
  try {
    const parsed = value && JSON.parse(value);
    if (parsed?.day === day && Array.isArray(parsed.films)) {
      const films: Movie[] = [];
      for (const movie of parsed.films) {
        if (films.length === eveningLimit) break;
        if (Number.isInteger(movie?.id) && typeof movie?.title === "string" && !films.some((item) => item.id === movie.id)) films.push(movie);
      }
      return { day, films, chosen: films.some((movie) => movie.id === parsed.chosen) ? parsed.chosen : null };
    }
  } catch {
    return emptyEvening(day);
  }
  return emptyEvening(day);
}

export function changeEvening(plan: EveningPlan, action: EveningChange): EveningPlan {
  if (action.type === "choose") {
    if (action.id === null || plan.films.some((movie) => movie.id === action.id)) return { ...plan, chosen: action.id };
    return plan;
  }
  if (action.type === "chooseNew") {
    if (plan.films.some((movie) => movie.id === action.movie.id)) return { ...plan, chosen: action.movie.id };
    const films = plan.films.filter((movie) => movie.id !== action.replaceId);
    if (films.length === eveningLimit) return plan;
    return { ...plan, films: [...films, action.movie], chosen: action.movie.id };
  }
  const { movie } = action;
  if (plan.films.some((item) => item.id === movie.id)) {
    return { ...plan, films: plan.films.filter((item) => item.id !== movie.id), chosen: plan.chosen === movie.id ? null : plan.chosen };
  }
  return plan.films.length === eveningLimit ? plan : { ...plan, films: [...plan.films, movie] };
}
