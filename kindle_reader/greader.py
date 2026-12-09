"""Minimal client for FreshRSS's Google Reader compatible API (greader.php).

Only the standard library is used so the reader runs anywhere Python 3.9+ does.
API reference: https://freshrss.github.io/FreshRSS/en/developers/06_GoogleReader_API.html
"""

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

READING_LIST = "user/-/state/com.google/reading-list"
READ = "user/-/state/com.google/read"
STARRED = "user/-/state/com.google/starred"


class GReaderError(Exception):
    pass


class GReaderClient:
    def __init__(self, base_url, username, api_password, timeout=20):
        # base_url like https://rss.example.com/api/greader.php
        self.base = base_url.rstrip("/")
        self.username = username
        self.api_password = api_password
        self.timeout = timeout
        self._auth = None
        self._token = None
        self._token_time = 0
        self._lock = threading.Lock()
        self._subs_cache = (0, None)

    # ---- low level -------------------------------------------------------
    def _login(self):
        data = urllib.parse.urlencode(
            {"Email": self.username, "Passwd": self.api_password}
        ).encode()
        req = urllib.request.Request(self.base + "/accounts/ClientLogin", data=data)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                body = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            raise GReaderError(
                f"FreshRSS login failed (HTTP {e.code}). Check the username and the "
                "API password set in FreshRSS under Settings > Profile."
            ) from e
        except urllib.error.URLError as e:
            raise GReaderError(f"Could not reach FreshRSS: {e.reason}") from e
        for line in body.splitlines():
            if line.startswith("Auth="):
                self._auth = line[5:].strip()
                return
        raise GReaderError("FreshRSS login response had no Auth token.")

    def _request(self, path, params=None, post=None, retry=True):
        with self._lock:
            if not self._auth:
                self._login()
            auth = self._auth
        url = self.base + "/reader/api/0/" + path
        if params:
            url += "?" + urllib.parse.urlencode(params, doseq=True)
        data = urllib.parse.urlencode(post, doseq=True).encode() if post is not None else None
        req = urllib.request.Request(url, data=data)
        req.add_header("Authorization", "GoogleLogin auth=" + auth)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 401 and retry:
                with self._lock:
                    self._auth = None
                    self._token = None
                return self._request(path, params, post, retry=False)
            raise GReaderError(f"FreshRSS API error {e.code} on {path}") from e
        except urllib.error.URLError as e:
            raise GReaderError(f"Could not reach FreshRSS: {e.reason}") from e

    def _json(self, path, params=None, post=None):
        params = dict(params or {})
        params["output"] = "json"
        return json.loads(self._request(path, params, post))

    def _write_token(self):
        # Write tokens are short lived; refresh every 20 minutes.
        if not self._token or time.time() - self._token_time > 1200:
            self._token = self._request("token").strip()
            self._token_time = time.time()
        return self._token

    def _edit(self, path, post):
        post = dict(post)
        post["T"] = self._write_token()
        try:
            return self._request(path, post=post)
        except GReaderError:
            self._token = None
            post["T"] = self._write_token()
            return self._request(path, post=post)

    # ---- reads -----------------------------------------------------------
    def subscriptions(self, max_age=300):
        ts, subs = self._subs_cache
        if subs is None or time.time() - ts > max_age:
            subs = self._json("subscription/list").get("subscriptions", [])
            self._subs_cache = (time.time(), subs)
        return subs

    def unread_counts(self):
        data = self._json("unread-count")
        return {u["id"]: int(u.get("count", 0)) for u in data.get("unreadcounts", [])}

    def stream(self, stream_id, count=15, continuation=None, unread_only=True, newest_first=True):
        params = {"n": count}
        if continuation:
            params["c"] = continuation
        if unread_only:
            params["xt"] = READ
        if not newest_first:
            params["r"] = "o"
        path = "stream/contents/" + urllib.parse.quote(stream_id, safe="")
        return self._json(path, params)

    def item(self, item_id):
        data = self._json("stream/items/contents", post={"i": item_id})
        items = data.get("items", [])
        return items[0] if items else None

    # ---- writes ----------------------------------------------------------
    def set_read(self, item_ids, read=True):
        if not item_ids:
            return
        key = "a" if read else "r"
        self._edit("edit-tag", {"i": list(item_ids), key: READ})

    def set_starred(self, item_id, starred=True):
        key = "a" if starred else "r"
        self._edit("edit-tag", {"i": item_id, key: STARRED})

    def mark_all_read(self, stream_id, older_than_usec=None):
        post = {"s": stream_id}
        if older_than_usec:
            post["ts"] = str(older_than_usec)
        self._edit("mark-all-as-read", post)
