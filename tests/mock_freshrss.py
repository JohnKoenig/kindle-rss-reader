"""Tiny fake of FreshRSS's greader.php API, for local testing."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

P = "tag:google.com,2005:reader/item/"
READ = "user/-/state/com.google/read"
STAR = "user/-/state/com.google/starred"

SUBS = [
    {"id": "feed/1", "title": "Tech News", "categories": [{"id": "user/-/label/Tech", "label": "Tech"}]},
    {"id": "feed/2", "title": "Cooking Blog", "categories": [{"id": "user/-/label/Life", "label": "Life"}]},
    {"id": "feed/3", "title": "Quiet Feed", "categories": []},
]


def make_items():
    items = []
    for n in range(25):
        feed = SUBS[n % 2]
        items.append({
            "id": P + f"{n:016x}", "title": f"Article {n} <&> title",
            "published": 1765200000 + n * 3600,
            "origin": {"streamId": feed["id"], "title": feed["title"]},
            "alternate": [{"href": f"https://example.com/post/{n}"}],
            "author": "Ada",
            "categories": ["user/-/state/com.google/reading-list", feed["categories"][0]["id"]],
            "summary": {"content": f"<p>Body of article {n}.</p><script>alert(1)</script>"
                                   f"<img src='/img/{n}.png' width=600><img src='https://t.co/p.gif' width=1 height=1>"
                                   f"<iframe src='https://www.youtube.com/embed/x'></iframe>"
                                   f"<p style='color:red' onclick='x()'>Styled <a href='javascript:evil()'>bad</a> "
                                   f"<a href='/rel'>rel</a></p><h1>Inner heading</h1>"},
        })
    return items


class State:
    def __init__(self):
        self.items = make_items()
        self.calls = []


def make_server(port=0):
    st = State()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _out(self, code, body, ctype="application/json"):
            b = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def _auth(self):
            return self.headers.get("Authorization") == "GoogleLogin auth=user/abc"

        def _form(self):
            n = int(self.headers.get("Content-Length") or 0)
            return parse_qs(self.rfile.read(n).decode())

        def _visible(self, stream, xt):
            out = []
            for it in sorted(st.items, key=lambda i: -i["published"]):
                c = it["categories"]
                if xt and xt in c:
                    continue
                if stream.startswith("feed/") and it["origin"]["streamId"] != stream:
                    continue
                if stream.startswith("user/-/label/") and stream not in c:
                    continue
                if stream == STAR and STAR not in c:
                    continue
                out.append(it)
            return out

        def do_GET(self):
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            path = u.path.split("/api/greader.php", 1)[-1]
            st.calls.append(("GET", path, q))
            if not self._auth():
                return self._out(401, "Unauthorized", "text/plain")
            if path == "/reader/api/0/token":
                return self._out(200, "tok123\n", "text/plain")
            if path == "/reader/api/0/subscription/list":
                return self._out(200, json.dumps({"subscriptions": SUBS}))
            if path == "/reader/api/0/unread-count":
                counts = {}
                for it in st.items:
                    if READ in it["categories"]:
                        continue
                    for key in (it["origin"]["streamId"], *it["categories"]):
                        counts[key] = counts.get(key, 0) + 1
                return self._out(200, json.dumps({"unreadcounts": [{"id": k, "count": v} for k, v in counts.items()]}))
            if path.startswith("/reader/api/0/stream/contents/"):
                stream = unquote(path[len("/reader/api/0/stream/contents/"):])
                vis = self._visible(stream, q.get("xt"))
                start = int(q.get("c", 0))
                n = int(q.get("n", 20))
                page = vis[start:start + n]
                res = {"items": page}
                if start + n < len(vis):
                    res["continuation"] = str(start + n)
                return self._out(200, json.dumps(res))
            return self._out(404, "nope", "text/plain")

        def do_POST(self):
            u = urlparse(self.path)
            path = u.path.split("/api/greader.php", 1)[-1]
            f = self._form()
            st.calls.append(("POST", path, f))
            if path == "/accounts/ClientLogin":
                if f.get("Email") == ["john"] and f.get("Passwd") == ["secret"]:
                    return self._out(200, "SID=user/abc\nLSID=null\nAuth=user/abc\n", "text/plain")
                return self._out(401, "Error=BadAuthentication", "text/plain")
            if not self._auth():
                return self._out(401, "Unauthorized", "text/plain")
            if path in ("/reader/api/0/edit-tag", "/reader/api/0/mark-all-as-read") and f.get("T") != ["tok123"]:
                return self._out(401, "Unauthorized", "text/plain")
            if path == "/reader/api/0/stream/items/contents":
                ids = set(f.get("i", []))
                return self._out(200, json.dumps({"items": [i for i in st.items if i["id"] in ids]}))
            if path == "/reader/api/0/edit-tag":
                for it in st.items:
                    if it["id"] in f.get("i", []):
                        for t in f.get("a", []):
                            if t not in it["categories"]:
                                it["categories"].append(t)
                        for t in f.get("r", []):
                            if t in it["categories"]:
                                it["categories"].remove(t)
                return self._out(200, "OK", "text/plain")
            if path == "/reader/api/0/mark-all-as-read":
                s = f["s"][0]
                for it in self._visible(s, None):
                    if READ not in it["categories"]:
                        it["categories"].append(READ)
                return self._out(200, "OK", "text/plain")
            return self._out(404, "nope", "text/plain")

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, st
