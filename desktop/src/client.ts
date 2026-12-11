import { invoke } from "@tauri-apps/api/core";
import type { PersonalRating, RatingCriteria } from "./ratings";

export interface Movie {
  id: number;
  title: string;
  original_title: string;
  year: number | null;
  genres: string;
  facets?: string[];
  director: string;
  cast: string;
  overview: string;
  tags: string;
  rating: number;
  votes: number;
  runtime: number | null;
  poster_url: string;
  backdrop_url: string;
}

export interface UserState {
  username: string | null;
  needs_onboarding: boolean;
  watch_ids: number[];
  favorite_ids: number[];
  ratings: Record<string, number>;
  rating_details: Partial<Record<string, PersonalRating>>;
  seen_ids: number[];
  less_ids: number[];
}

export type Home = {
  featured: Movie[];
  best: Movie[];
  recent: Movie[];
  collections: Record<string, Movie[]>;
};
export type CatalogQuery = {
  q?: string;
  genre?: string[];
  year_from?: string | number;
  year_to?: string | number;
  min_rating?: string | number;
  page?: number;
};
export type Catalog = {
  movies: Movie[];
  genres: string[];
  page: number;
  pages: number;
  total: number;
};
export type EveningRequest = { query: string; answer?: string };
export type EveningResponse = { films: [Movie, string][]; interpreted: string } & (
  | { status: "results" }
  | { status: "clarification"; clarification: { question: string; options: { label: string; value: string }[] } }
  | { status: "no_matches"; suggestion: string }
);
export type Franchise = { title: string; films: Movie[]; story_order: number[] };
export type Detail = { movie: Movie; similar_movies: Movie[]; franchise: Franchise | null; next_to_watch: SeriesEntry[] };
export type Recommendations = {
  for_you: [Movie, string][];
  anchors: [Movie, Movie[]][];
  series: SeriesEntry[];
  anchor_series: [Movie, SeriesEntry[]][];
  moods: string[];
  best: Movie[];
  discovery: SeriesEntry[];
};
export type FilmReviews = {
  mine: LocalReview | null;
  local: LocalReview[];
  external: { title: string; title_ru: string; rating: number }[];
  source_url: string | null;
  russian_excerpts: { id: string; text: string; rating: number | null }[];
  tmdb_url: string;
};
export type TMDBReviewFeed =
  | {
      status: "ready";
      language: "ru-RU" | "en-US";
      total: number;
      reviews: { id: string; author: string; text: string; rating: number | null; url: string | null }[];
    }
  | { status: "empty" | "missing_key" | "auth_error" | "not_found" | "network_error" | "unavailable" };
type LocalReview = {
  author: string;
  text: string;
  rating: number | null;
  personal_score: number | null;
  spoiler: boolean;
};
export type SeriesEntry = {
  movie: Movie;
  reason: string;
  series: { id: string; title: string; films: Movie[] } | null;
};

export type Profile = {
  watchlist: Movie[];
  favorites: Movie[];
  seen: Movie[];
  history: [Movie, number][];
  recommendation_audience?: { source: string; viewers: number; ratings: number };
  stats: { count: number; average: number; personal_average: number; genres: string[] };
};

type Credentials = { username: string; password: string };
type Selection = { id: number };
export type FeedbackKind = "seen" | "less" | "more";
export type Affinity = { id: number; fit: number; anchor: string | null };
export type FilmMetricKey = "depth" | "action" | "tension" | "relationships";
export type FilmMetric = {
  score: number | null;
  confidence: number;
  uncertainty: number;
  evidence: { label: string; source: "genre" | "tag" | "plot_tag" | "overview" | "public_review" | "local_review" }[];
};
export type CinematicFacet = {
  key: string;
  label: string;
  criterion: "story" | "acting" | "direction" | "visual_sound" | "atmosphere";
  confidence: number;
  sources?: string[];
};
export type FilmMetadata = {
  id: number;
  facets: string[];
  metrics: Record<FilmMetricKey, FilmMetric>;
  cinematic_facets?: CinematicFacet[];
};
export type DuoMatch = { movie: Movie; reason_a: string; reason_b: string };
export type GroupMatch = { movie: Movie; reasons: string[] };
export type EveningProfile = { username: string; token: string; favourites: Movie[] };
export type WatchedMode = "all" | "any" | "off";
export type LetterboxdReport = {
  rows: number;
  ready: number;
  imported: number;
  existing: number;
  missing: number;
  ambiguous: number;
  duplicates: number;
  conflicts: number;
  invalid: number;
  examples: { name: string; year: number; reason: "missing" | "ambiguous" | "conflict" }[];
};
type Swipes = { likes: number[]; dislikes: number[] };
type Rpc = {
  bootstrap: [undefined, { user: UserState; home: Home }];
  catalog: [CatalogQuery, Catalog];
  detail: [Selection, Detail];
  record_view: [Selection, null];
  record_interest: [{ kind: "trailer"; value: number } | { kind: "search"; value: string }, null];
  recommendations: [{ mood?: string; rotation?: number }, Recommendations];
  onboarding_movies: [undefined, Movie[]];
  onboard: [{ ids: number[] }, UserState];
  login: [Credentials, UserState];
  register: [Credentials, UserState];
  logout: [undefined, UserState];
  letterboxd_import: [{ data: string; apply?: boolean }, { report: LetterboxdReport; user?: UserState }];
  rate: [Selection & (
    { score: number; criteria?: never; mode?: "impression" } |
    { criteria: RatingCriteria; score?: never; mode?: "breakdown" }
  ), UserState];
  toggle_watch: [Selection, UserState];
  toggle_favorite: [Selection, UserState];
  tonight: [{ mood: string; minutes: number }, [Movie, string][]];
  evening_query: [EveningRequest, EveningResponse];
  film_reviews: [Selection, FilmReviews];
  tmdb_reviews: [Selection, TMDBReviewFeed];
  save_review: [
    Selection & { body: string; criteria?: RatingCriteria; spoiler: boolean },
    { reviews: FilmReviews; user: UserState },
  ];
  delete_review: [Selection, { reviews: FilmReviews; user: UserState }];
  profile: [undefined, Profile];
  feedback: [Selection & { kind: FeedbackKind; active?: boolean }, UserState];
  onboarding_next: [Swipes & { passed: number[] }, Movie | null];
  onboard_swipes: [Swipes, UserState];
  duo: [
    { likes_a: number[]; likes_b: number[]; max_runtime?: number; avoid_genres?: string[] },
    DuoMatch[],
  ];
  duo_connect: [Credentials | { token: string } | Record<string, never>, EveningProfile];
  duo_group: [{ viewers: { token: string | null; likes: number[] }[]; max_runtime: number; watched: WatchedMode; avoid_genres?: string[] }, GroupMatch[]];
  duo_choose: [{ tokens: (string | null)[]; movie_id: number }, number[]];
  duo_vote: [{ tokens: (string | null)[]; voter: number; movie_id: number; value: number }, null];
  compare_fit: [{ ids: number[] }, Affinity[]];
  film_metadata: [{ ids: number[] }, FilmMetadata[]];
};

export function api<K extends keyof Rpc>(
  method: K,
  ...args: undefined extends Rpc[K][0]
    ? [params?: Rpc[K][0]]
    : [params: Rpc[K][0]]
): Promise<Rpc[K][1]> {
  return invoke("rpc", { method, params: args[0] ?? {} });
}

const posters = import.meta.glob("../../data/posters/*.jpg", {
  eager: true,
  query: "?url",
  import: "default",
});
const backdrops = import.meta.glob("../../data/backdrops/*.jpg", {
  eager: true,
  query: "?url",
  import: "default",
});

export function artwork(
  movie: Movie,
  kind: "poster" | "backdrop" = "poster",
): string {
  const fallback = kind === "poster" ? movie.poster_url : movie.backdrop_url;
  const folder = kind === "poster" ? "posters" : "backdrops";
  const local = (kind === "poster" ? posters : backdrops)[
    `../../data/${folder}/${movie.id}.jpg`
  ];
  return typeof local === "string" ? local : fallback;
}
