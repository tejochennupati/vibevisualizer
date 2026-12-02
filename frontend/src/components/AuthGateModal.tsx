"use client";

import { useState } from "react";
import { Eye, EyeOff, KeyRound, Loader2, Lock, UserPlus } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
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
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!email.trim() || password.length < 6) {
      setError("Please enter a valid email and a password of at least 6 characters.");
      return;
    }

    setLoading(true);
    try {
      const user =
        tab === "login"
          ? await loginWithEmail(email.trim(), password)
          : await signupWithEmail(email.trim(), password);
      onAuthenticated(user);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) {
          setTab("login");
          setEmail("");
          setPassword("");
          setShowPassword(false);
          setLoading(false);
          setError(null);
          onClose();
        }
      }}
    >
      <DialogContent className="rounded-2xl border border-white/10 bg-[#111114] p-6 text-[#f8fafc] shadow-2xl sm:max-w-md">
        <DialogHeader className="items-center text-center">
          <div className="mb-2 flex h-11 w-11 items-center justify-center rounded-2xl border border-white/15 bg-[#18181b] text-white">
            <Lock className="h-5 w-5" />
          </div>
          <DialogTitle className="text-xl font-bold text-[#f8fafc]">
            Login Required
          </DialogTitle>
          <DialogDescription className="text-sm text-[#a1a1aa]">
            Please log in or create an account to {reason || "access features"}.
          </DialogDescription>
        </DialogHeader>

        {/* Log In / Sign Up Switcher */}
        <div className="grid grid-cols-2 gap-1.5 rounded-xl border border-white/[0.09] bg-[#09090b] p-1">
          <button
            type="button"
            onClick={() => {
              setTab("login");
              setError(null);
            }}
            className={`inline-flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold transition ${
              tab === "login"
                ? "bg-white text-[#09090b]"
                : "text-[#a1a1aa] hover:text-white"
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
                ? "bg-white text-[#09090b]"
                : "text-[#a1a1aa] hover:text-white"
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
            className="h-10 w-full rounded-xl border border-white/10 bg-[#09090b] px-3.5 text-sm text-[#f8fafc] placeholder:text-[#71717a] focus:border-white/40 focus:outline-none"
          />

          <div className="relative">
            <input
              type={showPassword ? "text" : "password"}
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Password (min. 6 characters)"
              className="h-10 w-full rounded-xl border border-white/10 bg-[#09090b] px-3.5 pr-10 text-sm text-[#f8fafc] placeholder:text-[#71717a] focus:border-white/40 focus:outline-none"
            />
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-[#a1a1aa] hover:text-white"
            >
              {showPassword ? (
                <EyeOff className="h-4 w-4" />
              ) : (
                <Eye className="h-4 w-4" />
              )}
            </button>
          </div>

          {error && (
            <div className="rounded-xl border border-[#ef4444]/40 bg-[#ef4444]/10 px-3 py-2 text-xs text-red-200">
              {error}
            </div>
          )}

          <div className="space-y-2 pt-1">
            <Button
              type="submit"
              disabled={loading}
              className="h-10 w-full rounded-xl bg-white text-sm font-semibold text-[#09090b] hover:bg-[#e4e4e7]"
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
            </Button>

            <Button
              type="button"
              variant="outline"
              onClick={onClose}
              className="h-9 w-full rounded-xl border-white/10 bg-[#18181b] text-xs font-semibold text-[#a1a1aa] hover:border-white/25 hover:text-white"
            >
              Cancel
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
