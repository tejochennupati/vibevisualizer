import { readFile } from "node:fs/promises";
import path from "node:path";
import { NextRequest, NextResponse } from "next/server";
import {
  buildTitleQueryVariants,
  hasValidPosterUrl,
  normalizeTitleText,
} from "@/lib/curate";
import type { MovieItem, SearchMode } from "@/types/cinema";

const NOVELTY_RE =
  /\b(minions|despicable me|toy story|moana|coyote vs\.? acme|thundermans|jackass|megamind|smurfs|paw patrol|spongebob|peppa|cocomelon|skibidi|emoji movie|trolls|boss baby)\b/i;
const FAMILY_RE = /\b(animation|family|kids|tv movie)\b/i;

const LANGUAGE_TO_CODES: Record<string, Set<string>> = {
  English: new Set(["en"]),
  Hindi: new Set(["hi"]),
  Telugu: new Set(["te"]),
  Tamil: new Set(["ta"]),
  Kannada: new Set(["kn"]),
  Malayalam: new Set(["ml"]),
  Korean: new Set(["ko"]),
  Japanese: new Set(["ja"]),
  Spanish: new Set(["es"]),
  French: new Set(["fr"]),
};

interface RawCatalogEntry {
  id?: number | string;
  title?: string;
  year?: string;
  rating?: number | string;
  poster?: string;
  overview?: string;
  audio?: string;
  subtitles?: string;
  genres?: string;
  orig_lang?: string;
  popularity?: number | string;
  vibe_reason?: string;
}

async function loadMetadataCatalog(): Promise<MovieItem[]> {
  const candidates = [
    path.resolve(process.cwd(), "..", "movie_metadata.json"),
    path.resolve(process.cwd(), "movie_metadata.json"),
    path.resolve(process.cwd(), "..", "backend", "movie_metadata.json"),
  ];

  for (const filePath of candidates) {
    try {
      const raw = await readFile(/*turbopackIgnore: true*/ filePath, "utf-8");
      const parsed = JSON.parse(raw) as
        | Record<string, RawCatalogEntry>
        | RawCatalogEntry[];
      const values = Array.isArray(parsed) ? parsed : Object.values(parsed);
      const seen = new Set<number>();
      const items: MovieItem[] = [];

      for (const entry of values) {
        const id = Number(entry?.id);
        const title = String(entry?.title || "").trim();
        const poster = String(entry?.poster || "").trim();
        if (!Number.isFinite(id) || id <= 0 || seen.has(id) || !title) continue;
        if (!hasValidPosterUrl(poster)) continue;
        seen.add(id);

        const overview = String(entry?.overview || "").trim();
        items.push({
          id,
          title,
          year: String(entry?.year || "N/A").trim() || "N/A",
          rating: Number(entry?.rating) || 0,
          poster,
          overview,
          audio: String(entry?.audio || "Original Audio").trim() || "Original Audio",
          subtitles:
            String(entry?.subtitles || "English, Multi-Sub").trim() ||
            "English, Multi-Sub",
          genres: String(entry?.genres || "Drama • Action").trim() || "Drama • Action",
          orig_lang: String(entry?.orig_lang || "").trim().toLowerCase(),
          popularity: Number(entry?.popularity) || 0,
          vibe_reason: String(entry?.vibe_reason || overview).trim(),
          match_score: null,
        });
      }

      if (items.length > 0) {
        return items;
      }
    } catch {
      // try next path candidate
    }
  }

  return [];
}

function isCleanTrendingMovie(movie: MovieItem): boolean {
  const yearNum = /^\d{4}$/.test(movie.year) ? Number(movie.year) : 0;
  return (
    yearNum > 0 &&
    movie.overview.length >= 24 &&
    movie.overview !== "A dramatic cinematic feature." &&
    movie.rating > 0 &&
    !NOVELTY_RE.test(movie.title) &&
    !FAMILY_RE.test(movie.genres)
  );
}

export async function GET(request: NextRequest) {
  const { searchParams } = new URL(request.url);
  const language = (searchParams.get("language") || "All Languages").trim();
  const query = (searchParams.get("q") || "").trim();
  const mode: SearchMode =
    searchParams.get("mode") === "title" ? "title" : "vibe";
  const limit = Math.min(Math.max(Number(searchParams.get("limit")) || 28, 4), 40);

  const catalog = await loadMetadataCatalog();
  if (catalog.length === 0) {
    return NextResponse.json([], { status: 200 });
  }

  const allowedLangs =
    language !== "All Languages" ? LANGUAGE_TO_CODES[language] : undefined;
  const langFiltered = allowedLangs
    ? catalog.filter((m) => allowedLangs.has((m.orig_lang || "").toLowerCase()))
    : catalog;
  const pool = langFiltered.length >= 8 ? langFiltered : catalog;

  if (query) {
    const variants = buildTitleQueryVariants(query).map(normalizeTitleText);
    const queryTokens = normalizeTitleText(query)
      .split(" ")
      .filter((t) => t.length >= 2);

    const scored = pool.map((movie) => {
      const normTitle = normalizeTitleText(movie.title);
      const haystack = `${normTitle} ${normalizeTitleText(movie.genres)} ${normalizeTitleText(movie.overview)}`;
      let score = 0;

      if (variants.some((v) => v && normTitle === v)) {
        score += 120;
      } else if (variants.some((v) => v && normTitle.includes(v))) {
        score += mode === "title" ? 85 : 45;
      }

      for (const tok of queryTokens) {
        if (normTitle.includes(tok)) score += mode === "title" ? 28 : 16;
        else if (haystack.includes(tok)) score += 10;
      }

      score += Math.min(movie.rating, 10) * 0.5;
      return { movie, score };
    });

    scored.sort((a, b) => b.score - a.score || (b.movie.popularity || 0) - (a.movie.popularity || 0));
    const matched = scored.filter((item) => item.score > 8).map((item) => item.movie);
    const matchedIds = new Set(matched.map((m) => m.id));
    const rankedPool = [...pool].sort(
      (a, b) =>
        (b.rating || 0) - (a.rating || 0) ||
        (b.popularity || 0) - (a.popularity || 0)
    );
    const finalItems =
      matched.length > 0
        ? [
            ...matched,
            ...rankedPool.filter((m) => !matchedIds.has(m.id)),
          ].slice(0, limit)
        : rankedPool.slice(0, limit);
    return NextResponse.json(finalItems);
  }

  const currentYear = new Date().getUTCFullYear();
  const recent = pool.filter((m) => {
    const y = /^\d{4}$/.test(m.year) ? Number(m.year) : 0;
    return y >= currentYear - 1 && isCleanTrendingMovie(m);
  });
  recent.sort(
    (a, b) =>
      Number(b.year || 0) - Number(a.year || 0) ||
      (b.popularity || 0) - (a.popularity || 0) ||
      b.rating - a.rating
  );

  const seen = new Set(recent.map((m) => m.id));
  const combined = [...recent];

  if (combined.length < limit) {
    const broader = pool.filter((m) => !seen.has(m.id) && isCleanTrendingMovie(m));
    broader.sort(
      (a, b) =>
        Number(b.year || 0) - Number(a.year || 0) ||
        (b.popularity || 0) - (a.popularity || 0) ||
        b.rating - a.rating
    );
    for (const item of broader) {
      if (combined.length >= limit) break;
      seen.add(item.id);
      combined.push(item);
    }
  }

  if (combined.length < Math.max(limit, 36)) {
    for (const item of pool) {
      if (combined.length >= Math.max(limit, 36)) break;
      if (!seen.has(item.id)) {
        seen.add(item.id);
        combined.push(item);
      }
    }
  }

  // Reels-style weighted rotation so consecutive visits & Reset feed stay varied
  const spotlight = combined
    .slice(0, 8)
    .map((m, idx) => ({ m, key: idx + (Math.random() - 0.5) * 6 }))
    .sort((a, b) => a.key - b.key)
    .map((entry) => entry.m);
  const rising = [...combined.slice(8, 22)];
  for (let i = rising.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [rising[i], rising[j]] = [rising[j], rising[i]];
  }
  const discovery = [...combined.slice(22)];
  for (let i = discovery.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [discovery[i], discovery[j]] = [discovery[j], discovery[i]];
  }
  const rotated = [
    ...spotlight.slice(0, 3),
    ...rising.slice(0, 2),
    ...spotlight.slice(3),
    ...rising.slice(2),
    ...discovery,
  ].slice(0, limit);

  return NextResponse.json(rotated, {
    headers: { "Cache-Control": "no-store" },
  });
}

