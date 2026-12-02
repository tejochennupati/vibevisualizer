"""Firebase Identity Toolkit v1 Auth & per-user Realtime Database service."""

import json
import logging
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import HTTPException, status

from .config import BACKEND_DIR, Settings

logger = logging.getLogger(__name__)
_UID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{6,128}$")
_FALLBACK_USERS_DIR = BACKEND_DIR / "data" / "users"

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


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _friendly_firebase_error(raw_code: str, default: str) -> str:
    for code, message in _AUTH_ERROR_MAP.items():
        if code in raw_code:
            return message
    return default


def _normalize_history_list(raw_hist: Any) -> list[dict[str, str]]:
    if isinstance(raw_hist, dict):
        raw_hist = list(raw_hist.values())
    if not isinstance(raw_hist, list):
        return []
    normalized: list[dict[str, str]] = []
    for entry in raw_hist:
        if isinstance(entry, str) and entry.strip():
            normalized.append({"query": entry.strip(), "mode": "vibe", "timestamp": ""})
        elif isinstance(entry, dict) and entry.get("query"):
            mode = "title" if entry.get("mode") == "title" else "vibe"
            normalized.append(
                {
                    "query": str(entry["query"]).strip(),
                    "mode": mode,
                    "timestamp": str(entry.get("timestamp") or ""),
                }
            )
    return normalized[:15]


def _normalize_favorites_map(raw_favs: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if isinstance(raw_favs, dict):
        items = [m for m in raw_favs.values() if isinstance(m, dict) and m.get("id")]
    elif isinstance(raw_favs, list):
        items = [m for m in raw_favs if isinstance(m, dict) and m.get("id")]
    items.sort(key=lambda m: str(m.get("savedAt") or ""), reverse=True)
    return items


class FirebaseService:
    """Async REST client for Firebase Auth v1 and UID-scoped Realtime Database."""

    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        self._client = client
        self._settings = settings
        self._local_lock = threading.Lock()

    def _require_auth_key(self) -> str:
        if not self._settings.firebase_api_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="FIREBASE_API_KEY is not configured on the backend.",
            )
        return self._settings.firebase_api_key

    @staticmethod
    def validate_uid(local_id: str) -> str:
        if not local_id or not _UID_PATTERN.match(local_id):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Firebase user identifier.",
            )
        return local_id

    def _rtdb_user_url(self, local_id: str, id_token: str, subpath: str = "") -> str:
        db_url = self._settings.firebase_database_url
        if not db_url:
            return ""
        suffix = f"/{subpath.lstrip('/')}" if subpath else ""
        return f"{db_url}/users/{local_id}{suffix}.json?auth={id_token}"

    @staticmethod
    def _local_user_path(local_id: str) -> Path:
        _FALLBACK_USERS_DIR.mkdir(parents=True, exist_ok=True)
        return _FALLBACK_USERS_DIR / f"{local_id}.json"

    def _read_local_user(self, local_id: str) -> dict[str, Any]:
        p = self._local_user_path(local_id)
        with self._local_lock:
            if not p.exists():
                return {}
            try:
                with p.open("r", encoding="utf-8") as f:
                    data = json.load(f)
                return data if isinstance(data, dict) else {}
            except Exception:
                return {}

    def _write_local_user(self, local_id: str, data: dict[str, Any]) -> None:
        p = self._local_user_path(local_id)
        with self._local_lock:
            tmp = f"{p}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, p)

    async def _ensure_profile(
        self, local_id: str, id_token: str, email: str
    ) -> None:
        """Create /users/{localId}/profile in Firebase RTDB (or local UID fallback if RTDB 404)."""
        profile_payload = {
            "email": email,
            "createdAt": _utc_iso(),
            "vibePreference": "All Vibes",
        }
        profile_url = self._rtdb_user_url(local_id, id_token, "profile")
        if profile_url:
            try:
                res = await self._client.get(profile_url, timeout=5.0)
                if res.status_code == 200:
                    existing = res.json()
                    if not isinstance(existing, dict) or not existing.get("email"):
                        await self._client.put(profile_url, json=profile_payload, timeout=5.0)
                    return
                if res.status_code == 404:
                    logger.warning("Firebase RTDB returned 404; using UID-scoped local persistence.")
            except Exception:
                pass

        local_data = self._read_local_user(local_id)
        if not isinstance(local_data.get("profile"), dict):
            local_data["profile"] = profile_payload
            self._write_local_user(local_id, local_data)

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
        except Exception as exc:
            logger.warning("Firebase login transport failure: %s", type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Firebase authentication service is temporarily unavailable.",
            ) from None

        try:
            data = res.json()
        except ValueError:
            data = {}

        if res.status_code != 200:
            raw_msg = str((data.get("error") or {}).get("message") or "Login failed.")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=_friendly_firebase_error(raw_msg, "Invalid email or password."),
            )

        await self._ensure_profile(data["localId"], data["idToken"], data["email"])
        return {
            "email": data["email"],
            "localId": data["localId"],
            "idToken": data["idToken"],
            "refreshToken": data.get("refreshToken", ""),
            "expiresIn": str(data.get("expiresIn", "3600")),
        }

    async def signup(self, email: str, password: str) -> dict[str, Any]:
        """Create a new user via Firebase signUp and initialize user profile."""
        api_key = self._require_auth_key()
        url = f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={api_key}"
        try:
            res = await self._client.post(
                url,
                json={"email": email.strip(), "password": password, "returnSecureToken": True},
                timeout=8.0,
            )
        except Exception as exc:
            logger.warning("Firebase signup transport failure: %s", type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Firebase signup service is temporarily unavailable.",
            ) from None

        try:
            data = res.json()
        except ValueError:
            data = {}

        if res.status_code != 200:
            raw_msg = str((data.get("error") or {}).get("message") or "Sign up failed.")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=_friendly_firebase_error(raw_msg, "Could not create account."),
            )

        await self._ensure_profile(data["localId"], data["idToken"], data["email"])
        return {
            "email": data["email"],
            "localId": data["localId"],
            "idToken": data["idToken"],
            "refreshToken": data.get("refreshToken", ""),
            "expiresIn": str(data.get("expiresIn", "3600")),
        }

    async def refresh_session(self, refresh_token: str) -> dict[str, Any]:
        """Exchange a Firebase refreshToken for a fresh ID token."""
        api_key = self._require_auth_key()
        url = f"https://securetoken.googleapis.com/v1/token?key={api_key}"
        try:
            res = await self._client.post(
                url,
                data={"grant_type": "refresh_token", "refresh_token": refresh_token.strip()},
                timeout=8.0,
            )
        except Exception as exc:
            logger.warning("Firebase token refresh transport failure: %s", type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Session refresh service is temporarily unavailable.",
            ) from None

        try:
            data = res.json()
        except ValueError:
            data = {}

        if res.status_code != 200 or not data.get("id_token") or not data.get("user_id"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired. Please log in again.",
            )

        id_token = str(data["id_token"])
        local_id = str(data["user_id"])
        email = ""
        try:
            lookup = await self._client.post(
                f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={api_key}",
                json={"idToken": id_token},
                timeout=6.0,
            )
            if lookup.status_code == 200:
                users = lookup.json().get("users", [])
                if users:
                    email = str(users[0].get("email") or "")
        except Exception:
            pass

        return {
            "email": email,
            "localId": local_id,
            "idToken": id_token,
            "refreshToken": str(data.get("refresh_token") or refresh_token),
            "expiresIn": str(data.get("expires_in") or "3600"),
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
            try:
                body = res.json()
            except ValueError:
                body = {}
            users = body.get("users", [])
            if not users or users[0].get("localId") != uid:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token does not match the requested user.",
                )
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning("Firebase token lookup transport failure: %s", type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Firebase token verification service is temporarily unavailable.",
            ) from None
        return uid

    async def _read_raw_user_doc(self, uid: str, id_token: str) -> dict[str, Any]:
        rtdb_url = self._rtdb_user_url(uid, id_token)
        if rtdb_url:
            try:
                res = await self._client.get(rtdb_url, timeout=6.0)
                if res.status_code in (401, 403):
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Firebase RTDB permission denied for this session.",
                    )
                if res.status_code == 200:
                    data = res.json()
                    return data if isinstance(data, dict) else {}
            except HTTPException:
                raise
            except Exception:
                pass
        return self._read_local_user(uid)

    async def get_user_memory(self, local_id: str, id_token: str) -> dict[str, Any]:
        """Read /users/{localId}/{profile, favorites, history} from RTDB or UID fallback."""
        uid = await self.verify_user_token(local_id, id_token)
        data = await self._read_raw_user_doc(uid, id_token)
        if not isinstance(data, dict):
            return {"favorites": [], "history": [], "vibe_preference": "All Vibes"}

        profile = data.get("profile") if isinstance(data.get("profile"), dict) else {}
        vibe_pref = str(
            profile.get("vibePreference")
            or data.get("vibe_preference")
            or "All Vibes"
        )
        return {
            "favorites": _normalize_favorites_map(data.get("favorites")),
            "history": _normalize_history_list(data.get("history")),
            "vibe_preference": vibe_pref,
        }

    async def _write_subpath(
        self, local_id: str, id_token: str, subpath: str, payload: Any
    ) -> None:
        url = self._rtdb_user_url(local_id, id_token, subpath)
        if url:
            try:
                res = await self._client.put(url, json=payload, timeout=6.0)
                if res.status_code in (401, 403):
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Firebase RTDB write unauthorized. Please log in again.",
                    )
                if res.status_code == 200:
                    return
                if res.status_code != 404 and res.status_code >= 400:
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail="Failed to persist user data to Firebase RTDB.",
                    )
            except HTTPException:
                raise
            except (httpx.ConnectError, httpx.RequestError, httpx.TimeoutException) as exc:
                logger.warning("Firebase RTDB write fallback (%s)", type(exc).__name__)

        # Fallback when RTDB instance is unreachable or not provisioned
        with self._local_lock:
            p = self._local_user_path(local_id)
            user_doc: dict[str, Any] = {}
            if p.exists():
                try:
                    with p.open("r", encoding="utf-8") as f:
                        loaded = json.load(f)
                        if isinstance(loaded, dict):
                            user_doc = loaded
                except Exception:
                    user_doc = {}
            parts = [part for part in subpath.split("/") if part]
            cursor = user_doc
            for part in parts[:-1]:
                if not isinstance(cursor.get(part), dict):
                    cursor[part] = {}
                cursor = cursor[part]
            cursor[parts[-1]] = payload
            tmp = f"{p}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(user_doc, f, indent=2)
            os.replace(tmp, p)

    async def _delete_subpath(
        self, local_id: str, id_token: str, subpath: str
    ) -> None:
        url = self._rtdb_user_url(local_id, id_token, subpath)
        if url:
            try:
                res = await self._client.delete(url, timeout=6.0)
                if res.status_code in (401, 403):
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Firebase RTDB delete unauthorized. Please log in again.",
                    )
                if res.status_code == 200:
                    return
                if res.status_code != 404 and res.status_code >= 400:
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail="Failed to update user data in Firebase RTDB.",
                    )
            except HTTPException:
                raise
            except (httpx.ConnectError, httpx.RequestError, httpx.TimeoutException) as exc:
                logger.warning("Firebase RTDB delete fallback (%s)", type(exc).__name__)

        with self._local_lock:
            p = self._local_user_path(local_id)
            if not p.exists():
                return
            try:
                with p.open("r", encoding="utf-8") as f:
                    user_doc = json.load(f)
            except Exception:
                return
            if not isinstance(user_doc, dict):
                return
            parts = [part for part in subpath.split("/") if part]
            cursor: Any = user_doc
            for part in parts[:-1]:
                if not isinstance(cursor, dict) or part not in cursor:
                    return
                cursor = cursor[part]
            if isinstance(cursor, dict):
                cursor.pop(parts[-1], None)
                tmp = f"{p}.tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(user_doc, f, indent=2)
                os.replace(tmp, p)

    async def save_favorite(
        self, local_id: str, id_token: str, movie: dict[str, Any]
    ) -> dict[str, Any]:
        """Persist a movie under /users/{localId}/favorites/{movieId}."""
        uid = await self.verify_user_token(local_id, id_token)
        movie_id = int(movie["id"])
        record = {
            "id": movie_id,
            "title": movie.get("title", ""),
            "year": movie.get("year", "N/A"),
            "rating": float(movie.get("rating") or 0.0),
            "poster": movie.get("poster", ""),
            "genres": movie.get("genres", ""),
            "overview": movie.get("overview", ""),
            "audio": movie.get("audio", "Unknown"),
            "subtitles": movie.get("subtitles", "English, Multi-Sub"),
            "orig_lang": movie.get("orig_lang", ""),
            "popularity": float(movie.get("popularity") or 0.0),
            "vibe_reason": movie.get("vibe_reason", ""),
            "savedAt": _utc_iso(),
        }
        await self._write_subpath(uid, id_token, f"favorites/{movie_id}", record)
        return await self.get_user_memory(uid, id_token)

    async def remove_favorite(
        self, local_id: str, id_token: str, movie_id: int
    ) -> dict[str, Any]:
        """Delete a single movie from /users/{localId}/favorites/{movieId}."""
        uid = await self.verify_user_token(local_id, id_token)
        await self._delete_subpath(uid, id_token, f"favorites/{int(movie_id)}")
        return await self.get_user_memory(uid, id_token)

    async def toggle_favorite(
        self, local_id: str, id_token: str, movie: dict[str, Any]
    ) -> dict[str, Any]:
        """Add or remove a favorite movie under /users/{localId}/favorites/{movieId}."""
        memory = await self.get_user_memory(local_id, id_token)
        movie_id = int(movie["id"])
        if any(int(m.get("id", -1)) == movie_id for m in memory["favorites"]):
            return await self.remove_favorite(local_id, id_token, movie_id)
        return await self.save_favorite(local_id, id_token, movie)

    async def clear_favorites(self, local_id: str, id_token: str) -> dict[str, Any]:
        uid = await self.verify_user_token(local_id, id_token)
        await self._delete_subpath(uid, id_token, "favorites")
        return await self.get_user_memory(uid, id_token)

    async def add_history(
        self, local_id: str, id_token: str, query: str, mode: str = "vibe"
    ) -> dict[str, Any]:
        """Prepend unique search query with timestamp (last 15) under /users/{localId}/history."""
        q_clean = query.strip()
        memory = await self.get_user_memory(local_id, id_token)
        if not q_clean:
            return memory
        history = [
            item
            for item in memory["history"]
            if item["query"].lower() != q_clean.lower()
        ]
        history.insert(
            0,
            {
                "query": q_clean,
                "mode": "title" if mode == "title" else "vibe",
                "timestamp": _utc_iso(),
            },
        )
        history = history[:15]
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
        await self._write_subpath(
            local_id, id_token, "profile/vibePreference", vibe_preference
        )
        memory["vibe_preference"] = vibe_preference
        return memory
