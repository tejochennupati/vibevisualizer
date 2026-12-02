"use client";

import * as React from "react";
import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { motion } from "framer-motion";
import {
  Eye,
  EyeOff,
  Film,
  KeyRound,
  Loader2,
  Sparkles,
  UserPlus,
} from "lucide-react";
import { useForm } from "react-hook-form";
import * as z from "zod";
import { loginWithEmail, signupWithEmail } from "../../lib/api";
import { cn } from "../../lib/utils";
import type { AuthUser } from "../../types/cinema";
import { Button } from "./button";
import { Checkbox } from "./checkbox";
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "./form";
import { Input } from "./input";

const authFormSchema = z.object({
  email: z.string().trim().email("Please enter a valid email address."),
  password: z
    .string()
    .min(6, "Password must be at least 6 characters long."),
  rememberMe: z.boolean(),
});

type AuthFormValues = z.infer<typeof authFormSchema>;

export interface AuthFormSplitScreenProps {
  reason?: string;
  defaultMode?: "login" | "signup";
  onAuthenticated: (user: AuthUser) => void;
  onCancel?: () => void;
  className?: string;
}

export function AuthFormSplitScreen({
  reason = "access personalized cinema discovery",
  defaultMode = "login",
  onAuthenticated,
  onCancel,
  className,
}: AuthFormSplitScreenProps) {
  const [mode, setMode] = useState<"login" | "signup">(defaultMode);
  const [showPassword, setShowPassword] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const form = useForm<AuthFormValues>({
    resolver: zodResolver(authFormSchema),
    defaultValues: {
      email: "",
      password: "",
      rememberMe: true,
    },
  });

  const isSubmitting = form.formState.isSubmitting;

  const handleModeSwitch = (nextMode: "login" | "signup") => {
    setMode(nextMode);
    setServerError(null);
    setStatusMessage(null);
  };

  const onSubmit = async (values: AuthFormValues) => {
    setServerError(null);
    setStatusMessage(null);
    try {
      const authUser =
        mode === "login"
          ? await loginWithEmail(values.email, values.password)
          : await signupWithEmail(values.email, values.password);
      setStatusMessage(
        mode === "login"
          ? "Authenticated! Loading your Vibe Memory..."
          : "Account created! Signing you in..."
      );
      onAuthenticated(authUser);
    } catch (err) {
      setServerError(
        err instanceof Error ? err.message : "Authentication failed."
      );
    }
  };

  return (
    <div
      className={cn(
        "grid w-full overflow-hidden rounded-3xl border border-white/10 bg-[#111318] shadow-2xl md:grid-cols-2",
        className
      )}
    >
      {/* Left Column: Auth Form */}
      <motion.div
        initial={{ opacity: 0, x: -12 }}
        animate={{ opacity: 1, x: 0 }}
        transition={{ duration: 0.25 }}
        className="flex flex-col justify-between p-6 sm:p-8"
      >
        <div>
          <div className="mb-6 flex items-center gap-2.5">
            <span className="text-xl" aria-hidden="true">
              🎬
            </span>
            <span className="text-lg font-extrabold tracking-tight text-[#f8fafc]">
              VibeVisualizer
            </span>
          </div>

          <h2 className="text-2xl font-extrabold tracking-tight text-white">
            {mode === "login" ? "Welcome back" : "Create your account"}
          </h2>
          <p className="mt-1.5 text-sm text-zinc-400">
            {mode === "login"
              ? `Sign in to ${reason}.`
              : `Join VibeVisualizer to ${reason}.`}
          </p>

          {/* Mode Toggle */}
          <div className="mt-5 grid grid-cols-2 gap-1.5 rounded-xl border border-white/10 bg-[#09090b] p-1">
            <button
              type="button"
              onClick={() => handleModeSwitch("login")}
              className={cn(
                "inline-flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold transition",
                mode === "login"
                  ? "bg-white text-[#09090b] shadow"
                  : "text-zinc-400 hover:text-white"
              )}
            >
              <KeyRound className="h-3.5 w-3.5" />
              Log In
            </button>
            <button
              type="button"
              onClick={() => handleModeSwitch("signup")}
              className={cn(
                "inline-flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold transition",
                mode === "signup"
                  ? "bg-white text-[#09090b] shadow"
                  : "text-zinc-400 hover:text-white"
              )}
            >
              <UserPlus className="h-3.5 w-3.5" />
              Sign Up
            </button>
          </div>

          <Form {...form}>
            <form
              onSubmit={form.handleSubmit(onSubmit)}
              className="mt-5 space-y-4"
              noValidate
            >
              <FormField
                control={form.control}
                name="email"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Email address</FormLabel>
                    <FormControl>
                      <Input
                        type="email"
                        autoComplete="email"
                        placeholder="cinephile@vibe.ai"
                        {...field}
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />

              <FormField
                control={form.control}
                name="password"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Password</FormLabel>
                    <FormControl>
                      <div className="relative">
                        <Input
                          type={showPassword ? "text" : "password"}
                          autoComplete={
                            mode === "login"
                              ? "current-password"
                              : "new-password"
                          }
                          placeholder="Min. 6 characters"
                          className="pr-10"
                          {...field}
                        />
                        <button
                          type="button"
                          onClick={() => setShowPassword((prev) => !prev)}
                          aria-label={
                            showPassword ? "Hide password" : "Show password"
                          }
                          className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 transition hover:text-white"
                        >
                          {showPassword ? (
                            <EyeOff className="h-4 w-4" />
                          ) : (
                            <Eye className="h-4 w-4" />
                          )}
                        </button>
                      </div>
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />

              <FormField
                control={form.control}
                name="rememberMe"
                render={({ field }) => (
                  <FormItem className="flex flex-row items-center gap-2 space-y-0 pt-0.5">
                    <FormControl>
                      <Checkbox
                        checked={field.value}
                        onCheckedChange={(checked) =>
                          field.onChange(Boolean(checked))
                        }
                      />
                    </FormControl>
                    <FormLabel className="cursor-pointer font-medium text-slate-400">
                      Keep my session active on this device
                    </FormLabel>
                  </FormItem>
                )}
              />

              {serverError && (
                <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                  {serverError}
                </div>
              )}

              {statusMessage && (
                <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
                  {statusMessage}
                </div>
              )}

              <Button
                type="submit"
                disabled={isSubmitting}
                className="w-full"
              >
                {isSubmitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    {mode === "login"
                      ? "Signing in..."
                      : "Creating account..."}
                  </>
                ) : mode === "login" ? (
                  "🔑 Log In Now"
                ) : (
                  "📝 Create Account"
                )}
              </Button>

              {onCancel && (
                <Button
                  type="button"
                  variant="outline"
                  onClick={onCancel}
                  className="w-full"
                >
                  Continue as Guest
                </Button>
              )}
            </form>
          </Form>
        </div>

        <p className="mt-6 text-center text-[11px] text-slate-500">
          Secured by Firebase Authentication &amp; UID-isolated Vibe Memory.
        </p>
      </motion.div>

      {/* Right Column: Atmospheric Dark-Cinema Visual Showcase */}
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ duration: 0.35, delay: 0.05 }}
        className="relative hidden flex-col justify-between overflow-hidden border-l border-white/10 bg-gradient-to-br from-[#18181b] via-[#111318] to-[#09090b] p-8 md:flex"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-16 -top-16 h-64 w-64 rounded-full bg-white/10 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-16 -left-12 h-64 w-64 rounded-full bg-zinc-700/20 blur-3xl"
        />

        <div className="relative z-10">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs font-semibold text-zinc-200">
            <Sparkles className="h-3.5 w-3.5 text-white" />
            Curated Film Discovery
          </span>

          <h3 className="mt-5 text-2xl font-extrabold leading-snug text-white">
            Find films by mood, lighting, score, and emotional resonance.
          </h3>
          <p className="mt-3 text-sm leading-relaxed text-zinc-300">
            Explore tailored recommendations, direct official YouTube trailers,
            and your personal Vibe Memory across Indian, Hollywood, and World
            Cinema.
          </p>
        </div>

        <div className="relative z-10 space-y-3">
          <div className="rounded-2xl border border-white/10 bg-black/40 p-4 backdrop-blur-md">
            <div className="flex items-center gap-2 text-xs font-bold text-[#f8fafc]">
              <Film className="h-4 w-4 text-white" />
              Personal Vibe Memory Sync
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-zinc-400">
              Save favorite films, revisit past mood searches, and keep your
              preferred aesthetic across every session.
            </p>
          </div>
          <div className="flex flex-wrap gap-2 text-[11px] text-zinc-400">
            <span className="rounded-full border border-white/10 bg-white/5 px-2.5 py-1">
              Rainy Night Thriller
            </span>
            <span className="rounded-full border border-white/10 bg-white/5 px-2.5 py-1">
              High-Octane Action
            </span>
            <span className="rounded-full border border-white/10 bg-white/5 px-2.5 py-1">
              Slow-Burn Drama
            </span>
          </div>
        </div>
      </motion.div>
    </div>
  );
}

