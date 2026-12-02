import type { Metadata } from "next";
import { Geist, Inter, JetBrains_Mono } from "next/font/google";
import { LiquidMetalShader } from "@/components/ui/liquid-metal-shader";
import { cn } from "@/lib/utils";
import "./globals.css";

const geist = Geist({ subsets: ["latin"], variable: "--font-sans" });

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
});

const jetbrainsMono = JetBrains_Mono({
  variable: "--font-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "VibeVisualizer — Film Discovery & Mood Curation",
  description:
    "Describe a mood, setting, or favorite film across Indian, Hollywood, and World Cinema.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={cn(
        "dark h-full antialiased",
        inter.variable,
        jetbrainsMono.variable,
        geist.variable,
        "font-sans"
      )}
    >
      <body className="relative isolate min-h-full flex flex-col bg-[#09090b] font-sans text-[#f8fafc] selection:bg-white/25 selection:text-white">
        <LiquidMetalShader
          baseColor="#060709"
          metalColor="#27272a"
          highlightColor="#f4f4f5"
          interactive={true}
          speed={0.5}
          distortion={0.65}
          className="pointer-events-none fixed inset-0 -z-10 h-full w-full opacity-75"
        />
        {children}
      </body>
    </html>
  );
}
