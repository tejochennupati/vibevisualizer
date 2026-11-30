"use client";

import { useState } from "react";
import { KeyRound, Loader2, Lock, UserPlus, X } from "lucide-react";
import { loginWithEmail, signupWithEmail } from "../lib/api";
import type { AuthUser } from "../types/cinema";

interface AuthGateModalProps {
  isOpen: boolean;
  reason: string;
  onClose: () => void;
  onAuthenticated: (user: AuthUser) => void;
}

export function AuthGateModal({
  isOpen,
  reason,
  onClose,
  onAuthenticated,
}: AuthGateModalProps) {
  const [tab, setTab] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    if (!email.trim() || password.length < 6) {
      setError("Please enter a valid email and a password of at least 6 characters.");
      return;
    }

    setLoading(true);
    try {
      if (tab === "login") {
        const user = await loginWithEmail(email.trim(), password);
        onAuthenticated(user);
        onClose();
      } else {
        const user = await signupWithEmail(email.trim(), password);
        setSuccessMsg("Account created! Signing you in...");
        onAuthenticated(user);
        onClose();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-md"
      role="dialog"
      aria-modal="true"
    >
      <div className="relative w-full max-w-md rounded-2xl border border-white/10 bg-[#161926] p-6 shadow-2xl">
        <button
          type="button"
          onClick={onClose}
          aria-label="Close login modal"
          className="absolute right-4 top-4 rounded-lg p-1.5 text-slate-400 transition hover:bg-white/5 hover:text-white"
        >
          <X className="h-4 w-4" />
        </button>

        <div className="mb-5 text-center">
          <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-br from-[#6366f1]/25 to-[#8b5cf6]/25 text-indigo-300">
            <Lock className="h-5 w-5" />
          </div>
          <h3 className="text-xl font-bold text-white">Login Required</h3>
          <p className="mt-1 text-sm text-slate-400">
            Please log in or create an account to {reason || "access features"}.
          </p>
        </div>

        {/* Modular Auth Tabs */}
        <div className="mb-4 grid grid-cols-2 gap-1.5 rounded-xl border border-white/10 bg-[#0d0f18] p-1">
          <button
            type="button"
            onClick={() => {
              setTab("login");
              setError(null);
            }}
            className={`inline-flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold transition ${
              tab === "login"
                ? "bg-[#6366f1] text-white"
                : "text-slate-400 hover:text-white"
            }`}
          >
            <KeyRound className="h-3.5 w-3.5" />
            Log In
          </button>
          <button
            type="button"
            onClick={() => {
              setTab("signup");
              setError(null);
            }}
            className={`inline-flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold transition ${
              tab === "signup"
                ? "bg-[#6366f1] text-white"
                : "text-slate-400 hover:text-white"
            }`}
          >
            <UserPlus className="h-3.5 w-3.5" />
            Sign Up
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="cinephile@vibe.ai"
            className="w-full rounded-xl border border-white/10 bg-[#0d0f18] px-3.5 py-2.5 text-sm text-white placeholder:text-slate-500 focus:border-[#6366f1] focus:outline-none"
          />
          <input
            type="password"
            required
            minLength={6}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password (min. 6 characters)"
            className="w-full rounded-xl border border-white/10 bg-[#0d0f18] px-3.5 py-2.5 text-sm text-white placeholder:text-slate-500 focus:border-[#6366f1] focus:outline-none"
          />

          {error && (
            <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              {error}
            </div>
          )}
          {successMsg && (
            <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
              {successMsg}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-br from-[#6366f1] to-[#8b5cf6] py-2.5 text-sm font-semibold text-white shadow-[0_4px_20px_rgba(99,102,241,0.35)] transition hover:shadow-[0_6px_25px_rgba(139,92,246,0.55)] disabled:opacity-60"
          >
            {loading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                {tab === "login" ? "Signing in..." : "Creating account..."}
              </>
            ) : tab === "login" ? (
              "🔑 Log In Now"
            ) : (
              "📝 Create Account"
            )}
          </button>

          <button
            type="button"
            onClick={onClose}
            className="w-full rounded-xl border border-white/10 bg-[#131520] py-2.5 text-xs font-semibold text-slate-300 transition hover:border-white/25 hover:text-white"
          >
            Cancel
          </button>
        </form>
      </div>
    </div>
  );
}

