"use client";

export function CinemaStageBackdrop() {
  return (
    <div
      className="pointer-events-none fixed inset-0 -z-10 overflow-hidden bg-[#09090b]"
      aria-hidden="true"
    >
      {/* Overhead Projector Spotlight Glow (Crimson + Subtle Warm Gold) */}
      <div
        className="cinema-spotlight-glow absolute -top-28 left-1/2 h-[540px] w-[1100px] rounded-full blur-3xl"
        style={{
          background:
            "radial-gradient(ellipse at 50% 28%, rgba(225, 29, 72, 0.14) 0%, rgba(234, 179, 8, 0.04) 42%, transparent 74%)",
        }}
      />

      {/* Ambient Side Vignette */}
      <div
        className="absolute inset-0"
        style={{
          background:
            "radial-gradient(circle at 50% 35%, transparent 35%, rgba(4, 5, 8, 0.85) 100%)",
        }}
      />

      {/* 3D Perspective Theater Floor Grid */}
      <div
        className="absolute inset-x-0 bottom-0 h-[44vh] overflow-hidden"
        style={{
          perspective: "1000px",
          maskImage:
            "linear-gradient(to top, rgba(0, 0, 0, 0.78) 0%, rgba(0, 0, 0, 0.28) 55%, transparent 100%)",
          WebkitMaskImage:
            "linear-gradient(to top, rgba(0, 0, 0, 0.78) 0%, rgba(0, 0, 0, 0.28) 55%, transparent 100%)",
        }}
      >
        <div
          className="cinema-floor-grid absolute -inset-x-32 -bottom-24 h-[140%]"
          style={{
            transform: "rotateX(72deg)",
            transformOrigin: "bottom center",
          }}
        />
      </div>
    </div>
  );
}

