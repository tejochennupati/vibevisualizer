import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
});

const jetbrainsMono = JetBrains_Mono({
  variable: "--font-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "VibeVisualizer — AI Cinema Discovery Engine",
  description:
    "Discover cinema by pure emotion, mood, and aesthetic across Indian, Hollywood, and World Cinema — powered by FAISS, LangGraph, Groq AI, and TMDb.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${inter.variable} ${jetbrainsMono.variable} h-full antialiased dark`}>
      <body className="min-h-full flex flex-col font-sans text-[#f8fafc] selection:bg-[#6366f1]/40 selection:text-white">
        {children}
      </body>
    </html>
  );
}
