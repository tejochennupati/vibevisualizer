import type { MovieItem } from "../types/cinema";

const NOVELTY_TITLE_PATTERN =
  /\b(minions|despicable me|toy story|moana|coyote vs\.? acme|thundermans|jackass|megamind|smurfs|paw patrol|spongebob|peppa|cocomelon|skibidi|emoji movie|trolls|boss baby)\b/i;

const FAMILY_GENRE_PATTERN = /\b(animation|family|kids|tv movie)\b/i;

const EXPLICIT_LIGHTHEARTED_QUERY_PATTERN =
  /\b(animation|animated|cartoon|kids|family|pixar|disney|comedy|slapstick|minions|toy story|moana)\b/i;

const CURATED_AESTHETIC_KEYWORDS =
  /\b(noir|neon|thriller|mystery|psychological|dystopian|cyberpunk|memory|dream|space|time|revenge|crime|conspiracy|existential|shadow|fate|haunting|silence|truth|empire|war|justice)\b/i;

const INVALID_POSTER_MARKERS = [
  "null",
  "undefined",
  "placeholder",
  "no-poster",
  "no_poster",
  "no-image",
  "default.",
  "wr33l29b8290918392",
];

export function hasValidPosterUrl(poster: string | undefined | null): boolean {
  if (!poster) return false;
  const trimmed = poster.trim();
  if (!trimmed.startsWith("https://") && !trimmed.startsWith("http://")) {
    return false;
  }
  const lowered = trimmed.toLowerCase();
  if (lowered.endsWith("/") || lowered.endsWith("/none")) {
    return false;
  }
  if (INVALID_POSTER_MARKERS.some((marker) => lowered.includes(marker))) {
    return false;
  }
  return true;
}

function hasUsableOverview(overview: string | undefined | null): boolean {
  const text = (overview || "").trim();
  return text.length >= 24 && text !== "A dramatic cinematic feature.";
}

function isSeriousCinemaCandidate(
  movie: MovieItem,
  allowFamilyOrNovelty: boolean,
  minRating: number
): boolean {
  if (!movie || !movie.id || !movie.title?.trim()) return false;
  if (!hasValidPosterUrl(movie.poster)) return false;
  if (!movie.year || movie.year === "N/A") return false;
  if (typeof movie.rating !== "number" || movie.rating < minRating) return false;
  if (!hasUsableOverview(movie.overview)) return false;

  if (!allowFamilyOrNovelty) {
    if (NOVELTY_TITLE_PATTERN.test(movie.title)) return false;
    if (FAMILY_GENRE_PATTERN.test(movie.genres || "")) return false;
  }

  return true;
}

function curationScore(movie: MovieItem): number {
  let score = movie.rating * 12;
  if (typeof movie.match_score === "number") {
    score += movie.match_score * 0.35;
  }
  if (movie.popularity >= 10) {
    score += Math.min(Math.log10(movie.popularity + 1) * 4, 12);
  }
  if (CURATED_AESTHETIC_KEYWORDS.test(`${movie.overview} ${movie.genres}`)) {
    score += 4;
  }
  return score;
}

function foldAsciiDiacritics(rawText: string): string {
  return rawText.normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
}

export function normalizeTitleText(rawTitle: string): string {
  if (!rawTitle) return "";
  return foldAsciiDiacritics(rawTitle)
    .replace(/["'`]/g, "")
    .replace(/\(\s*\d{4}\s*\)/g, " ")
    .replace(/\b(?:[a-zA-Z]\.){1,}[a-zA-Z]\b\.?/g, (m) => m.replace(/\./g, ""))
    .replace(/[^a-zA-Z0-9\s]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

function foldTitleVowels(normTitle: string): string {
  return normTitle.replace(/([aeiou])\1+/g, "$1");
}

function isExactTitleOrFoldedMatch(
  candidateTitle: string,
  queryVariant: string
): boolean {
  const tf = foldTitleVowels(normalizeTitleText(candidateTitle));
  const qf = foldTitleVowels(normalizeTitleText(queryVariant));
  if (!tf || !qf) return false;
  return tf === qf || tf.replace(/\s+/g, "") === qf.replace(/\s+/g, "");
}

function isPinnedTitleOrFranchiseMatch(
  candidateTitle: string,
  queryVariant: string
): boolean {
  if (isExactTitleOrFoldedMatch(candidateTitle, queryVariant)) return true;
  const tf = foldTitleVowels(normalizeTitleText(candidateTitle));
  const qf = foldTitleVowels(normalizeTitleText(queryVariant));
  const qfCompact = qf.replace(/\s+/g, "");
  if (qfCompact.length >= 3) {
    if (tf.startsWith(`${qf} `)) return true;
    const qTokens = qf.split(" ");
    const tTokens = tf.split(" ");
    if (qTokens.length >= 2 && tTokens[0] === qTokens[0]) {
      let pos = 1;
      for (let i = 1; i < qTokens.length; i++) {
        const idx = tTokens.indexOf(qTokens[i], pos);
        if (idx === -1) return false;
        pos = idx + 1;
      }
      return true;
    }
  }
  return false;
}

export function buildTitleQueryVariants(rawTitle: string): string[] {
  if (!rawTitle) return [];
  const primary = foldAsciiDiacritics(rawTitle)
    .replace(/["'`]/g, "")
    .replace(/\(\s*\d{4}\s*\)/g, " ")
    .replace(/[^a-zA-Z0-9\s&:'-]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  if (!primary) return [];

  const variants = [primary];
  if (/[a-zA-Z]/.test(primary) && /\d/.test(primary)) {
    const stripped = primary
      .replace(/(?<=[a-zA-Z])\d+|\d+(?=[a-zA-Z])/g, "")
      .replace(/(?:\s+\d+)+$/g, "")
      .replace(/^(?:\d+\s+)+/g, "")
      .replace(/\s+/g, " ")
      .trim();
    const letterCount = (stripped.match(/[a-zA-Z]/g) || []).length;
    if (
      stripped &&
      stripped.toLowerCase() !== primary.toLowerCase() &&
      letterCount >= 2
    ) {
      variants.push(stripped);
    }
  }
  return Array.from(new Set(variants));
}

export interface CurateOptions {
  limit?: number;
  isUserSearch?: boolean;
  query?: string;
  pinnedTitleQuery?: string;
  preserveOrder?: boolean;
}

/**
 * Filter out unrated, broken-poster, and novelty/off-tone entries,
 * deduplicate across sources, preserve exact title matches at top when requested,
 * and rank cohesive high-rated cinema picks.
 */
export function curateMovieFeed(
  rawMovies: MovieItem[],
  options: CurateOptions = {}
): MovieItem[] {
  const {
    limit = 20,
    isUserSearch = false,
    query = "",
    pinnedTitleQuery,
    preserveOrder = false,
  } = options;
  const allowFamilyOrNovelty =
    isUserSearch && EXPLICIT_LIGHTHEARTED_QUERY_PATTERN.test(query);

  const seenIds = new Set<number>();
  const seenKeys = new Set<string>();
  const deduped: MovieItem[] = [];

  for (const movie of rawMovies) {
    if (!movie || !movie.id) continue;
    const key = `${movie.title.trim().toLowerCase()}::${movie.year}`;
    if (seenIds.has(movie.id) || seenKeys.has(key)) continue;
    seenIds.add(movie.id);
    seenKeys.add(key);
    deduped.push(movie);
  }

  let pinnedMatches: MovieItem[] = [];
  let remainingPool = deduped;

  if (isUserSearch && pinnedTitleQuery) {
    const variants = buildTitleQueryVariants(pinnedTitleQuery);
    const exactVariant = variants.find((variant) =>
      deduped.some(
        (m) =>
          hasValidPosterUrl(m.poster) &&
          isExactTitleOrFoldedMatch(m.title, variant)
      )
    );
    if (exactVariant) {
      pinnedMatches = deduped.filter(
        (m) =>
          hasValidPosterUrl(m.poster) &&
          isExactTitleOrFoldedMatch(m.title, exactVariant)
      );
      const pinnedIds = new Set(pinnedMatches.map((m) => m.id));
      remainingPool = deduped.filter((m) => !pinnedIds.has(m.id));
    } else {
      const franchiseVariant = variants.find((variant) =>
        deduped.some(
          (m) =>
            hasValidPosterUrl(m.poster) &&
            isPinnedTitleOrFranchiseMatch(m.title, variant)
        )
      );
      if (franchiseVariant) {
        pinnedMatches = deduped.filter(
          (m) =>
            hasValidPosterUrl(m.poster) &&
            isPinnedTitleOrFranchiseMatch(m.title, franchiseVariant)
        );
        const pinnedIds = new Set(pinnedMatches.map((m) => m.id));
        remainingPool = deduped.filter((m) => !pinnedIds.has(m.id));
      }
    }
  }

  const remainingLimit = Math.max(0, limit - pinnedMatches.length);
  const strictMinRating = preserveOrder ? 6.0 : isUserSearch ? 6.0 : 6.8;
  let curated = remainingPool.filter((m) =>
    isSeriousCinemaCandidate(m, allowFamilyOrNovelty, strictMinRating)
  );

  // Top up up to requested limit if strict curation leaves fewer films
  if (curated.length < remainingLimit) {
    const curatedIds = new Set(curated.map((m) => m.id));
    const relaxedMinRating = isUserSearch ? 5.0 : preserveOrder ? 5.0 : 6.0;
    const relaxedExtras = remainingPool.filter(
      (m) =>
        !curatedIds.has(m.id) &&
        isSeriousCinemaCandidate(m, allowFamilyOrNovelty, relaxedMinRating)
    );
    curated = [...curated, ...relaxedExtras];
  }

  // Last-resort safety fallback: never hide valid-poster items into an empty feed
  if (curated.length < remainingLimit) {
    const curatedIds = new Set(curated.map((m) => m.id));
    const preferredExtras = remainingPool.filter(
      (m) =>
        !curatedIds.has(m.id) &&
        hasValidPosterUrl(m.poster) &&
        m.rating >= 0 &&
        (allowFamilyOrNovelty ||
          (!NOVELTY_TITLE_PATTERN.test(m.title) &&
            !FAMILY_GENRE_PATTERN.test(m.genres || "")))
    );
    curated = [...curated, ...preferredExtras];

    if (isUserSearch && curated.length < remainingLimit) {
      const nextIds = new Set(curated.map((m) => m.id));
      const anyValidExtras = remainingPool.filter(
        (m) => !nextIds.has(m.id) && hasValidPosterUrl(m.poster) && m.rating >= 0
      );
      curated = [...curated, ...anyValidExtras];
    }
  }

  if (!isUserSearch && !preserveOrder) {
    curated.sort((a, b) => curationScore(b) - curationScore(a));
  }

  return [...pinnedMatches, ...curated].slice(0, limit);
}

