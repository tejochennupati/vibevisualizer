"use client";

import { useRouter } from "next/navigation";
import { AuthFormSplitScreen } from "../../components/ui/auth-form-split-screen";
import type { AuthUser } from "../../types/cinema";

const AUTH_STORAGE_KEY = "vibevisualizer_auth_user";

export default function AuthPage() {
  const router = useRouter();

  const handleAuthenticated = (user: AuthUser) => {
    try {
      localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(user));
    } catch {
      // ignore storage errors
    }
    router.push("/");
  };

  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-10">
      <div className="w-full max-w-4xl">
        <AuthFormSplitScreen
          reason="unlock AI vibe search, trailers, and Vibe Memory"
          onAuthenticated={handleAuthenticated}
          onCancel={() => router.push("/")}
        />
      </div>
    </main>
  );
}

