export function extractYouTubeId(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    if (parsed.hostname.includes("youtu.be")) {
      return parsed.pathname.replace("/", "").trim() || null;
    }
    if (parsed.hostname.includes("youtube.com") || parsed.hostname.includes("youtube-nocookie.com")) {
      const v = parsed.searchParams.get("v");
      if (v) return v;
      const parts = parsed.pathname.split("/").filter(Boolean);
      if (parts[0] === "embed" && parts[1]) return parts[1];
    }
  } catch {
    return null;
  }
  return null;
}

export function getYouTubeEmbedUrl(
  url: string | null | undefined,
  explicitEmbedUrl?: string | null,
  explicitVideoId?: string | null,
  autoplay = true
): string | null {
  if (explicitEmbedUrl) return explicitEmbedUrl;
  const id = explicitVideoId || extractYouTubeId(url);
  if (!id) return null;
  return `https://www.youtube-nocookie.com/embed/${id}?autoplay=${autoplay ? 1 : 0}&rel=0`;
}

export function getYouTubeWatchUrl(
  url: string | null | undefined,
  explicitVideoId?: string | null
): string | null {
  const id = explicitVideoId || extractYouTubeId(url);
  if (id) return `https://www.youtube.com/watch?v=${id}`;
  if (!url) return null;
  try {
    const parsed = new URL(url.trim());
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.toString();
    }
  } catch {
    return null;
  }
  return null;
}

export function getYouTubeSearchFallbackUrl(title: string, year?: string): string {
  const q = encodeURIComponent(`${title} ${year && year !== "N/A" ? year : ""} official trailer`.trim());
  return `https://www.youtube.com/results?search_query=${q}`;
}
