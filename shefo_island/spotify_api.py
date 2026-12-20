from __future__ import annotations
import base64
import hashlib
import http.server
import json
import re
import secrets
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import dataclass
from typing import Callable, Optional, Tuple


@dataclass
class SpotifyTrackContext:
    track_key: str
    track_id: str = ""
    liked: bool = False
    is_spotify_live: bool = False
    title: str = ""
    artist: str = ""
    album: str = ""
    art_url: str = ""
    duration_sec: float = 0.0
    progress_sec: float = -1.0
    is_playing: bool = False
    fetched_at: float = 0.0


def _norm_cmp(s: str) -> str:
    if not s:
        return ""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def _token_set(s: str) -> set:
    if not s:
        return set()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return {t for t in re.findall(r"[a-z0-9]+", s.lower()) if t}


def _matches_smtc(sp_title: str, sp_artist: str, smtc_title: str, smtc_artist: str) -> bool:
    nt_sp = _norm_cmp(sp_title)
    nt_sm = _norm_cmp(smtc_title)
    if not nt_sp or not nt_sm:
        return False
    title_exact = (nt_sp == nt_sm)
    title_match = title_exact or (len(nt_sp) >= 3 and nt_sp in nt_sm) or (len(nt_sm) >= 3 and nt_sm in nt_sp)
    if not title_match:
        t1 = _token_set(sp_title)
        t2 = _token_set(smtc_title)
        if not t1 or not t2:
            return False
        overlap = len(t1 & t2) / max(1, min(len(t1), len(t2)))
        if overlap < 0.7:
            return False
    if smtc_artist:
        a_sp = _token_set(sp_artist)
        a_sm = _token_set(smtc_artist)
        if a_sp and a_sm:
            if not (a_sp & a_sm) and _norm_cmp(sp_artist) not in _norm_cmp(smtc_artist) and _norm_cmp(smtc_artist) not in _norm_cmp(sp_artist):
                return title_exact and len(nt_sp) >= 8
    return True

REDIRECT_URI = "http://127.0.0.1:8889/callback"
SCOPES = "user-library-modify user-library-read user-read-currently-playing user-read-playback-state"


class SpotifyClient:
    """Zero-dependency Spotify Web API client using OAuth 2.0 PKCE (no client secret needed)."""

    def __init__(self, client_id: str = "", access_token: str = "", refresh_token: str = "", expires_at: float = 0.0) -> None:
        self.client_id = client_id.strip()
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.expires_at = expires_at
        self._lock = threading.Lock()
        self._auth_in_progress = False
        self._track_cache_key = ""
        self._cached_track_id = ""
        self._cached_liked = False

    def is_connected(self) -> bool:
        return bool(self.client_id and (self.refresh_token or self.access_token))

    def _token_post(self, form: dict) -> Optional[dict]:
        data = urllib.parse.urlencode(form).encode("utf-8")
        req = urllib.request.Request(
            "https://accounts.spotify.com/api/token",
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "ShefoIsland/1.0"},
        )
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                return json.loads(resp.read().decode("utf-8", errors="ignore"))
        except Exception:
            return None

    def _ensure_token(self, on_save: Optional[Callable[[], None]] = None) -> bool:
        with self._lock:
            if self.access_token and time.time() < self.expires_at - 45:
                return True
            if not self.client_id or not self.refresh_token:
                return False
            res = self._token_post({
                "grant_type": "refresh_token",
                "refresh_token": self.refresh_token,
                "client_id": self.client_id,
            })
            if not res or "access_token" not in res:
                return False
            self.access_token = str(res["access_token"])
            if res.get("refresh_token"):
                self.refresh_token = str(res["refresh_token"])
            self.expires_at = time.time() + float(res.get("expires_in", 3600))
        if on_save:
            on_save()
        return True

    def start_pkce_auth_async(self, client_id: str, on_done: Optional[Callable[[bool], None]] = None) -> None:
        cid = client_id.strip()
        if not cid:
            if on_done:
                on_done(False)
            return
        with self._lock:
            if self._auth_in_progress:
                return
            self._auth_in_progress = True
            self.client_id = cid

        verifier = secrets.token_urlsafe(64)[:96]
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
        state = secrets.token_urlsafe(16)
        auth_code = [""]
        got_event = threading.Event()

        class CallbackHandler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path != "/callback":
                    self.send_response(404)
                    self.end_headers()
                    return
                qs = urllib.parse.parse_qs(parsed.query)
                if qs.get("state", [""])[0] == state and qs.get("code"):
                    auth_code[0] = qs["code"][0]
                    body = b"<html><body style='background:#0a0d14;color:#fff;font-family:Segoe UI;text-align:center;padding:60px'><h2>Shefo Island Connected to Spotify!</h2><p>You can close this tab now.</p></body></html>"
                else:
                    body = b"<html><body style='background:#0a0d14;color:#f87171;font-family:Segoe UI;text-align:center;padding:60px'><h2>Spotify authorization cancelled</h2></body></html>"
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)
                got_event.set()

            def log_message(self, format, *args):
                pass

        def worker():
            ok = False
            srv = None
            try:
                srv = http.server.HTTPServer(("127.0.0.1", 8889), CallbackHandler)
                srv.timeout = 1.0
                params = urllib.parse.urlencode({
                    "client_id": cid,
                    "response_type": "code",
                    "redirect_uri": REDIRECT_URI,
                    "scope": SCOPES,
                    "state": state,
                    "code_challenge_method": "S256",
                    "code_challenge": challenge,
                })
                webbrowser.open(f"https://accounts.spotify.com/authorize?{params}")

                deadline = time.time() + 120.0
                while not got_event.is_set() and time.time() < deadline:
                    srv.handle_request()

                if auth_code[0]:
                    res = self._token_post({
                        "grant_type": "authorization_code",
                        "code": auth_code[0],
                        "redirect_uri": REDIRECT_URI,
                        "client_id": cid,
                        "code_verifier": verifier,
                    })
                    if res and res.get("access_token"):
                        with self._lock:
                            self.access_token = str(res["access_token"])
                            self.refresh_token = str(res.get("refresh_token", ""))
                            self.expires_at = time.time() + float(res.get("expires_in", 3600))
                        ok = True
            except Exception:
                pass
            finally:
                if srv:
                    try:
                        srv.server_close()
                    except Exception:
                        pass
                with self._lock:
                    self._auth_in_progress = False
                if on_done:
                    on_done(ok)

        threading.Thread(target=worker, daemon=True).start()

    def _api_request(self, method: str, path: str, body: Optional[dict] = None) -> Tuple[int, Optional[dict]]:
        url = f"https://api.spotify.com/v1{path}"
        if body is not None:
            data = json.dumps(body).encode("utf-8")
        elif method in ("PUT", "POST", "DELETE"):
            data = b""
        else:
            data = None
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "User-Agent": "ShefoIsland/1.0",
        }
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=7) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
                return resp.status, (json.loads(raw) if raw.strip() else None)
        except urllib.error.HTTPError as e:
            return e.code, None
        except Exception:
            return 0, None

    def prefetch_track_state_async(self, track_key: str, fallback_title: str = "", fallback_artist: str = "",
                                   on_save: Optional[Callable[[], None]] = None,
                                   on_ready: Optional[Callable[[str, bool], None]] = None,
                                   on_context: Optional[Callable[[SpotifyTrackContext], None]] = None) -> None:
        if not self.is_connected() or not track_key:
            return
        with self._lock:
            if track_key == self._track_cache_key and self._cached_track_id:
                return
            self._track_cache_key = track_key
            self._cached_track_id = ""
            self._cached_liked = False

        def worker():
            if not self._ensure_token(on_save):
                return
            ctx = SpotifyTrackContext(track_key=track_key)
            tid = ""
            code, cur = self._api_request("GET", "/me/player/currently-playing")
            fetched_at = time.monotonic()
            if code == 200 and cur and isinstance(cur.get("item"), dict) and cur["item"].get("id"):
                item = cur["item"]
                sp_title = str(item.get("name") or "")
                sp_artists = ", ".join(str(a.get("name") or "") for a in (item.get("artists") or []) if a.get("name"))
                album_obj = item.get("album") or {}
                album_name = str(album_obj.get("name") or "")
                images = album_obj.get("images") or []
                art_url = ""
                for im in images:
                    w = int(im.get("width") or 0)
                    if 200 <= w <= 400 and im.get("url"):
                        art_url = str(im["url"])
                        break
                if not art_url and images and images[0].get("url"):
                    art_url = str(images[0]["url"])

                if not fallback_title or _matches_smtc(sp_title, sp_artists, fallback_title, fallback_artist):
                    tid = str(item["id"])
                    ctx.track_id = tid
                    ctx.is_spotify_live = True
                    ctx.title = sp_title
                    ctx.artist = sp_artists
                    ctx.album = album_name
                    ctx.art_url = art_url
                    ctx.duration_sec = float(item.get("duration_ms") or 0) / 1000.0
                    ctx.progress_sec = float(cur.get("progress_ms") or 0) / 1000.0
                    ctx.is_playing = bool(cur.get("is_playing"))
                    ctx.fetched_at = fetched_at

            if not tid and fallback_title:
                q = f"{fallback_artist} {fallback_title}".strip()
                code2, srch = self._api_request("GET", f"/search?q={urllib.parse.quote(q)}&type=track&limit=1")
                if code2 == 200 and srch:
                    items = (srch.get("tracks") or {}).get("items") or []
                    if items and items[0].get("id"):
                        tid = str(items[0]["id"])
                        ctx.track_id = tid

            if not tid:
                return

            uri_q = urllib.parse.quote(f"spotify:track:{tid}", safe="")
            c_chk, res_chk = self._api_request("GET", f"/me/library/contains?uris={uri_q}")
            liked = bool(c_chk == 200 and isinstance(res_chk, list) and res_chk and res_chk[0])
            ctx.liked = liked
            with self._lock:
                if self._track_cache_key == track_key:
                    self._cached_track_id = tid
                    self._cached_liked = liked
            if on_ready:
                on_ready(track_key, liked)
            if on_context:
                on_context(ctx)

        threading.Thread(target=worker, daemon=True).start()

    def _resolve_track_id(self, fallback_title: str = "", fallback_artist: str = "") -> str:
        code, cur = self._api_request("GET", "/me/player/currently-playing")
        if code == 200 and cur and isinstance(cur.get("item"), dict) and cur["item"].get("id"):
            return str(cur["item"]["id"])
        if fallback_title:
            q = f"{fallback_artist} {fallback_title}".strip()
            code2, srch = self._api_request("GET", f"/search?q={urllib.parse.quote(q)}&type=track&limit=1")
            if code2 == 200 and srch:
                items = (srch.get("tracks") or {}).get("items") or []
                if items and items[0].get("id"):
                    return str(items[0]["id"])
        return ""

    def set_like_fast(self, track_key: str, want_liked: bool, fallback_title: str = "", fallback_artist: str = "",
                      on_save: Optional[Callable[[], None]] = None) -> str:
        """Single-request fast Like/Unlike using prefetched track_id. Returns 'liked', 'unliked', or 'error'."""
        if not self._ensure_token(on_save):
            return "auth_needed"
        with self._lock:
            tid = self._cached_track_id if self._track_cache_key == track_key else ""
        if not tid:
            tid = self._resolve_track_id(fallback_title, fallback_artist)
            if tid:
                with self._lock:
                    self._track_cache_key = track_key
                    self._cached_track_id = tid
        if not tid:
            return "error"

        uri_q = urllib.parse.quote(f"spotify:track:{tid}", safe="")
        method = "PUT" if want_liked else "DELETE"
        code, _ = self._api_request(method, f"/me/library?uris={uri_q}")
        if code in (200, 204):
            with self._lock:
                self._cached_liked = want_liked
            return "liked" if want_liked else "unliked"
        return "error"

    def toggle_like_current_track(self, fallback_title: str = "", fallback_artist: str = "",
                                  on_save: Optional[Callable[[], None]] = None) -> str:
        """Returns 'liked', 'unliked', 'auth_needed', or 'error'."""
        if not self._ensure_token(on_save):
            return "auth_needed"

        track_id = ""
        # 1. Get exact currently playing track ID directly from Spotify
        code, cur = self._api_request("GET", "/me/player/currently-playing")
        if code == 200 and cur and isinstance(cur.get("item"), dict) and cur["item"].get("id"):
            track_id = str(cur["item"]["id"])

        # 2. Fallback: search Spotify by current SMTC title + artist
        if not track_id and fallback_title:
            q = f"{fallback_artist} {fallback_title}".strip()
            code2, srch = self._api_request("GET", f"/search?q={urllib.parse.quote(q)}&type=track&limit=1")
            if code2 == 200 and srch:
                items = (srch.get("tracks") or {}).get("items") or []
                if items and items[0].get("id"):
                    track_id = str(items[0]["id"])

        if not track_id:
            return "error"

        # 3. Check & toggle via Spotify's unified Library API (/v1/me/library)
        uri_q = urllib.parse.quote(f"spotify:track:{track_id}", safe="")
        c_chk, res_chk = self._api_request("GET", f"/me/library/contains?uris={uri_q}")
        already_liked = bool(c_chk == 200 and isinstance(res_chk, list) and res_chk and res_chk[0])

        if already_liked:
            c_del, _ = self._api_request("DELETE", f"/me/library?uris={uri_q}")
            return "unliked" if c_del in (200, 204) else "error"
        else:
            c_put, _ = self._api_request("PUT", f"/me/library?uris={uri_q}")
            return "liked" if c_put in (200, 204) else "error"
