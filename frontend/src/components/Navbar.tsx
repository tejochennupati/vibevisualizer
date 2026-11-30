"use client";

import { Brain, History, LogIn, LogOut, Star } from "lucide-react";
import type { AuthUser } from "../types/cinema";

interface NavbarProps {
  user: AuthUser | null;
  favoritesCount: number;
  historyCount: number;
  onOpenAuth: (reason: string) => void;
  onLogout: () => void;
  onOpenMemory: (tab?: "favorites" | "history") => void;
}

export function Navbar({
  user,
  favoritesCount,
  historyCount,
  onOpenAuth,
  onLogout,
  onOpenMemory,
}: NavbarProps) {
  const username = user ? user.email.split("@")[0] : "";

  return (
    <header className="sticky top-0 z-50 border-b border-white/10 bg-[#090a0f]/85 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-3.5 sm:px-8">
        {/* TOP-LEFT USER PROFILE GATE */}
        <div className="flex flex-wrap items-center gap-2.5">
          {user ? (
            <>
              <div className="flex items-center gap-2 rounded-xl border border-white/10 bg-[#131520] px-3 py-1.5">
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-gradient-to-br from-[#6366f1] to-[#8b5cf6] text-xs font-bold text-white uppercase">
                  {username.slice(0, 1)}
                </span>
                <span className="text-sm font-semibold text-indigo-200">
                  {username}
                </span>
              </div>
              <button
                type="button"
                onClick={() => onOpenMemory("favorites")}
                className="hidden items-center gap-1.5 rounded-xl border border-white/10 bg-[#131520] px-2.5 py-1.5 text-xs font-semibold text-amber-300 transition hover:border-[#6366f1] sm:inline-flex"
              >
                <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
                {favoritesCount}
              </button>
              <button
                type="button"
                onClick={() => onOpenMemory("history")}
                className="hidden items-center gap-1.5 rounded-xl border border-white/10 bg-[#131520] px-2.5 py-1.5 text-xs font-semibold text-slate-300 transition hover:border-[#6366f1] sm:inline-flex"
              >
                <History className="h-3.5 w-3.5 text-indigo-400" />
                {historyCount}
              </button>
              <button
                type="button"
                onClick={onLogout}
                className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-[#131520] px-3 py-2 text-xs font-semibold text-slate-200 transition hover:-translate-y-0.5 hover:border-rose-400/60 hover:text-white"
              >
                <LogOut className="h-3.5 w-3.5" />
                Log Out
              </button>
            </>
          ) : (
            <button
              type="button"
              onClick={() => onOpenAuth("access personalized features")}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-br from-[#6366f1] to-[#8b5cf6] px-4 py-2 text-sm font-semibold text-white shadow-[0_4px_20px_rgba(99,102,241,0.35)] transition hover:-translate-y-0.5 hover:shadow-[0_6px_25px_rgba(139,92,246,0.55)]"
            >
              <LogIn className="h-4 w-4" />
              Log In / Sign Up
            </button>
          )}
        </div>

        {/* CENTER BRAND */}
        <div className="flex items-center gap-2 text-lg font-extrabold tracking-tight sm:text-xl">
          <span aria-hidden="true">🎬</span>
          <span className="bg-gradient-to-r from-[#818cf8] to-[#c084fc] bg-clip-text text-transparent">
            VibeVisualizer
          </span>
        </div>

        {/* RIGHT VIBE MEMORY BUTTON */}
        <div className="flex items-center">
          <button
            type="button"
            onClick={() =>
              user
                ? onOpenMemory("favorites")
                : onOpenAuth("view your Vibe Memory")
            }
            className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-[#131520] px-3.5 py-2 text-sm font-semibold text-slate-100 transition hover:-translate-y-0.5 hover:border-[#6366f1]"
          >
            <Brain className="h-4 w-4 text-[#a5b4fc]" />
            <span className="hidden sm:inline">Vibe Memory</span>
          </button>
        </div>
      </div>
    </header>
  );
}

