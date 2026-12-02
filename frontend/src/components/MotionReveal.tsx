"use client";

import * as React from "react";
import { motion, useReducedMotion } from "framer-motion";

interface MotionRevealProps {
  children: React.ReactNode;
  delay?: number;
  y?: number;
  duration?: number;
  blur?: number;
  viewport?: boolean;
  className?: string;
}

export function MotionReveal({
  children,
  delay = 0,
  y = 18,
  duration = 0.65,
  blur = 6,
  viewport = false,
  className,
}: MotionRevealProps) {
  const prefersReducedMotion = useReducedMotion();

  if (prefersReducedMotion) {
    return <div className={className}>{children}</div>;
  }

  const initial = { opacity: 0, y, filter: `blur(${blur}px)` };
  const target = { opacity: 1, y: 0, filter: "blur(0px)" };
  const transition = {
    duration,
    delay,
    ease: [0.22, 1, 0.36, 1] as const,
  };

  if (viewport) {
    return (
      <motion.div
        initial={initial}
        whileInView={target}
        viewport={{ once: true, amount: 0.12 }}
        transition={transition}
        className={className}
      >
        {children}
      </motion.div>
    );
  }

  return (
    <motion.div
      initial={initial}
      animate={target}
      transition={transition}
      className={className}
    >
      {children}
    </motion.div>
  );
}

