"use client";

import { Brain, History, Play, Search, Star, Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  VIBE_PREFERENCE_OPTIONS,
  type MovieItem,
  type SearchMode,
  type UserMemory,
} from "../types/cinema";
import { PosterImage } from "./PosterImage";

interface VibeMemoryDrawerProps {
  isOpen: boolean;
  activeTab: "favorites" | "history";
  memory: UserMemory;
  onTabChange: (tab: "favorites" | "history") => void;
  onClose: () => void;
  onChangePreference: (pref: string) => void;
  onSelectMovie: (movie: MovieItem) => void;
  onRemoveFavorite: (movie: MovieItem) => void;
  onClearFavorites: () => void;
  onRerunHistoryQuery: (query: string, mode: SearchMode) => void;
  onDeleteHistoryItem: (index: number) => void;
  onClearHistory: () => void;
}

function formatTimestamp(iso: string): string {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleDateString(undefined, {
      month: "short",
      day: "numeric",
    });
  } catch {
    return "";
  }
}

export function VibeMemoryDrawer({
  isOpen,
  activeTab,
  memory,
  onTabChange,
  onClose,
  onChangePreference,
  onSelectMovie,
  onRemoveFavorite,
  onClearFavorites,
  onRerunHistoryQuery,
  onDeleteHistoryItem,
  onClearHistory,
}: VibeMemoryDrawerProps) {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/75 backdrop-blur-sm">
      <aside className="flex h-full w-full max-w-md flex-col border-l border-white/[0.09] bg-[#09090b] p-6 shadow-2xl">
        <div className="mb-5 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Brain className="h-5 w-5 text-white" />
            <h2 className="text-lg font-extrabold text-[#f8fafc]">
              Vibe Memory
            </h2>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            onClick={onClose}
            aria-label="Close Vibe Memory drawer"
            className="rounded-xl border border-white/[0.09] bg-[#111114] text-[#a1a1aa] hover:border-white/30 hover:text-white"
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        {/* Global Preferred Vibe Selector */}
        <div className="mb-5 rounded-2xl border border-white/[0.09] bg-[#111114] p-3.5">
          <label
            htmlFor="preferred-vibe-select"
            className="mb-1.5 block text-xs font-semibold text-[#d4d4d8]"
          >
            ⚡ Global Preferred Vibe
          </label>
          <select
            id="preferred-vibe-select"
            value={memory.vibe_preference}
            onChange={(e) => onChangePreference(e.target.value)}
            className="h-9 w-full rounded-xl border border-white/10 bg-[#09090b] px-3 text-sm text-[#f8fafc] focus:border-white/40 focus:outline-none"
          >
            {VIBE_PREFERENCE_OPTIONS.map((opt) => (
              <option key={opt} value={opt}>
                {opt}
              </option>
            ))}
          </select>
        </div>

        {/* Tabs */}
        <div className="mb-4 grid grid-cols-2 gap-2 rounded-xl border border-white/[0.09] bg-[#111114] p-1">
          <button
            type="button"
            onClick={() => onTabChange("favorites")}
            className={`inline-flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold transition ${
              activeTab === "favorites"
                ? "bg-white text-[#09090b]"
                : "text-[#a1a1aa] hover:text-white"
            }`}
          >
            <Star className="h-3.5 w-3.5" />
            Favorites ({memory.favorites.length})
          </button>
          <button
            type="button"
            onClick={() => onTabChange("history")}
            className={`inline-flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold transition ${
              activeTab === "history"
                ? "bg-white text-[#09090b]"
                : "text-[#a1a1aa] hover:text-white"
            }`}
          >
            <History className="h-3.5 w-3.5" />
            History ({memory.history.length})
          </button>
        </div>

        {/* Tab Body */}
        <div className="flex-1 overflow-y-auto pr-1">
          {activeTab === "favorites" ? (
            memory.favorites.length > 0 ? (
              <div className="space-y-2.5">
                {memory.favorites.map((fav) => (
                  <div
                    key={fav.id}
                    className="flex items-center gap-3 rounded-xl border border-white/[0.09] bg-[#111114] p-2.5"
                  >
                    <PosterImage
                      src={fav.poster}
                      alt={fav.title}
                      year={fav.year}
                      className="h-14 w-10 shrink-0 rounded-lg object-cover"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm font-bold text-[#f8fafc]">
                        {fav.title}
                      </div>
                      <div className="text-xs text-[#a1a1aa]">
                        {fav.year} •{" "}
                        <span className="font-semibold text-[#f59e0b]">
                          ⭐ {fav.rating.toFixed(1)}
                        </span>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        onSelectMovie(fav);
                        onClose();
                      }}
                      title="View Details & Trailer"
                      className="rounded-lg border border-white/10 bg-[#18181b] p-2 text-white hover:border-white/30"
                    >
                      <Play className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => onRemoveFavorite(fav)}
                      title="Remove from Favorites"
                      className="rounded-lg border border-white/10 bg-[#18181b] p-2 text-[#a1a1aa] hover:border-[#ef4444]/60 hover:text-[#ef4444]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            ) : (
              <p className="py-10 text-center text-sm text-[#a1a1aa]">
                No saved movies yet. Click Save on any film card!
              </p>
            )
          ) : memory.history.length > 0 ? (
            <div className="space-y-2">
              {memory.history.map((item, idx) => (
                <div
                  key={`${item.query}-${idx}`}
                  className="flex items-center justify-between gap-2 rounded-xl border border-white/[0.09] bg-[#111114] px-3 py-2.5"
                >
                  <button
                    type="button"
                    onClick={() => {
                      onRerunHistoryQuery(item.query, item.mode);
                      onClose();
                    }}
                    className="flex min-w-0 flex-1 items-center gap-2 text-left text-xs font-medium text-[#e4e4e7] hover:text-white"
                  >
                    <Search className="h-3.5 w-3.5 shrink-0 text-[#a1a1aa]" />
                    <span className="truncate">{item.query}</span>
                    {item.timestamp && (
                      <span className="ml-auto shrink-0 text-[10px] text-[#71717a]">
                        {formatTimestamp(item.timestamp)}
                      </span>
                    )}
                  </button>
                  <button
                    type="button"
                    onClick={() => onDeleteHistoryItem(idx)}
                    title="Delete history entry"
                    className="rounded-lg p-1.5 text-[#a1a1aa] hover:text-[#ef4444]"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <p className="py-10 text-center text-sm text-[#a1a1aa]">
              No search history yet. Run a vibe or title search to track it
              here.
            </p>
          )}
        </div>

        {/* Footer Clear Action */}
        <div className="mt-4 border-t border-white/[0.09] pt-4">
          {activeTab === "favorites" && memory.favorites.length > 0 && (
            <Button
              type="button"
              variant="outline"
              onClick={onClearFavorites}
              className="w-full gap-2 rounded-xl border-[#ef4444]/40 bg-[#ef4444]/10 text-xs font-semibold text-red-200 hover:bg-[#ef4444]/20"
            >
              <Trash2 className="h-4 w-4" />
              Clear All Favorites
            </Button>
          )}
          {activeTab === "history" && memory.history.length > 0 && (
            <Button
              type="button"
              variant="outline"
              onClick={onClearHistory}
              className="w-full gap-2 rounded-xl border-[#ef4444]/40 bg-[#ef4444]/10 text-xs font-semibold text-red-200 hover:bg-[#ef4444]/20"
            >
              <Trash2 className="h-4 w-4" />
              Clear All History
            </Button>
          )}
        </div>
      </aside>
    </div>
  );
}
