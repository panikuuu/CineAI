export type MovieMedia = {
  trailer: string;
  backdrop: string;
  source: string;
  still?: { slot: 1 | 2 | 3; width: number; height: number };
};

const mediaPath = "../../data/movie-media.json";
const load = import.meta.glob("../../data/movie-media.json", { import: "default" })[mediaPath] as
  | (() => Promise<Record<string, MovieMedia>>)
  | undefined;

export async function movieMedia(id: number): Promise<MovieMedia | undefined> {
  const row = (await load?.())?.[id];
  return row && /^[A-Za-z0-9_-]{11}$/.test(row.trailer) ? row : undefined;
}

export function trailerStillUrl(media?: MovieMedia): string | undefined {
  return media?.still
    ? `https://i.ytimg.com/vi/${media.trailer}/maxres${media.still.slot}.jpg`
    : undefined;
}
