"use client";

import { MotionReveal } from "./MotionReveal";

interface MoodPill {
  emoji: string;
  label: string;
  prompt: string;
}

const DEFAULT_MOOD_PILLS: MoodPill[] = [
  {
    emoji: "🌑",
    label: "Dark & Moody",
    prompt: "Dark & moody neo-noir mystery in rainy neon streets",
  },
  {
    emoji: "🌆",
    label: "Cyberpunk / Synthwave",
    prompt: "Neon cyberpunk synthwave sci-fi thriller with hypnotic score",
  },
  {
    emoji: "⚡",
    label: "Action & Elevation",
    prompt: "High-energy mass action drama with mythic scale and epic elevation",
  },
  {
    emoji: "☕",
    label: "Feel Good / Cozy",
    prompt: "Warm cozy 90s nostalgic slice-of-life drama",
  },
  {
    emoji: "🌀",
    label: "Mind-Bending Sci-Fi",
    prompt: "Cerebral time-loop psychological sci-fi puzzle",
  },
];

interface MoodPillsProps {
  onSelectPrompt: (prompt: string) => void;
}

export function MoodPills({ onSelectPrompt }: MoodPillsProps) {
  return (
    <div className="mx-auto mt-3.5 flex w-full max-w-4xl flex-wrap items-center justify-center gap-2 sm:mt-4 sm:gap-2.5">
      {DEFAULT_MOOD_PILLS.map((pill, idx) => (
        <MotionReveal
          key={pill.label}
          delay={0.32 + idx * 0.04}
          y={10}
          blur={4}
        >
          <button
            type="button"
            onClick={() => onSelectPrompt(pill.prompt)}
            className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border border-white/10 bg-white/[0.04] px-3 py-1.5 text-[11px] font-medium text-zinc-300 backdrop-blur-sm transition-all duration-200 hover:border-white/25 hover:bg-white/[0.09] hover:text-white sm:px-3.5 sm:text-xs"
          >
            <span aria-hidden="true">{pill.emoji}</span>
            <span>{pill.label}</span>
          </button>
        </MotionReveal>
      ))}
    </div>
  );
}
