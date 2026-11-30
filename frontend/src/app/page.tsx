"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { AuthGateModal } from "../components/AuthGateModal";
import { HeroVibeStage } from "../components/HeroVibeStage";
import { MovieCard } from "../components/MovieCard";
import { MovieDetailModal } from "../components/MovieDetailModal";
import { Navbar } from "../components/Navbar";
import { TargetHeroBanner } from "../components/TargetHeroBanner";
import { VibeMemoryDrawer } from "../components/VibeMemoryDrawer";
import {
  addUserHistory,
  clearUserFavorites,
  clearUserHistory,
  deleteUserHistoryItem,
  discoverMovies,
  fetchMovieDetail,
  fetchTrendingMovies,
  fetchUserMemory,
  toggleUserFavorite,
  updateUserPreference,
} from "../lib/api";
import {
  INDUSTRY_OPTIONS,
  LANGUAGE_OPTIONS,
  type AuthUser,
  type MovieDetailResponse,
  type MovieItem,
  type SearchMode,
  type UserMemory,
} from "../types/cinema";

const AUTH_STORAGE_KEY = "vibevisualizer_auth_user";
const EMPTY_MEMORY: UserMemory = {
  favorites: [],
  history: [],
  vibe_preference: "All Vibes",
};

export default function HomePage() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [memory, setMemory] = useState<UserMemory>(EMPTY_MEMORY);

  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<SearchMode>("vibe");
  const [language, setLanguage] = useState<string>(LANGUAGE_OPTIONS[0]);
  const [industry, setIndustry] = useState<string>(INDUSTRY_OPTIONS[0]);

  const [movies, setMovies] = useState<MovieItem[]>([]);
  const [targetMovie, setTargetMovie] = useState<MovieItem | null>(null);
  const [targetTrailerUrl, setTargetTrailerUrl] = useState<string | null>(null);
  const [lastQuery, setLastQuery] = useState("");
  const [pipelineSteps, setPipelineSteps] = useState<string[]>([]);

  const [isLoadingGrid, setIsLoadingGrid] = useState(true);
  const [isSearching, setIsSearching] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  // Modals & Drawers
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authReason, setAuthReason] = useState("access personalized features");

  const [detailOpen, setDetailOpen] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailData, setDetailData] = useState<MovieDetailResponse | null>(null);
  const [detailFallbackMovie, setDetailFallbackMovie] =
    useState<MovieItem | null>(null);

  const [memoryOpen, setMemoryOpen] = useState(false);
  const [memoryTab, setMemoryTab] = useState<"favorites" | "history">(
    "favorites"
  );

  const savedIds = useMemo(
    () => new Set(memory.favorites.map((m) => m.id)),
    [memory.favorites]
  );

  const openAuthModal = useCallback((reason: string) => {
    setAuthReason(reason);
    setAuthModalOpen(true);
  }, []);

  const handleLogout = useCallback(() => {
    setUser(null);
    setMemory(EMPTY_MEMORY);
    setMemoryOpen(false);
    try {
      localStorage.removeItem(AUTH_STORAGE_KEY);
    } catch {
      // ignore storage errors
    }
  }, []);

  const syncMemory = useCallback(
    async (activeUser: AuthUser) => {
      try {
        const mem = await fetchUserMemory(activeUser);
        setMemory(mem);
      } catch (err) {
        if (err instanceof Error && err.message.toLowerCase().includes("expired")) {
          handleLogout();
        }
      }
    },
    [handleLogout]
  );

  // Restore user session & load guest trending feed on mount
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const saved = localStorage.getItem(AUTH_STORAGE_KEY);
        if (saved) {
          const parsed = JSON.parse(saved) as AuthUser;
          if (!cancelled && parsed?.idToken && parsed?.localId) {
            setUser(parsed);
            void syncMemory(parsed);
          }
        }
      } catch {
        // ignore invalid stored session
      }

      try {
        const trending = await fetchTrendingMovies("All Languages");
        if (!cancelled) {
          setMovies(trending);
        }
      } catch (err) {
        if (!cancelled) {
          setErrorBanner(
            err instanceof Error
              ? err.message
              : "Could not reach VibeVisualizer backend."
          );
        }
      } finally {
        if (!cancelled) setIsLoadingGrid(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [syncMemory]);

  const handleAuthenticated = useCallback(
    (authUser: AuthUser) => {
      setUser(authUser);
      try {
        localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(authUser));
      } catch {
        // ignore storage errors
      }
      void syncMemory(authUser);
    },
    [syncMemory]
  );

  const executeSearch = useCallback(
    async (overrideQuery?: string) => {
      const activeQuery = (overrideQuery ?? query).trim();
      if (!user) {
        openAuthModal("explore AI vibe recommendations");
        return;
      }
      if (!activeQuery) {
        setErrorBanner("Please enter a mood description or movie title first.");
        return;
      }

      setErrorBanner(null);
      setIsSearching(true);
      setIsLoadingGrid(true);
      setLastQuery(activeQuery);

      try {
        const [discoverRes] = await Promise.all([
          discoverMovies({
            query: activeQuery,
            mode,
            language,
            industry,
            vibe_preference: memory.vibe_preference,
            limit: 12,
          }),
          addUserHistory(user, activeQuery)
            .then((updated) => setMemory(updated))
            .catch(() => undefined),
        ]);

        setTargetMovie(discoverRes.target_movie);
        setTargetTrailerUrl(discoverRes.target_trailer_url);
        setMovies(discoverRes.recommendations);
        setPipelineSteps(discoverRes.pipeline_steps);
      } catch (err) {
        setErrorBanner(
          err instanceof Error ? err.message : "Discovery search failed."
        );
      } finally {
        setIsSearching(false);
        setIsLoadingGrid(false);
      }
    },
    [query, user, mode, language, industry, memory.vibe_preference, openAuthModal]
  );

  const handleOpenDetails = useCallback(
    async (movie: MovieItem) => {
      if (!user) {
        openAuthModal("watch trailers & movie details");
        return;
      }
      setDetailFallbackMovie(movie);
      setDetailData(null);
      setDetailOpen(true);
      setDetailLoading(true);
      try {
        const data = await fetchMovieDetail(movie.id, language, industry);
        setDetailData(data);
      } catch (err) {
        setErrorBanner(
          err instanceof Error ? err.message : "Failed to load movie details."
        );
      } finally {
        setDetailLoading(false);
      }
    },
    [user, language, industry, openAuthModal]
  );

  const handleToggleSave = useCallback(
    async (movie: MovieItem) => {
      if (!user) {
        openAuthModal("save movies to your favorites");
        return;
      }
      try {
        const updated = await toggleUserFavorite(user, movie);
        setMemory(updated);
      } catch (err) {
        setErrorBanner(
          err instanceof Error ? err.message : "Could not update favorites."
        );
      }
    },
    [user, openAuthModal]
  );

  return (
    <div className="flex min-h-screen flex-col">
      <Navbar
        user={user}
        favoritesCount={memory.favorites.length}
        historyCount={memory.history.length}
        onOpenAuth={openAuthModal}
        onLogout={handleLogout}
        onOpenMemory={(tab = "favorites") => {
          setMemoryTab(tab);
          setMemoryOpen(true);
        }}
      />

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 pb-16 sm:px-8">
        <HeroVibeStage
          query={query}
          mode={mode}
          language={language}
          industry={industry}
          isSearching={isSearching}
          pipelineSteps={pipelineSteps}
          onQueryChange={setQuery}
          onModeChange={setMode}
          onLanguageChange={setLanguage}
          onIndustryChange={setIndustry}
          onSubmitSearch={executeSearch}
        />

        {errorBanner && (
          <div className="mx-auto mt-6 max-w-4xl rounded-2xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
            ⚠️ {errorBanner}
          </div>
        )}

        <div className="mt-10">
          {targetMovie && (
            <TargetHeroBanner
              movie={targetMovie}
              trailerUrl={targetTrailerUrl}
              isSaved={savedIds.has(targetMovie.id)}
              onToggleSave={handleToggleSave}
            />
          )}

          <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-xl font-extrabold text-white sm:text-2xl">
              {targetMovie
                ? `🍿 Movies Matching Vibe of '${targetMovie.title}'`
                : lastQuery
                  ? `🍿 Vibe Matches for '${lastQuery}'`
                  : "🔥 Trending & Vibe-Matched Cinema"}
            </h2>
            <span className="text-xs text-slate-400">
              {user
                ? `${movies.length} films curated`
                : "Guest Preview • Click Details or Save to unlock"}
            </span>
          </div>

          {isLoadingGrid ? (
            <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4">
              {Array.from({ length: 8 }).map((_, idx) => (
                <div
                  key={idx}
                  className="h-[440px] animate-pulse rounded-2xl border border-white/10 bg-[#131520]/80"
                />
              ))}
            </div>
          ) : movies.length > 0 ? (
            <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4">
              {movies.map((movie) => (
                <MovieCard
                  key={movie.id}
                  movie={movie}
                  isSaved={savedIds.has(movie.id)}
                  onOpenDetails={handleOpenDetails}
                  onToggleSave={handleToggleSave}
                />
              ))}
            </div>
          ) : (
            <div className="rounded-2xl border border-white/10 bg-[#131520] p-10 text-center text-sm text-slate-400">
              No movies matched those exact criteria. Try broadening your
              language or region filter!
            </div>
          )}
        </div>
      </main>

      <AuthGateModal
        isOpen={authModalOpen}
        reason={authReason}
        onClose={() => setAuthModalOpen(false)}
        onAuthenticated={handleAuthenticated}
      />

      <MovieDetailModal
        isOpen={detailOpen}
        isLoading={detailLoading}
        detail={detailData}
        fallbackMovie={detailFallbackMovie}
        savedIds={savedIds}
        onClose={() => setDetailOpen(false)}
        onSelectMovie={handleOpenDetails}
        onToggleSave={handleToggleSave}
      />

      <VibeMemoryDrawer
        isOpen={memoryOpen}
        activeTab={memoryTab}
        memory={memory}
        onTabChange={setMemoryTab}
        onClose={() => setMemoryOpen(false)}
        onChangePreference={async (pref) => {
          if (!user) return;
          try {
            const updated = await updateUserPreference(user, pref);
            setMemory(updated);
          } catch {
            setMemory((prev) => ({ ...prev, vibe_preference: pref }));
          }
        }}
        onSelectMovie={handleOpenDetails}
        onRemoveFavorite={handleToggleSave}
        onClearFavorites={async () => {
          if (!user) return;
          const updated = await clearUserFavorites(user);
          setMemory(updated);
        }}
        onRerunHistoryQuery={(pastQuery) => {
          setQuery(pastQuery);
          void executeSearch(pastQuery);
        }}
        onDeleteHistoryItem={async (idx) => {
          if (!user) return;
          const updated = await deleteUserHistoryItem(user, idx);
          setMemory(updated);
        }}
        onClearHistory={async () => {
          if (!user) return;
          const updated = await clearUserHistory(user);
          setMemory(updated);
        }}
      />
    </div>
  );
}
