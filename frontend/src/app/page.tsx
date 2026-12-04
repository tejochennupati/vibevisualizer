"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AuthGateModal } from "../components/AuthGateModal";
import { HeroVibeStage } from "../components/HeroVibeStage";
import { MotionReveal } from "../components/MotionReveal";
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
  fetchLocalCatalogFallback,
  fetchMovieDetail,
  fetchTrendingFeedWithFallback,
  fetchUserMemory,
  isBackendConnectionError,
  refreshAuthSession,
  removeUserFavorite,
  saveUserFavorite,
  updateUserPreference,
  warmUpBackend,
} from "../lib/api";
import { curateMovieFeed } from "../lib/curate";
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
  const [targetEmbedUrl, setTargetEmbedUrl] = useState<string | null>(null);
  const [targetVideoId, setTargetVideoId] = useState<string | null>(null);
  const [lastQuery, setLastQuery] = useState("");
  const [lastSearchMode, setLastSearchMode] = useState<SearchMode>("vibe");

  const [isLoadingGrid, setIsLoadingGrid] = useState(true);
  const [isSearching, setIsSearching] = useState(false);
  const [isResultsInView, setIsResultsInView] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const toastTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const resultsRef = useRef<HTMLDivElement | null>(null);
  const userScrolledDuringSearchRef = useRef(false);
  const searchAbortRef = useRef<AbortController | null>(null);
  const reservePoolRef = useRef<MovieItem[]>([]);
  const failedPosterIdsRef = useRef<Set<number>>(new Set());
  const displayLimitRef = useRef<number>(20);

  const applyPoolWithReserve = useCallback(
    (pool: MovieItem[], targetCount: number) => {
      const cleanPool = pool.filter(
        (m) => !failedPosterIdsRef.current.has(m.id)
      );
      displayLimitRef.current = targetCount;
      reservePoolRef.current = cleanPool.slice(targetCount);
      setMovies(cleanPool.slice(0, targetCount));
    },
    []
  );

  const handlePosterError = useCallback((failedId: number) => {
    failedPosterIdsRef.current.add(failedId);
    setMovies((prev) => {
      const remaining = prev.filter((m) => m.id !== failedId);
      if (remaining.length === prev.length) {
        return prev;
      }
      const visibleIds = new Set(remaining.map((m) => m.id));
      const nextReserve: MovieItem[] = [];
      const promoted: MovieItem[] = [];
      for (const candidate of reservePoolRef.current) {
        if (
          failedPosterIdsRef.current.has(candidate.id) ||
          visibleIds.has(candidate.id)
        ) {
          continue;
        }
        if (remaining.length + promoted.length < displayLimitRef.current) {
          promoted.push(candidate);
          visibleIds.add(candidate.id);
        } else {
          nextReserve.push(candidate);
        }
      }
      reservePoolRef.current = nextReserve;
      return [...remaining, ...promoted];
    });
  }, []);

  // Modals & Drawers
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authReason, setAuthReason] = useState("access personalized features");

  // Multi-Level Navigation Stack for MovieDetailModal
  const [movieHistoryStack, setMovieHistoryStack] = useState<MovieItem[]>([]);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailCache, setDetailCache] = useState<
    Record<number, MovieDetailResponse>
  >({});

  const [memoryOpen, setMemoryOpen] = useState(false);
  const [memoryTab, setMemoryTab] = useState<"favorites" | "history">(
    "favorites"
  );

  const savedIds = useMemo(
    () => new Set(memory.favorites.map((m) => m.id)),
    [memory.favorites]
  );

  const showToast = useCallback((message: string) => {
    setToastMsg(message);
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    toastTimerRef.current = setTimeout(() => setToastMsg(null), 2800);
  }, []);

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
    showToast("Signed out cleanly.");
  }, [showToast]);

  const syncMemory = useCallback(
    async (activeUser: AuthUser) => {
      try {
        const mem = await fetchUserMemory(activeUser);
        setMemory(mem);
      } catch (err) {
        const msg = err instanceof Error ? err.message.toLowerCase() : "";
        if (msg.includes("expired") || msg.includes("unauthorized") || msg.includes("401")) {
          if (activeUser.refreshToken) {
            try {
              const refreshed = await refreshAuthSession(activeUser.refreshToken);
              setUser(refreshed);
              localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(refreshed));
              const mem = await fetchUserMemory(refreshed);
              setMemory(mem);
              return;
            } catch {
              // Refresh failed — fall through to clean sign-out
            }
          }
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
        const { movies: trending, isFallback } =
          await fetchTrendingFeedWithFallback("All Languages", 28);
        if (!cancelled) {
          applyPoolWithReserve(trending, 20);
          if (isFallback) {
            void warmUpBackend();
          }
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
  }, [syncMemory, applyPoolWithReserve]);

  const handleAuthenticated = useCallback(
    (authUser: AuthUser) => {
      setUser(authUser);
      try {
        localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(authUser));
      } catch {
        // ignore storage errors
      }
      void syncMemory(authUser);
      showToast(`👋 Welcome back, ${authUser.email.split("@")[0]}!`);
    },
    [syncMemory, showToast]
  );

  const scrollToResults = useCallback(() => {
    const el = resultsRef.current;
    if (!el || typeof window === "undefined") return;
    const prefersReduced = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;
    el.scrollIntoView({
      behavior: prefersReduced ? "auto" : "smooth",
      block: "start",
    });
  }, []);

  useEffect(() => {
    const el = resultsRef.current;
    if (!el) return;

    if (typeof IntersectionObserver === "undefined") {
      const id = requestAnimationFrame(() => setIsResultsInView(true));
      return () => cancelAnimationFrame(id);
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        setIsResultsInView(entry.isIntersecting);
      },
      {
        root: null,
        rootMargin: "-64px 0px -8% 0px",
        threshold: 0,
      }
    );

    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const executeSearch = useCallback(
    async (overrideQuery?: string, overrideMode?: SearchMode) => {
      const activeQuery = (overrideQuery ?? query).trim();
      const activeMode = overrideMode ?? mode;
      if (!user) {
        openAuthModal("explore vibe recommendations");
        return;
      }
      if (!activeQuery) {
        setStatusNotice("Please enter a mood description or movie title first.");
        return;
      }
      const alnumOnly = activeQuery.replace(/[^\p{L}\p{N}]/gu, "");
      if (!alnumOnly) {
        setStatusNotice(
          "Try entering a movie title or mood keywords like 'dark sci-fi noir' or 'KGF'."
        );
        return;
      }
      if (activeMode === "vibe" && alnumOnly.length < 2) {
        setStatusNotice(
          "Please enter at least 2 characters for vibe search, or click a mood pill above."
        );
        return;
      }

      searchAbortRef.current?.abort();
      const controller = new AbortController();
      searchAbortRef.current = controller;

      setErrorBanner(null);
      setStatusNotice(null);
      failedPosterIdsRef.current.clear();
      setIsSearching(true);
      setIsLoadingGrid(true);
      setLastQuery(activeQuery);
      setLastSearchMode(activeMode);
      setTargetMovie(null);
      setTargetTrailerUrl(null);
      setTargetEmbedUrl(null);
      setTargetVideoId(null);

      userScrolledDuringSearchRef.current = false;
      const markUserScrolled = () => {
        userScrolledDuringSearchRef.current = true;
      };
      if (typeof window !== "undefined") {
        window.addEventListener("wheel", markUserScrolled, {
          passive: true,
          once: true,
        });
        window.addEventListener("touchmove", markUserScrolled, {
          passive: true,
          once: true,
        });
        requestAnimationFrame(() => {
          scrollToResults();
        });
      }

      try {
        const [discoverRes] = await Promise.all([
          discoverMovies(
            {
              query: activeQuery,
              mode: activeMode,
              language,
              industry,
              vibe_preference: memory.vibe_preference,
              limit: 28,
            },
            { signal: controller.signal, timeoutMs: 55000, user }
          ),
          addUserHistory(user, activeQuery, activeMode)
            .then((updated) => setMemory(updated))
            .catch(() => undefined),
        ]);

        if (searchAbortRef.current !== controller || controller.signal.aborted) {
          return;
        }

        setTargetMovie(discoverRes.target_movie);
        setTargetTrailerUrl(discoverRes.target_trailer_url);
        setTargetEmbedUrl(discoverRes.target_embed_url);
        setTargetVideoId(discoverRes.target_video_id);
        const excludedTargetId = discoverRes.target_movie?.id;
        const excludedTargetTitle = discoverRes.target_movie?.title
          ?.trim()
          .toLowerCase();
        const dedupedRecs = discoverRes.recommendations.filter((rec) => {
          if (excludedTargetId && rec.id === excludedTargetId) return false;
          if (
            excludedTargetTitle &&
            rec.title.trim().toLowerCase() === excludedTargetTitle &&
            rec.year === discoverRes.target_movie?.year
          ) {
            return false;
          }
          return true;
        });
        const curatedPool = curateMovieFeed(dedupedRecs, {
          limit: 28,
          isUserSearch: true,
          query: activeQuery,
          pinnedTitleQuery:
            activeMode === "title" && !discoverRes.target_movie
              ? activeQuery
              : undefined,
        });
        applyPoolWithReserve(curatedPool, 20);
        if (discoverRes.status_note) {
          if (curatedPool.length > 0) {
            setStatusNotice(discoverRes.status_note);
          } else {
            setErrorBanner(discoverRes.status_note);
          }
        }
      } catch (err) {
        if (
          controller.signal.aborted &&
          err instanceof Error &&
          err.name === "AbortError"
        ) {
          return;
        }
        if (isBackendConnectionError(err)) {
          const fallbackItems = await fetchLocalCatalogFallback({
            language,
            query: activeQuery,
            mode: activeMode,
            limit: 28,
          });
          const curatedFallback = curateMovieFeed(fallbackItems, {
            limit: 28,
            isUserSearch: true,
            query: activeQuery,
            pinnedTitleQuery: activeMode === "title" ? activeQuery : undefined,
          });
          if (curatedFallback.length > 0) {
            applyPoolWithReserve(curatedFallback, 20);
            return;
          }
        }
        setErrorBanner(
          err instanceof Error ? err.message : "Discovery search failed."
        );
      } finally {
        if (typeof window !== "undefined") {
          window.removeEventListener("wheel", markUserScrolled);
          window.removeEventListener("touchmove", markUserScrolled);
        }
        if (searchAbortRef.current === controller) {
          searchAbortRef.current = null;
          setIsSearching(false);
          setIsLoadingGrid(false);
          if (
            typeof window !== "undefined" &&
            !userScrolledDuringSearchRef.current
          ) {
            requestAnimationFrame(() => {
              const el = resultsRef.current;
              if (!el) return;
              const rect = el.getBoundingClientRect();
              if (rect.top > window.innerHeight * 0.35 || rect.top < 0) {
                scrollToResults();
              }
            });
          }
        }
      }
    },
    [
      query,
      user,
      mode,
      language,
      industry,
      memory.vibe_preference,
      openAuthModal,
      scrollToResults,
      applyPoolWithReserve,
    ]
  );

  const loadMovieIntoDetailCache = useCallback(
    async (movie: MovieItem) => {
      if (detailCache[movie.id]) return;
      setDetailLoading(true);
      try {
        const data = await fetchMovieDetail(movie.id, language, industry, user);
        setDetailCache((prev) => ({ ...prev, [movie.id]: data }));
      } catch (err) {
        if (isBackendConnectionError(err)) {
          const fallbackSimilar = movies
            .filter((m) => m.id !== movie.id)
            .slice(0, 4);
          setDetailCache((prev) => ({
            ...prev,
            [movie.id]: {
              movie,
              trailer_url: null,
              youtube_embed_url: null,
              video_id: null,
              similar_movies: fallbackSimilar,
            },
          }));
        } else {
          setErrorBanner(
            err instanceof Error ? err.message : "Failed to load movie details."
          );
        }
      } finally {
        setDetailLoading(false);
      }
    },
    [detailCache, language, industry, user, movies]
  );

  const handleOpenFromGrid = useCallback(
    async (movie: MovieItem) => {
      if (!user) {
        openAuthModal("watch trailers & movie details");
        return;
      }
      setMovieHistoryStack([movie]);
      await loadMovieIntoDetailCache(movie);
    },
    [user, openAuthModal, loadMovieIntoDetailCache]
  );

  const handlePushMovie = useCallback(
    async (movie: MovieItem) => {
      if (!user) {
        openAuthModal("watch trailers & movie details");
        return;
      }
      setMovieHistoryStack((prev) => [...prev, movie]);
      await loadMovieIntoDetailCache(movie);
    },
    [user, openAuthModal, loadMovieIntoDetailCache]
  );

  const handleBackInModal = useCallback(() => {
    setMovieHistoryStack((prev) =>
      prev.length > 1 ? prev.slice(0, -1) : prev
    );
  }, []);

  const handleCloseModal = useCallback(() => {
    setMovieHistoryStack([]);
  }, []);

  const handleResetHome = useCallback(async () => {
    setQuery("");
    setMode("vibe");
    setLanguage(LANGUAGE_OPTIONS[0]);
    setIndustry(INDUSTRY_OPTIONS[0]);
    setTargetMovie(null);
    setTargetTrailerUrl(null);
    setTargetEmbedUrl(null);
    setTargetVideoId(null);
    setLastQuery("");
    setErrorBanner(null);
    setStatusNotice(null);
    failedPosterIdsRef.current.clear();
    setMovieHistoryStack([]);
    setIsLoadingGrid(true);
    try {
      const { movies: trending } =
        await fetchTrendingFeedWithFallback("All Languages", 28);
      applyPoolWithReserve(trending, 20);
    } catch (err) {
      setErrorBanner(
        err instanceof Error
          ? err.message
          : "Could not reach VibeVisualizer backend."
      );
    } finally {
      setIsLoadingGrid(false);
    }
  }, [applyPoolWithReserve]);

  const handleToggleSave = useCallback(
    async (movie: MovieItem) => {
      if (!user) {
        openAuthModal("save movies to your favorites");
        return;
      }
      const alreadySaved = savedIds.has(movie.id);
      try {
        const updated = alreadySaved
          ? await removeUserFavorite(user, movie.id)
          : await saveUserFavorite(user, movie);
        setMemory(updated);
        showToast(
          alreadySaved
            ? `Removed "${movie.title}" from Vibe Memory`
            : `🤍 Saved "${movie.title}" to Vibe Memory`
        );
      } catch (err) {
        setErrorBanner(
          err instanceof Error ? err.message : "Could not update favorites."
        );
      }
    },
    [user, savedIds, openAuthModal, showToast]
  );

  const activeDetailMovie =
    movieHistoryStack.length > 0
      ? movieHistoryStack[movieHistoryStack.length - 1]
      : null;
  const activeDetailData = activeDetailMovie
    ? detailCache[activeDetailMovie.id] || null
    : null;

  return (
    <div className="flex min-h-screen flex-col overflow-x-clip">
      <Navbar
        user={user}
        favoritesCount={memory.favorites.length}
        historyCount={memory.history.length}
        onResetHome={() => void handleResetHome()}
        onOpenAuth={openAuthModal}
        onLogout={handleLogout}
        onOpenMemory={(tab = "favorites") => {
          setMemoryTab(tab);
          setMemoryOpen(true);
        }}
      />

      {toastMsg && (
        <div
          role="status"
          className="fixed bottom-6 right-6 z-50 rounded-2xl border border-white/20 bg-[#111114]/95 px-4 py-3 text-sm font-semibold text-[#f8fafc] shadow-2xl backdrop-blur-md"
        >
          {toastMsg}
        </div>
      )}

      <main className="mx-auto w-full max-w-[1440px] flex-1 overflow-x-hidden px-3 pb-16 sm:px-6 lg:px-8">
        <HeroVibeStage
          query={query}
          mode={mode}
          language={language}
          industry={industry}
          isSearching={isSearching}
          onQueryChange={setQuery}
          onModeChange={setMode}
          onLanguageChange={setLanguage}
          onIndustryChange={setIndustry}
          onSubmitSearch={(q, m) => executeSearch(q, m)}
        />

        {errorBanner && (
          <div className="mx-auto mt-6 max-w-4xl rounded-2xl border border-[#ef4444]/40 bg-[#ef4444]/10 px-4 py-3 text-sm text-red-200">
            ⚠️ {errorBanner}
          </div>
        )}

        <div
          id="results"
          ref={resultsRef}
          className="mt-4 scroll-mt-20 pt-2 sm:mt-6 sm:pt-4"
        >
          {statusNotice && !errorBanner && (
            <div className="mb-5 rounded-2xl border border-white/10 bg-white/[0.04] px-4 py-3 text-xs text-zinc-300 backdrop-blur-md sm:text-sm">
              {statusNotice}
            </div>
          )}
          {targetMovie && (
            <TargetHeroBanner
              movie={targetMovie}
              trailerUrl={targetTrailerUrl}
              embedUrl={targetEmbedUrl}
              videoId={targetVideoId}
              isSaved={savedIds.has(targetMovie.id)}
              onToggleSave={handleToggleSave}
            />
          )}

          <div
            aria-hidden={!isResultsInView}
            className={`mb-6 flex flex-wrap items-center justify-between gap-3 transition-all duration-200 sm:mb-8 ${
              isResultsInView
                ? "translate-y-0 opacity-100"
                : "pointer-events-none -translate-y-1 opacity-0"
            }`}
          >
            <div className="min-w-0">
              <h2 className="text-xl font-semibold tracking-tight text-zinc-100 sm:text-2xl">
                {targetMovie
                  ? `Films Matching '${targetMovie.title}'`
                  : lastQuery
                    ? `Curated for '${lastQuery}'`
                    : "Trending Now"}
              </h2>
              {(targetMovie || lastQuery) && (
                <p className="mt-1 text-xs text-zinc-400">
                  {isSearching
                    ? "Finding matching cinema..."
                    : `${lastSearchMode === "title" ? "Title matches" : "Vibe search"}${
                        language !== LANGUAGE_OPTIONS[0] ? ` · ${language}` : ""
                      }${
                        industry !== INDUSTRY_OPTIONS[0]
                          ? ` · ${industry.replace(/^[^\w]+/, "").trim()}`
                          : ""
                      }`}
                </p>
              )}
            </div>

            {(targetMovie || lastQuery) && (
              <button
                type="button"
                tabIndex={isResultsInView ? 0 : -1}
                onClick={() => void handleResetHome()}
                className="shrink-0 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1.5 text-xs font-medium text-zinc-300 transition-colors hover:border-white/20 hover:bg-white/[0.09] hover:text-white"
              >
                Reset feed
              </button>
            )}
          </div>

          {isLoadingGrid ? (
            <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4">
              {Array.from({ length: 8 }).map((_, idx) => (
                <div
                  key={idx}
                  className="h-[440px] animate-pulse rounded-2xl border border-white/[0.09] bg-[#111114]/80"
                />
              ))}
            </div>
          ) : movies.length > 0 ? (
            <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4">
              {movies.map((movie, idx) => (
                <MotionReveal
                  key={`${lastQuery || "trending"}-${movie.id}`}
                  viewport={!lastQuery && !targetMovie}
                  delay={Math.min(idx, 7) * 0.05}
                  y={16}
                  className="h-full"
                >
                  <MovieCard
                    movie={movie}
                    isSaved={savedIds.has(movie.id)}
                    showMatchBadge={Boolean(targetMovie || lastQuery)}
                    onOpenDetails={handleOpenFromGrid}
                    onToggleSave={handleToggleSave}
                    onPosterError={handlePosterError}
                  />
                </MotionReveal>
              ))}
            </div>
          ) : !errorBanner ? (
            <div className="rounded-2xl border border-white/[0.09] bg-[#111114]/80 p-10 text-center text-sm text-[#a1a1aa] backdrop-blur-md">
              {targetMovie || lastQuery ? (
                <div className="space-y-4">
                  <p>
                    No movies matched those exact criteria. Try broadening your
                    language or region filter!
                  </p>
                  <button
                    type="button"
                    onClick={() => void handleResetHome()}
                    className="rounded-full border border-white/15 bg-white/[0.06] px-4 py-2 text-xs font-semibold text-zinc-100 transition-colors hover:bg-white/[0.12]"
                  >
                    Reset to Trending Now
                  </button>
                </div>
              ) : (
                <div className="space-y-4">
                  <p>Trending titles are temporarily unavailable.</p>
                  <button
                    type="button"
                    onClick={() => void handleResetHome()}
                    className="rounded-full border border-white/15 bg-white/[0.06] px-4 py-2 text-xs font-semibold text-zinc-100 transition-colors hover:bg-white/[0.12]"
                  >
                    Reload Trending Now
                  </button>
                </div>
              )}
            </div>
          ) : null}
        </div>
      </main>

      <AuthGateModal
        isOpen={authModalOpen}
        reason={authReason}
        onClose={() => setAuthModalOpen(false)}
        onAuthenticated={handleAuthenticated}
      />

      <MovieDetailModal
        historyStack={movieHistoryStack}
        isLoading={detailLoading}
        detail={activeDetailData}
        savedIds={savedIds}
        onBack={handleBackInModal}
        onClose={handleCloseModal}
        onPushMovie={handlePushMovie}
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
            showToast(`⚡ Preferred vibe set to ${pref}`);
          } catch {
            setMemory((prev) => ({ ...prev, vibe_preference: pref }));
          }
        }}
        onSelectMovie={handleOpenFromGrid}
        onRemoveFavorite={handleToggleSave}
        onClearFavorites={async () => {
          if (!user) return;
          const updated = await clearUserFavorites(user);
          setMemory(updated);
          showToast("Cleared all favorites.");
        }}
        onRerunHistoryQuery={(pastQuery, pastMode) => {
          setMode(pastMode);
          setQuery(pastQuery);
          void executeSearch(pastQuery, pastMode);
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
          showToast("Cleared search history.");
        }}
      />
    </div>
  );
}
