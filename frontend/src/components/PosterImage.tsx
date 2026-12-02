"use client";

import { useEffect, useState } from "react";
import { Film } from "lucide-react";

interface PosterImageProps {
  src: string;
  alt: string;
  year?: string;
  className?: string;
  loading?: "lazy" | "eager";
  onPosterError?: () => void;
}

const FALLBACK_GRADIENTS = [
  "from-zinc-900 via-zinc-800/80 to-[#09090b]",
  "from-neutral-900 via-zinc-800/75 to-[#09090b]",
  "from-stone-900 via-neutral-800/75 to-[#09090b]",
  "from-zinc-950 via-neutral-800/70 to-[#09090b]",
];

export function PosterImage({
  src,
  alt,
  year,
  className = "",
  loading = "lazy",
  onPosterError,
}: PosterImageProps) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const failed = !src || failedSrc === src;

  useEffect(() => {
    if (!src?.trim()) {
      onPosterError?.();
    }
  }, [src, onPosterError]);

  if (failed) {
    const idx =
      alt.split("").reduce((acc, ch) => acc + ch.charCodeAt(0), 0) %
      FALLBACK_GRADIENTS.length;
    return (
      <div
        className={`flex flex-col items-center justify-center bg-gradient-to-br ${FALLBACK_GRADIENTS[idx]} p-4 text-center ${className}`}
      >
        <div className="mb-2 flex h-11 w-11 items-center justify-center rounded-xl border border-white/15 bg-black/50 text-white">
          <Film className="h-5 w-5" />
        </div>
        <div className="line-clamp-2 text-xs font-bold text-[#f8fafc]">
          {alt}
        </div>
        {year && (
          <div className="mt-1 text-[10px] font-medium text-[#a1a1aa]">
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
      onError={() => {
        setFailedSrc(src);
        onPosterError?.();
      }}
      className={className}
    />
  );
}
