"use client";

import { Loader2, Rocket, Sparkles, Target } from "lucide-react";
import {
  INDUSTRY_OPTIONS,
  LANGUAGE_OPTIONS,
  type SearchMode,
} from "../types/cinema";
import { MoodPills } from "./MoodPills";

interface HeroVibeStageProps {
  query: string;
  mode: SearchMode;
  language: string;
  industry: string;
  isSearching: boolean;
  pipelineSteps: string[];
  onQueryChange: (q: string) => void;
  onModeChange: (m: SearchMode) => void;
  onLanguageChange: (lang: string) => void;
  onIndustryChange: (ind: string) => void;
  onSubmitSearch: (overrideQuery?: string) => void;
}

export function HeroVibeStage({
  query,
  mode,
  language,
  industry,
  isSearching,
  pipelineSteps,
  onQueryChange,
  onModeChange,
  onLanguageChange,
  onIndustryChange,
  onSubmitSearch,
}: HeroVibeStageProps) {
  const handleSelectMoodPill = (prompt: string) => {
    onModeChange("vibe");
    onQueryChange(prompt);
  };

  return (
    <section className="relative mx-auto mt-7 max-w-6xl overflow-hidden rounded-3xl border border-white/10 bg-gradient-to-b from-[#1a1d2e]/65 to-[#0d0f18]/90 px-5 py-12 text-center shadow-2xl sm:px-10 sm:py-14">
      {/* Modular 3D Background Canvas Slot */}
      <div
        id="hero-3d-canvas-slot"
        className="pointer-events-none absolute inset-0 z-0"
        aria-hidden="true"
      >
        <span className="absolute right-4 top-3 rounded-full border border-dashed border-white/20 bg-white/5 px-2.5 py-1 text-[11px] text-slate-400">
          3D Scene Slot (#hero-3d-canvas-slot)
        </span>
      </div>

      <div className="relative z-10 mx-auto max-w-4xl">
        <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-indigo-400/25 bg-indigo-500/10 px-3 py-1 text-xs font-semibold text-indigo-300">
          <Sparkles className="h-3.5 w-3.5" />
          LangGraph + FAISS Vector Search + Groq AI + TMDb
        </div>

        <h1 className="mb-3 text-3xl font-extrabold leading-tight tracking-tight text-white sm:text-5xl">
          Discover Cinema by Pure Emotion &amp; Vibe
        </h1>
        <p className="mx-auto mb-7 max-w-2xl text-sm text-slate-400 sm:text-base">
          Describe a mood, aesthetic, or favorite film across Indian, Hollywood,
          and World Cinema — ranked semantically with explainable AI matching.
        </p>

        {/* Dual-Mode Switcher */}
        <div className="mb-5 inline-flex rounded-xl border border-white/10 bg-black/45 p-1.5">
          <button
            type="button"
            onClick={() => onModeChange("vibe")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-xs font-semibold transition sm:text-sm ${
              mode === "vibe"
                ? "bg-[#6366f1] text-white shadow"
                : "text-slate-400 hover:text-white"
            }`}
          >
            <Sparkles className="h-3.5 w-3.5" />
            Search by Vibe / Mood
          </button>
          <button
            type="button"
            onClick={() => onModeChange("title")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-xs font-semibold transition sm:text-sm ${
              mode === "title"
                ? "bg-[#6366f1] text-white shadow"
                : "text-slate-400 hover:text-white"
            }`}
          >
            <Target className="h-3.5 w-3.5" />
            Search by Specific Movie Name
          </button>
        </div>

        {/* Search Input + Filters */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            onSubmitSearch();
          }}
          className="grid grid-cols-1 gap-2.5 rounded-2xl border border-indigo-400/35 bg-[#0b0d14]/90 p-2.5 shadow-[0_12px_35px_rgba(0,0,0,0.5)] md:grid-cols-[2.5fr_1fr_1.2fr_auto]"
        >
          <input
            type="text"
            value={query}
            onChange={(e) => onQueryChange(e.target.value)}
            placeholder={
              mode === "vibe"
                ? "e.g., 'rain-slicked synthwave thrillers' or 'high-octane hero revenge'..."
                : "Enter exact movie name (e.g., 'RRR', 'Inception', 'Casablanca')..."
            }
            className="rounded-xl border border-white/10 bg-[#171a29] px-4 py-3 text-sm text-white placeholder:text-slate-500 focus:border-[#6366f1] focus:outline-none"
          />

          <select
            value={language}
            onChange={(e) => onLanguageChange(e.target.value)}
            aria-label="Filter by language"
            className="rounded-xl border border-white/10 bg-[#171a29] px-3 py-3 text-sm text-white focus:border-[#6366f1] focus:outline-none"
          >
            {LANGUAGE_OPTIONS.map((lang) => (
              <option key={lang} value={lang}>
                {lang === "All Languages" ? "🗣️ All Languages" : lang}
              </option>
            ))}
          </select>

          <select
            value={industry}
            onChange={(e) => onIndustryChange(e.target.value)}
            aria-label="Filter by cinema region"
            className="rounded-xl border border-white/10 bg-[#171a29] px-3 py-3 text-sm text-white focus:border-[#6366f1] focus:outline-none"
          >
            {INDUSTRY_OPTIONS.map((ind) => (
              <option key={ind} value={ind}>
                {ind}
              </option>
            ))}
          </select>

          <button
            type="submit"
            disabled={isSearching}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-br from-[#6366f1] to-[#8b5cf6] px-5 py-3 text-sm font-semibold text-white shadow-[0_4px_20px_rgba(99,102,241,0.35)] transition hover:-translate-y-0.5 hover:shadow-[0_6px_25px_rgba(139,92,246,0.55)] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isSearching ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Discovering...
              </>
            ) : (
              <>
                Explore
                <Rocket className="h-4 w-4" />
              </>
            )}
          </button>
        </form>

        <MoodPills onSelectPrompt={handleSelectMoodPill} />

        {/* Live Agent Execution Trace */}
        {pipelineSteps.length > 0 && (
          <div className="mt-5 flex flex-wrap justify-center gap-2 text-left">
            {pipelineSteps.map((step, i) => (
              <span
                key={`${step}-${i}`}
                className="rounded-lg border border-white/10 bg-black/35 px-2.5 py-1 font-mono text-[11px] text-slate-300"
              >
                {step}
              </span>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}

