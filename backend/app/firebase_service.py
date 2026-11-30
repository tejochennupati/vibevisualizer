"""Firebase Identity Toolkit v1 Auth & per-user Realtime Database service."""

import re
from typing import Any

import httpx
from fastapi import HTTPException, status

from .config import Settings

_UID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{6,128}$")

_AUTH_ERROR_MAP: dict[str, str] = {
    "EMAIL_EXISTS": "This email is already registered. Please log in instead.",
    "WEAK_PASSWORD": "Password must be at least 6 characters long.",
    "INVALID_EMAIL": "Please enter a valid email address.",
    "EMAIL_NOT_FOUND": "No account found with that email.",
    "INVALID_PASSWORD": "Incorrect password. Please try again.",
    "INVALID_LOGIN_CREDENTIALS": "Invalid email or password. Please check your credentials.",
    "USER_DISABLED": "This account has been disabled.",
    "TOO_MANY_ATTEMPTS_TRY_LATER": "Too many failed attempts. Please wait a moment and try again.",
}


def _friendly_firebase_error(raw_code: str, default: str) -> str:
    for code, message in _AUTH_ERROR_MAP.items():
        if code in raw_code:
            return message
    return default


class FirebaseService:
    """Async REST client for Firebase Auth v1 and UID-scoped Realtime Database."""

    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        self._client = client
        self._settings = settings

    def _require_auth_key(self) -> str:
        if not self._settings.firebase_api_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="FIREBASE_API_KEY is not configured on the backend.",
            )
        return self._settings.firebase_api_key

    def _require_db_url(self) -> str:
        if not self._settings.firebase_database_url:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="FIREBASE_DATABASE_URL is not configured on the backend.",
            )
        return self._settings.firebase_database_url

    @staticmethod
    def validate_uid(local_id: str) -> str:
        if not local_id or not _UID_PATTERN.match(local_id):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Firebase user identifier.",
            )
        return local_id

    async def login(self, email: str, password: str) -> dict[str, Any]:
        """Authenticate an existing user via Firebase signInWithPassword."""
        api_key = self._require_auth_key()
        url = f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={api_key}"
        try:
            res = await self._client.post(
                url,
                json={"email": email.strip(), "password": password, "returnSecureToken": True},
                timeout=8.0,
            )
            data = res.json()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Firebase authentication unreachable: {exc}",
            ) from exc

        if res.status_code != 200:
            raw_msg = data.get("error", {}).get("message", "Login failed.")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=_friendly_firebase_error(raw_msg, f"Login error: {raw_msg}"),
            )

        return {
            "email": data["email"],
            "localId": data["localId"],
            "idToken": data["idToken"],
            "refreshToken": data.get("refreshToken", ""),
            "expiresIn": str(data.get("expiresIn", "3600")),
        }

    async def signup(self, email: str, password: str) -> dict[str, Any]:
        """Create a new user via Firebase signUp and return session credentials."""
        api_key = self._require_auth_key()
        url = f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={api_key}"
        try:
            res = await self._client.post(
                url,
                json={"email": email.strip(), "password": password, "returnSecureToken": True},
                timeout=8.0,
            )
            data = res.json()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Firebase signup unreachable: {exc}",
            ) from exc

        if res.status_code != 200:
            raw_msg = data.get("error", {}).get("message", "Sign up failed.")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=_friendly_firebase_error(raw_msg, f"Sign up error: {raw_msg}"),
            )

        return {
            "email": data["email"],
            "localId": data["localId"],
            "idToken": data["idToken"],
            "refreshToken": data.get("refreshToken", ""),
            "expiresIn": str(data.get("expiresIn", "3600")),
        }

    async def verify_user_token(self, local_id: str, id_token: str) -> str:
        """Verify Firebase ID token belongs to the claimed localId."""
        uid = self.validate_uid(local_id)
        if not id_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing Firebase authorization token.",
            )
        api_key = self._require_auth_key()
        url = f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={api_key}"
        try:
            res = await self._client.post(url, json={"idToken": id_token}, timeout=6.0)
            if res.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session expired or invalid. Please log in again.",
                )
            users = res.json().get("users", [])
            if not users or users[0].get("localId") != uid:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token does not match the requested user.",
                )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Firebase token verification failed: {exc}",
            ) from exc
        return uid

    def _rtdb_user_url(self, local_id: str, id_token: str, subpath: str = "") -> str:
        db_url = self._require_db_url()
        suffix = f"/{subpath.lstrip('/')}" if subpath else ""
        return f"{db_url}/users/{local_id}{suffix}.json?auth={id_token}"

    async def get_user_memory(self, local_id: str, id_token: str) -> dict[str, Any]:
        """Read per-user favorites, search history, and preferred vibe from Firebase RTDB."""
        uid = await self.verify_user_token(local_id, id_token)
        try:
            res = await self._client.get(self._rtdb_user_url(uid, id_token), timeout=6.0)
            if res.status_code in (401, 403):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Firebase RTDB permission denied for this session.",
                )
            data = res.json() if res.status_code == 200 else None
        except HTTPException:
            raise
        except Exception:
            data = None

        if not isinstance(data, dict):
            return {"favorites": [], "history": [], "vibe_preference": "All Vibes"}

        raw_favs = data.get("favorites") or []
        if isinstance(raw_favs, dict):
            raw_favs = list(raw_favs.values())
        favorites = [m for m in raw_favs if isinstance(m, dict) and m.get("id")]

        raw_hist = data.get("history") or []
        if isinstance(raw_hist, dict):
            raw_hist = list(raw_hist.values())
        history = [str(q) for q in raw_hist if q][:12]

        vibe_pref = str(data.get("vibe_preference") or "All Vibes")
        return {
            "favorites": favorites,
            "history": history,
            "vibe_preference": vibe_pref,
        }

    async def _write_subpath(
        self, local_id: str, id_token: str, subpath: str, payload: Any
    ) -> None:
        url = self._rtdb_user_url(local_id, id_token, subpath)
        res = await self._client.put(url, json=payload, timeout=6.0)
        if res.status_code in (401, 403):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Firebase RTDB write unauthorized. Please log in again.",
            )
        if res.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to persist user data to Firebase RTDB.",
            )

    async def toggle_favorite(
        self, local_id: str, id_token: str, movie: dict[str, Any]
    ) -> dict[str, Any]:
        """Add or remove a favorite movie for the authenticated user."""
        memory = await self.get_user_memory(local_id, id_token)
        favs = memory["favorites"]
        movie_id = movie.get("id")
        if any(m.get("id") == movie_id for m in favs):
            updated = [m for m in favs if m.get("id") != movie_id]
        else:
            updated = [movie, *favs]
        await self._write_subpath(local_id, id_token, "favorites", updated)
        memory["favorites"] = updated
        return memory

    async def clear_favorites(self, local_id: str, id_token: str) -> dict[str, Any]:
        memory = await self.get_user_memory(local_id, id_token)
        await self._write_subpath(local_id, id_token, "favorites", [])
        memory["favorites"] = []
        return memory

    async def add_history(self, local_id: str, id_token: str, query: str) -> dict[str, Any]:
        """Prepend unique search query to per-user history (capped at 12)."""
        q_clean = query.strip()
        memory = await self.get_user_memory(local_id, id_token)
        if not q_clean:
            return memory
        history = [q for q in memory["history"] if q.lower() != q_clean.lower()]
        history.insert(0, q_clean)
        history = history[:12]
        await self._write_subpath(local_id, id_token, "history", history)
        memory["history"] = history
        return memory

    async def delete_history_item(
        self, local_id: str, id_token: str, index: int
    ) -> dict[str, Any]:
        memory = await self.get_user_memory(local_id, id_token)
        history = list(memory["history"])
        if 0 <= index < len(history):
            history.pop(index)
            await self._write_subpath(local_id, id_token, "history", history)
        memory["history"] = history
        return memory

    async def clear_history(self, local_id: str, id_token: str) -> dict[str, Any]:
        memory = await self.get_user_memory(local_id, id_token)
        await self._write_subpath(local_id, id_token, "history", [])
        memory["history"] = []
        return memory

    async def set_vibe_preference(
        self, local_id: str, id_token: str, vibe_preference: str
    ) -> dict[str, Any]:
        memory = await self.get_user_memory(local_id, id_token)
        await self._write_subpath(local_id, id_token, "vibe_preference", vibe_preference)
        memory["vibe_preference"] = vibe_preference
        return memory

