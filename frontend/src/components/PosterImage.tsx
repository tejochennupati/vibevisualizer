"use client";

import { useState } from "react";
import { Film } from "lucide-react";

interface PosterImageProps {
  src: string;
  alt: string;
  year?: string;
  className?: string;
  loading?: "lazy" | "eager";
}

const FALLBACK_GRADIENTS = [
  "from-indigo-950 via-violet-900/80 to-slate-950",
  "from-amber-950 via-orange-900/70 to-slate-950",
  "from-emerald-950 via-teal-900/70 to-slate-950",
  "from-fuchsia-950 via-purple-900/80 to-slate-950",
];

export function PosterImage({
  src,
  alt,
  year,
  className = "",
  loading = "lazy",
}: PosterImageProps) {
  const [failed, setFailed] = useState(false);

  if (!src || failed) {
    const idx =
      alt.split("").reduce((acc, ch) => acc + ch.charCodeAt(0), 0) %
      FALLBACK_GRADIENTS.length;
    return (
      <div
        className={`flex flex-col items-center justify-center bg-gradient-to-br ${FALLBACK_GRADIENTS[idx]} p-4 text-center ${className}`}
      >
        <div className="mb-2 flex h-11 w-11 items-center justify-center rounded-2xl border border-white/15 bg-black/35 text-indigo-300">
          <Film className="h-5 w-5" />
        </div>
        <div className="line-clamp-2 text-xs font-bold text-white/95">
          {alt}
        </div>
        {year && (
          <div className="mt-1 text-[10px] font-medium text-indigo-200/80">
            {year}
          </div>
        )}
      </div>
    );
  }

  return (
    <img
      src={src}
      alt={alt}
      loading={loading}
      onError={() => setFailed(true)}
      className={className}
    />
  );
}

