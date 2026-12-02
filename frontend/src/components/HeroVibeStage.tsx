"use client";

import { Globe, Languages, Loader2, Rocket, Sparkles, Target } from "lucide-react";
import { AnimatedBorder } from "@/components/ui/animated-border";
import { Button } from "@/components/ui/button";
import {
  INDUSTRY_OPTIONS,
  LANGUAGE_OPTIONS,
  type SearchMode,
} from "../types/cinema";
import { MoodPills } from "./MoodPills";
import { MotionReveal } from "./MotionReveal";

interface HeroVibeStageProps {
  query: string;
  mode: SearchMode;
  language: string;
  industry: string;
  isSearching: boolean;
  onQueryChange: (q: string) => void;
  onModeChange: (m: SearchMode) => void;
  onLanguageChange: (lang: string) => void;
  onIndustryChange: (ind: string) => void;
  onSubmitSearch: (overrideQuery?: string, overrideMode?: SearchMode) => void;
}

export function HeroVibeStage({
  query,
  mode,
  language,
  industry,
  isSearching,
  onQueryChange,
  onModeChange,
  onLanguageChange,
  onIndustryChange,
  onSubmitSearch,
}: HeroVibeStageProps) {
  const handleSelectMoodPill = (prompt: string) => {
    if (isSearching) return;
    onModeChange("vibe");
    onQueryChange(prompt);
    onSubmitSearch(prompt, "vibe");
  };

  return (
    <section className="relative mx-auto flex min-h-[calc(100vh-5.5rem)] max-w-[1120px] flex-col items-center justify-center border-none bg-transparent px-1 pt-6 pb-10 text-center sm:min-h-[85vh] sm:px-4 sm:pt-8 sm:pb-12">
      {/* Subtle dark ambient vignette & neutral spotlight behind hero */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute left-1/2 top-1/2 z-0 h-[360px] w-[min(92vw,780px)] -translate-x-1/2 -translate-y-1/2 rounded-full bg-[radial-gradient(ellipse_at_center,rgba(9,9,11,0.88)_0%,rgba(9,9,11,0.62)_50%,transparent_80%)] blur-2xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute left-1/2 top-[44%] z-0 h-[210px] w-[min(78vw,540px)] -translate-x-1/2 -translate-y-1/2 rounded-full bg-[radial-gradient(ellipse_at_center,rgba(255,255,255,0.06)_0%,transparent_70%)] blur-2xl"
      />

      <div className="relative z-10 mx-auto w-full min-w-0 max-w-4xl">
        <MotionReveal delay={0.12} y={18}>
          <h1 className="mx-auto max-w-3xl text-3xl font-bold leading-[1.1] tracking-tight text-white sm:text-5xl md:text-[3.35rem] md:leading-[1.08]">
            Discover Cinema by Pure Emotion &amp; Vibe
          </h1>
        </MotionReveal>

        <MotionReveal delay={0.22} y={14}>
          <p className="mx-auto mt-3.5 mb-6 max-w-xl text-sm text-zinc-300 sm:mt-4 sm:mb-7 sm:text-base">
            Type a mood, aesthetic, or favorite film below to get tailored movie
            recommendations.
          </p>
        </MotionReveal>

        <MotionReveal delay={0.3} y={14}>
          {/* Dual-Mode Switcher */}
          <div className="mb-3.5 inline-flex max-w-full flex-wrap justify-center gap-1 rounded-xl border border-white/10 bg-[#09090b]/85 p-1 backdrop-blur-md sm:mb-4">
            <button
              type="button"
              onClick={() => onModeChange("vibe")}
              className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[11px] transition sm:px-4 sm:py-2 sm:text-sm ${
                mode === "vibe"
                  ? "border border-white/20 bg-white/15 font-semibold text-white shadow-sm"
                  : "border border-transparent font-medium text-zinc-100 hover:text-white"
              }`}
            >
              <Sparkles className="h-3.5 w-3.5 shrink-0" />
              Search by Vibe / Mood
            </button>
            <button
              type="button"
              onClick={() => onModeChange("title")}
              className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[11px] transition sm:px-4 sm:py-2 sm:text-sm ${
                mode === "title"
                  ? "border border-white/20 bg-white/15 font-semibold text-white shadow-sm"
                  : "border border-transparent font-medium text-zinc-100 hover:text-white"
              }`}
            >
              <Target className="h-3.5 w-3.5 shrink-0" />
              Search by Specific Movie Name
            </button>
          </div>

          {/* Sleek Floating Pill Search Bar with Subtle Animated Border */}
          <AnimatedBorder
            borderWidth={1}
            duration={8}
            lightIntensity={0.6}
            lightColor="rgba(244, 244, 245, 0.85)"
            className="mx-auto w-full max-w-3xl rounded-full shadow-[0_20px_55px_rgba(0,0,0,0.68)]"
            innerClassName="bg-zinc-950/80 backdrop-blur-xl transition-colors duration-200 focus-within:bg-zinc-950/90"
          >
            <form
              onSubmit={(e) => {
                e.preventDefault();
                onSubmitSearch();
              }}
              className="flex w-full items-center gap-1.5 overflow-visible rounded-[inherit] p-1.5 sm:gap-2"
            >
              <input
                type="text"
                autoFocus
                value={query}
                onChange={(e) => onQueryChange(e.target.value)}
                placeholder={
                  mode === "vibe"
                    ? "Try 'rainy night thriller', 'epic revenge drama', or 'Inception'..."
                    : "Enter a movie title like 'Inception', 'RRR', or 'Casablanca'..."
                }
                className="min-w-0 flex-1 rounded-full bg-transparent px-4 py-2.5 text-sm text-white placeholder:text-zinc-400 focus:outline-none"
              />

              {/* Icon-Only Language Selector */}
              <div className="group relative flex h-10 w-10 shrink-0 cursor-pointer items-center justify-center rounded-full border border-white/10 bg-white/[0.05] transition-colors hover:bg-white/[0.12]">
                <span className="pointer-events-none absolute -top-9 left-1/2 z-30 -translate-x-1/2 whitespace-nowrap rounded border border-white/15 bg-[#111217] px-2 py-0.5 text-[11px] font-medium text-zinc-200 opacity-0 shadow-md transition-opacity duration-200 group-hover:opacity-100">
                  Language
                </span>
                <Languages
                  className="h-4 w-4 text-zinc-200 transition-transform duration-200 group-hover:scale-110 group-hover:text-white"
                  aria-hidden="true"
                />
                {language !== LANGUAGE_OPTIONS[0] && (
                  <span
                    aria-hidden="true"
                    className="pointer-events-none absolute top-1.5 right-1.5 h-1.5 w-1.5 rounded-full bg-amber-400"
                  />
                )}
                <select
                  value={language}
                  onChange={(e) => onLanguageChange(e.target.value)}
                  aria-label="Language"
                  title={`Language: ${language}`}
                  className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
                >
                  {LANGUAGE_OPTIONS.map((lang) => (
                    <option key={lang} value={lang} className="bg-[#121318] text-white">
                      {lang}
                    </option>
                  ))}
                </select>
              </div>

              {/* Icon-Only Region Selector */}
              <div className="group relative flex h-10 w-10 shrink-0 cursor-pointer items-center justify-center rounded-full border border-white/10 bg-white/[0.05] transition-colors hover:bg-white/[0.12]">
                <span className="pointer-events-none absolute -top-9 left-1/2 z-30 -translate-x-1/2 whitespace-nowrap rounded border border-white/15 bg-[#111217] px-2 py-0.5 text-[11px] font-medium text-zinc-200 opacity-0 shadow-md transition-opacity duration-200 group-hover:opacity-100">
                  Region
                </span>
                <Globe
                  className="h-4 w-4 text-zinc-200 transition-transform duration-200 group-hover:scale-110 group-hover:text-white"
                  aria-hidden="true"
                />
                {industry !== INDUSTRY_OPTIONS[0] && (
                  <span
                    aria-hidden="true"
                    className="pointer-events-none absolute top-1.5 right-1.5 h-1.5 w-1.5 rounded-full bg-amber-400"
                  />
                )}
                <select
                  value={industry}
                  onChange={(e) => onIndustryChange(e.target.value)}
                  aria-label="Region"
                  title={`Region: ${industry}`}
                  className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
                >
                  {INDUSTRY_OPTIONS.map((ind) => (
                    <option key={ind} value={ind} className="bg-[#121318] text-white">
                      {ind}
                    </option>
                  ))}
                </select>
              </div>

              <Button
                type="submit"
                disabled={isSearching}
                className="h-10 shrink-0 gap-1.5 rounded-full bg-zinc-200/95 px-5 text-sm font-medium text-zinc-950 shadow-sm transition-all hover:bg-white"
              >
                {isSearching ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span className="hidden sm:inline">Discovering...</span>
                  </>
                ) : (
                  <>
                    Explore
                    <Rocket className="h-4 w-4" />
                  </>
                )}
              </Button>
            </form>
          </AnimatedBorder>
        </MotionReveal>

        <MoodPills onSelectPrompt={handleSelectMoodPill} />
      </div>
    </section>
  );
}
