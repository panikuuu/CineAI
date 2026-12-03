import { createContext } from "react";
import type { Movie } from "./client";

export type OpenMovie = (
  movie: Movie,
  list?: readonly Movie[],
  origin?: HTMLElement,
  reasons?: ReadonlyMap<number, string>,
) => void;

export const MovieActions = createContext<{
  previewId: number | undefined;
  tonightIds: ReadonlySet<number>;
  toggleTonight: (movie: Movie) => void;
} | null>(null);
