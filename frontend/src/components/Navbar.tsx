"use client";

import { Brain, Clock, Film, KeyRound, LogOut, Star } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { AuthUser } from "../types/cinema";
import { MotionReveal } from "./MotionReveal";

interface NavbarProps {
  user: AuthUser | null;
  favoritesCount: number;
  historyCount: number;
  onResetHome: () => void;
  onOpenAuth: (reason: string) => void;
  onLogout: () => void;
  onOpenMemory: (tab?: "favorites" | "history") => void;
}

const DOCK_ITEM_CLASS =
  "h-[24px] sm:h-[28px] shrink-0 gap-1.5 rounded-full border border-transparent bg-transparent px-2.5 sm:px-3 text-[11px] sm:text-xs font-medium text-zinc-300 shadow-none transition-colors duration-150 hover:bg-white/[0.08] hover:text-white";

export function Navbar({
  user,
  favoritesCount,
  historyCount,
  onResetHome,
  onOpenAuth,
  onLogout,
  onOpenMemory,
}: NavbarProps) {
  const username = user ? user.email.split("@")[0] : "";

  return (
    <header className="sticky top-0 z-50 w-full border-none bg-gradient-to-b from-[#07080a]/90 via-[#07080a]/55 to-transparent backdrop-blur-md">
      <MotionReveal delay={0.05} y={-10} blur={4}>
        <div className="mx-auto flex w-full max-w-[1440px] items-center justify-between gap-3 px-3 py-3 sm:gap-4 sm:px-6 sm:py-3.5 lg:px-8">
          {/* LEFT SIDE: Crisp Brand Mark */}
          <button
            type="button"
            onClick={onResetHome}
            title="Reset to default curated view"
            className="flex shrink-0 items-center gap-2 rounded-lg py-1 text-xs font-medium tracking-tight text-zinc-200 transition-colors hover:text-white sm:text-sm"
          >
            <Film className="h-3.5 w-3.5 text-zinc-400 sm:h-4 sm:w-4" aria-hidden="true" />
            <span>VibeVisualizer</span>
          </button>

          {/* RIGHT SIDE: Grouped Saved Spaces, Profile & Session Controls */}
          <div className="no-scrollbar flex max-w-full min-w-0 items-center gap-2 overflow-x-auto py-0.5 sm:gap-3">
            {user ? (
              <>
                {/* Group 1: Saved Spaces & Vibe Memory Dock */}
                <nav
                  aria-label="Saved spaces"
                  className="flex shrink-0 items-center gap-0.5 rounded-full border border-white/[0.08] bg-white/[0.03] p-[3px] backdrop-blur-md"
                >
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => onOpenMemory("favorites")}
                    title="Open Favorites"
                    className={DOCK_ITEM_CLASS}
                  >
                    <Star className="h-3.5 w-3.5 text-zinc-400" />
                    <span className="hidden md:inline">Favorites</span>
                    <span className="tabular-nums text-zinc-400">{favoritesCount}</span>
                  </Button>

                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => onOpenMemory("history")}
                    title="Open Search History"
                    className={DOCK_ITEM_CLASS}
                  >
                    <Clock className="h-3.5 w-3.5 text-zinc-400" />
                    <span className="hidden md:inline">History</span>
                    <span className="tabular-nums text-zinc-400">{historyCount}</span>
                  </Button>

                  <span
                    aria-hidden="true"
                    className="mx-0.5 hidden h-3.5 w-px bg-white/10 sm:block"
                  />

                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => onOpenMemory("favorites")}
                    className={DOCK_ITEM_CLASS}
                  >
                    <Brain className="h-3.5 w-3.5 text-zinc-300" />
                    <span className="hidden sm:inline">Vibe Memory</span>
                  </Button>
                </nav>

                {/* Group 2: Account Profile & Session Action */}
                <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
                  <div
                    title={user.email}
                    className="flex h-8 shrink-0 items-center gap-2 rounded-full border border-white/[0.08] bg-zinc-900/60 pl-1.5 pr-2.5 text-[11px] font-medium text-zinc-200 backdrop-blur-md sm:h-9 sm:pr-3 sm:text-xs"
                  >
                    <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-white/15 bg-white/[0.08] text-[10px] font-semibold uppercase text-zinc-100 sm:h-6 sm:w-6 sm:text-[11px]">
                      {username.slice(0, 1)}
                    </span>
                    <span className="hidden max-w-[130px] truncate sm:inline">
                      {username}
                    </span>
                  </div>

                  <Button
                    type="button"
                    variant="ghost"
                    onClick={onLogout}
                    title="Log Out"
                    className="h-8 shrink-0 gap-1.5 rounded-full border border-transparent bg-transparent px-2.5 text-[11px] font-medium text-zinc-400 transition-colors hover:border-white/10 hover:bg-white/[0.05] hover:text-zinc-100 sm:h-9 sm:px-3 sm:text-xs"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    <span className="hidden sm:inline">Log Out</span>
                  </Button>
                </div>
              </>
            ) : (
              <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => onOpenAuth("view your Vibe Memory")}
                  className="h-8 shrink-0 gap-1.5 rounded-full border border-transparent bg-transparent px-2.5 text-[11px] font-medium text-zinc-300 transition-colors hover:border-white/10 hover:bg-white/[0.05] hover:text-white sm:h-9 sm:px-3 sm:text-xs"
                >
                  <Brain className="h-3.5 w-3.5 text-zinc-400" />
                  <span className="hidden sm:inline">Vibe Memory</span>
                </Button>

                <Button
                  type="button"
                  variant="outline"
                  onClick={() => onOpenAuth("access personalized features")}
                  className="h-8 shrink-0 gap-1.5 rounded-full border border-white/15 bg-white/[0.08] px-3 text-[11px] font-medium text-zinc-100 backdrop-blur-md transition-all duration-200 hover:border-white/25 hover:bg-white/[0.14] hover:text-white sm:h-9 sm:px-4 sm:text-xs"
                >
                  <KeyRound className="h-3.5 w-3.5 text-zinc-300" />
                  <span>Log In / Sign Up</span>
                </Button>
              </div>
            )}
          </div>
        </div>
      </MotionReveal>
    </header>
  );
}
