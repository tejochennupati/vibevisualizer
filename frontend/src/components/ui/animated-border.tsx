"use client";

import * as React from "react";
import { useEffect, useRef, useState } from "react";
import { useInView } from "@/components/ui/animated-border-utils/use-in-view";
import { cn } from "@/lib/utils";

export interface AnimatedBorderProps {
  children: React.ReactNode;
  className?: string;
  innerClassName?: string;
  borderWidth?: number;
  duration?: number;
  lightColor?: string;
  lightIntensity?: number;
  arcAngle?: number;
}

/**
 * Pill/card border wrapper with a subtle viewport-paused conic light sweep
 * that respects prefers-reduced-motion and preserves inner border radius via rounded-[inherit].
 */
export function AnimatedBorder({
  children,
  className,
  innerClassName,
  borderWidth = 1,
  duration = 8,
  lightColor = "rgba(244, 244, 245, 0.85)",
  lightIntensity = 0.65,
  arcAngle = 72,
}: AnimatedBorderProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const isInView = useInView(containerRef, { threshold: 0.05 });
  const [prefersReducedMotion, setPrefersReducedMotion] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return;
    }
    const mediaQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    const syncPreference = () => setPrefersReducedMotion(mediaQuery.matches);
    const rafId = requestAnimationFrame(syncPreference);

    mediaQuery.addEventListener("change", syncPreference);
    return () => {
      cancelAnimationFrame(rafId);
      mediaQuery.removeEventListener("change", syncPreference);
    };
  }, []);

  const shouldAnimate = isInView && !prefersReducedMotion;
  const clampedAngle = Math.max(20, Math.min(180, arcAngle));

  return (
    <div
      ref={containerRef}
      style={{ padding: borderWidth }}
      className={cn(
        "relative rounded-full bg-white/[0.12] transition-colors duration-200 focus-within:bg-white/25",
        className
      )}
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 overflow-hidden rounded-[inherit]"
      >
        <div
          style={{
            background: `conic-gradient(from 0deg, transparent 0deg, transparent ${360 - clampedAngle}deg, ${lightColor} ${360 - clampedAngle / 2}deg, transparent 360deg)`,
            opacity: shouldAnimate ? lightIntensity : 0,
            animation: shouldAnimate
              ? `animated-border-spin ${duration}s linear infinite`
              : "none",
          }}
          className="absolute left-1/2 top-1/2 aspect-square w-[160%] min-w-[520px] -translate-x-1/2 -translate-y-1/2 transition-opacity duration-300"
        />
      </div>

      <div
        className={cn(
          "relative z-10 w-full rounded-[inherit] bg-zinc-950/85 backdrop-blur-xl",
          innerClassName
        )}
      >
        {children}
      </div>
    </div>
  );
}

