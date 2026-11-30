"use client";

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
    <div className="mt-5 flex flex-wrap justify-center gap-2">
      {DEFAULT_MOOD_PILLS.map((pill) => (
        <button
          key={pill.label}
          type="button"
          onClick={() => onSelectPrompt(pill.prompt)}
          className="rounded-full border border-white/10 bg-white/5 px-3.5 py-1.5 text-xs font-medium text-slate-300 transition hover:border-[#6366f1] hover:bg-[#6366f1]/25 hover:text-white"
        >
          {pill.emoji} {pill.label}
        </button>
      ))}
    </div>
  );
}

