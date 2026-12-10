from __future__ import annotations
import base64
import hashlib
import http.server
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from typing import Callable, Optional, Tuple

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
                                   on_ready: Optional[Callable[[str, bool], None]] = None) -> None:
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
            tid = self._resolve_track_id(fallback_title, fallback_artist)
            if not tid:
                return
            uri_q = urllib.parse.quote(f"spotify:track:{tid}", safe="")
            c_chk, res_chk = self._api_request("GET", f"/me/library/contains?uris={uri_q}")
            liked = bool(c_chk == 200 and isinstance(res_chk, list) and res_chk and res_chk[0])
            with self._lock:
                if self._track_cache_key == track_key:
                    self._cached_track_id = tid
                    self._cached_liked = liked
            if on_ready:
                on_ready(track_key, liked)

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
