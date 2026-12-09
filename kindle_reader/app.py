"""Kindle-friendly FreshRSS reader: server-rendered, no JavaScript.

Run:  python -m kindle_reader      (configuration via environment, see README)
"""

import hashlib
import hmac
import html
import os
import secrets
import sys
import time
import traceback
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlencode, urlparse

from .greader import READING_LIST, STARRED, GReaderClient, GReaderError
from .sanitize import plain_text, sanitize
from .style import CSS

E = html.escape
ITEM_PREFIX = "tag:google.com,2005:reader/item/"


# ---------------------------------------------------------------- config
class Config:
    def __init__(self, env=os.environ):
        self.api_url = env.get("FRESHRSS_API_URL", "https://f.swiftlyunhinged.com/api/greader.php")
        self.username = env.get("FRESHRSS_USER", "")
        self.api_password = env.get("FRESHRSS_API_PASSWORD", "")
        self.app_password = env.get("APP_PASSWORD", "")  # protects the reader itself
        self.secret = env.get("APP_SECRET") or secrets.token_hex(16)
        self.page_size = int(env.get("PAGE_SIZE", "10"))
        self.mark_read_on_open = env.get("MARK_READ_ON_OPEN", "1") != "0"
        self.host = env.get("HOST", "0.0.0.0")
        self.port = int(env.get("PORT", "8080"))


# ---------------------------------------------------------------- helpers
def short_id(item_id):
    return item_id[len(ITEM_PREFIX):] if item_id.startswith(ITEM_PREFIX) else item_id


def long_id(sid):
    return sid if ":" in sid else ITEM_PREFIX + sid


def url(path, **params):
    params = {k: v for k, v in params.items() if v not in (None, "", [])}
    return path + ("?" + urlencode(params) if params else "")


def safe_next(n, default="/"):
    return n if n and n.startswith("/") and not n.startswith("//") else default


def fmt_time(ts):
    if not ts:
        return ""
    t = time.localtime(int(ts))
    now = time.localtime()
    if t.tm_year == now.tm_year and t.tm_yday == now.tm_yday:
        return time.strftime("Today %H:%M", t)
    if t.tm_year == now.tm_year:
        return time.strftime("%b %d, %H:%M", t)
    return time.strftime("%b %d, %Y", t)


def stream_title(client, sid):
    if sid == READING_LIST:
        return "All articles"
    if sid == STARRED:
        return "Starred"
    if sid.startswith("user/-/label/"):
        return sid[len("user/-/label/"):]
    for s in client.subscriptions():
        if s.get("id") == sid:
            return s.get("title") or sid
    return sid


def page(title, body, prefs, nav=""):
    size = {"s": "size-s", "l": "size-l", "xl": "size-xl"}.get(prefs.get("size"), "size-m")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title><style>{CSS}</style></head>
<body class="{size}">
<header class="top"><a class="home" href="/">Feeds</a>{nav}<a class="settings" href="/settings">Aa</a></header>
<main>{body}</main>
</body></html>"""


# ---------------------------------------------------------------- views
def view_feeds(client, prefs, q):
    subs = client.subscriptions(max_age=0 if q.get("refresh") else 300)
    counts = client.unread_counts()
    show_all = q.get("all") == "1"
    total = counts.get(READING_LIST, sum(counts.get(s["id"], 0) for s in subs))

    groups = {}
    for s in subs:
        cats = s.get("categories") or [{"id": "", "label": "Uncategorized"}]
        groups.setdefault((cats[0].get("label") or "Uncategorized", cats[0].get("id", "")), []).append(s)

    out = [f'<h1>Unread: {total}</h1><ul class="rows">',
           f'<li><a class="row" href="{E(url("/s", s=READING_LIST))}"><span class="name">All unread</span>'
           f'<span class="count">{total}</span></a></li>',
           f'<li><a class="row" href="{E(url("/s", s=STARRED, u="0"))}"><span class="name">Starred</span></a></li></ul>']
    for (label, cid), feeds in sorted(groups.items(), key=lambda g: g[0][0].lower()):
        feeds = sorted(feeds, key=lambda f: (f.get("title") or "").lower())
        visible = [f for f in feeds if show_all or counts.get(f["id"], 0)]
        cat_count = counts.get(cid, sum(counts.get(f["id"], 0) for f in feeds))
        if not visible:
            continue
        head = E(label)
        if cid:
            head = f'<a href="{E(url("/s", s=cid))}">{head}</a> <span class="count">{cat_count}</span>'
        out.append(f'<h2 class="cat">{head}</h2><ul class="rows">')
        for f in visible:
            n = counts.get(f["id"], 0)
            out.append(f'<li><a class="row{" unread" if n else ""}" href="{E(url("/s", s=f["id"]))}">'
                       f'<span class="name">{E(f.get("title") or f["id"])}</span>'
                       f'<span class="count">{n or ""}</span></a></li>')
        out.append("</ul>")
    if total == 0 and not show_all:
        out.append('<p class="empty">Nothing unread. Nice.</p>')
    toggle = (f'<a class="btn" href="/">Hide read feeds</a>' if show_all
              else f'<a class="btn" href="/?all=1">Show all feeds</a>')
    out.append(f'<nav class="pager">{toggle}<a class="btn" href="/?refresh=1{"&amp;all=1" if show_all else ""}">Refresh</a></nav>')
    return page("Feeds", "".join(out), prefs)


def view_stream(client, cfg, prefs, q):
    sid = q.get("s") or READING_LIST
    unread_only = q.get("u", "1") != "0"
    cont = q.get("c") or None
    hist = [h for h in (q.get("h") or "").split(".") if h]  # earlier continuations
    data = client.stream(sid, cfg.page_size, cont, unread_only)
    items = data.get("items", [])
    title = stream_title(client, sid)
    pos = len(hist) * cfg.page_size
    ids = [short_id(i["id"]) for i in items]
    here = url("/s", s=sid, u=None if unread_only else "0", c=cont, h=".".join(hist))

    out = [f'<h1>{E(title)}</h1><p class="sub">{"Unread" if unread_only else "All"} · '
           f'{pos + 1 if items else 0}–{pos + len(items)}</p>']
    if not items:
        out.append('<p class="empty">No articles here.</p>')
    out.append('<ol class="items">')
    for it in items:
        sid_i = short_id(it["id"])
        unread = "user/-/state/com.google/read" not in (it.get("categories") or [])
        origin = (it.get("origin") or {}).get("title", "")
        body = (it.get("summary") or it.get("content") or {}).get("content", "")
        snippet = plain_text(body, 160)
        href = url("/a", i=sid_i, s=sid, u=None if unread_only else "0", c=cont,
                   h=".".join(hist), p=".".join(ids))
        # Small per-article toggle: mark read (✓) or, for read items, back to unread (○).
        toggle = (f'<form method="post" action="/read" class="mark">'
                  f'<input type="hidden" name="i" value="{E(sid_i)}">'
                  f'<input type="hidden" name="read" value="{"1" if unread else "0"}">'
                  f'<input type="hidden" name="next" value="{E(here)}">'
                  f'<button type="submit" title="{"Mark read" if unread else "Mark unread"}" '
                  f'aria-label="{"Mark read" if unread else "Mark unread"}">{"✓" if unread else "○"}</button></form>')
        out.append(f'<li class="{"unread" if unread else "read"}"><a class="item" href="{E(href)}">'
                   f'<span class="title">{E(it.get("title") or "(untitled)")}</span>'
                   f'<span class="meta">{E(origin)} · {fmt_time(it.get("published"))}</span>'
                   f'<span class="snippet">{E(snippet)}</span></a>{toggle}</li>')
    out.append("</ol>")

    nav = ['<nav class="pager">']
    if cont or hist:
        prev_c = hist[-1] if hist else None
        prev_c = None if prev_c == "-" else prev_c
        nav.append(f'<a class="btn" href="{E(url("/s", s=sid, u=None if unread_only else "0", c=prev_c, h=".".join(hist[:-1])))}">← Newer</a>')
    if data.get("continuation") and items:
        nav.append(f'<a class="btn" href="{E(url("/s", s=sid, u=None if unread_only else "0", c=data["continuation"], h=".".join(hist + [cont or "-"])))}">Older →</a>')
    nav.append("</nav>")
    out.append("".join(nav))

    if items and unread_only:
        # Marking this page read and reloading naturally shows the next unread batch.
        hidden = "".join(f'<input type="hidden" name="i" value="{E(i)}">' for i in ids)
        out.append(f'<form method="post" action="/read" class="actions">{hidden}'
                   f'<input type="hidden" name="next" value="{E(url("/s", s=sid))}">'
                   f'<button type="submit">Mark these {len(ids)} read</button></form>')
        out.append(f'<form method="post" action="/markall" class="actions">'
                   f'<input type="hidden" name="s" value="{E(sid)}">'
                   f'<input type="hidden" name="ts" value="{int(time.time() * 1_000_000)}">'
                   f'<input type="hidden" name="next" value="/">'
                   f'<button type="submit" class="secondary">Mark all in “{E(title)}” read</button></form>')
    toggle = url("/s", s=sid, u="0" if unread_only else None)
    out.append(f'<p class="foot"><a href="{E(toggle)}">{"Show read articles too" if unread_only else "Show unread only"}</a></p>')
    return page(title, "".join(out), prefs)


def view_article(client, cfg, prefs, q):
    sid_i = q.get("i", "")
    it = client.item(long_id(sid_i))
    if not it:
        return page("Not found", '<p class="empty">Article not found.</p>', prefs)
    cats = it.get("categories") or []
    was_unread = "user/-/state/com.google/read" not in cats
    starred = STARRED in cats
    if was_unread and cfg.mark_read_on_open and q.get("keep") != "1":
        client.set_read([it["id"]])

    stream = q.get("s") or READING_LIST
    list_params = dict(s=stream, u=q.get("u"), c=q.get("c"), h=q.get("h"))
    back = url("/s", **list_params)
    here = url("/a", i=sid_i, p=q.get("p"), **list_params)
    siblings = [p for p in (q.get("p") or "").split(".") if p]
    nxt = prv = None
    if sid_i in siblings:
        k = siblings.index(sid_i)
        if k + 1 < len(siblings):
            nxt = url("/a", i=siblings[k + 1], p=q.get("p"), **list_params)
        if k > 0:
            prv = url("/a", i=siblings[k - 1], p=q.get("p"), **list_params)

    link = next((a.get("href") for a in it.get("alternate") or [] if a.get("href")), it.get("canonical", [{}])[0].get("href") if it.get("canonical") else None)
    body = (it.get("content") or it.get("summary") or {}).get("content", "")
    clean = sanitize(body, base_url=link, images=prefs.get("img", "1") == "1")
    origin = (it.get("origin") or {}).get("title", "")
    author = it.get("author") or ""

    def form(action, label, extra, cls=""):
        return (f'<form method="post" action="{action}" class="inline">'
                f'<input type="hidden" name="i" value="{E(sid_i)}">{extra}'
                f'<input type="hidden" name="next" value="{E(here)}">'
                f'<button type="submit" class="{cls}">{label}</button></form>')

    toolbar = ['<div class="toolbar">', f'<a class="btn" href="{E(back)}">↑ List</a>']
    toolbar.append(form("/star", "★ Starred" if starred else "☆ Star",
                        f'<input type="hidden" name="on" value="{"0" if starred else "1"}">',
                        "on" if starred else ""))
    toolbar.append(form("/read", "Keep unread", '<input type="hidden" name="read" value="0">'))
    if link:
        toolbar.append(f'<a class="btn" href="{E(link)}">Original</a>')
    toolbar.append("</div>")
    toolbar = "".join(toolbar)

    pager = ['<nav class="pager">']
    pager.append(f'<a class="btn" href="{E(prv)}">← Previous</a>' if prv else '<span></span>')
    pager.append(f'<a class="btn" href="{E(nxt)}">Next →</a>' if nxt else f'<a class="btn" href="{E(back)}">Back to list</a>')
    pager.append("</nav>")
    pager = "".join(pager)

    out = (f'{toolbar}<article><h1>{E(it.get("title") or "(untitled)")}</h1>'
           f'<p class="sub">{E(origin)}{" · " + E(author) if author else ""} · {fmt_time(it.get("published"))}</p>'
           f'<div class="content">{clean}</div></article>{pager}{toolbar}')
    return page(it.get("title") or "Article", out, prefs)


def view_settings(prefs, q):
    def opt(name, value, label):
        on = prefs.get(name, {"size": "m", "img": "1"}[name]) == value
        return (f'<a class="btn{" on" if on else ""}" href="{E(url("/prefs", **{name: value, "next": q.get("next") or "/settings"}))}">'
                f'{label}</a>')
    body = ("<h1>Reading settings</h1><h2>Text size</h2><p class='choices'>"
            + opt("size", "s", "Small") + opt("size", "m", "Medium") + opt("size", "l", "Large") + opt("size", "xl", "Extra large")
            + "</p><h2>Images in articles</h2><p class='choices'>"
            + opt("img", "1", "Show") + opt("img", "0", "Links only")
            + "</p><p class='sample'>The quick brown fox jumps over the lazy dog. This is how article text will look.</p>")
    return page("Settings", body, prefs)


# ---------------------------------------------------------------- server
class App:
    def __init__(self, cfg, client=None):
        self.cfg = cfg
        self.client = client or GReaderClient(cfg.api_url, cfg.username, cfg.api_password)

    def session_token(self):
        return hmac.new(self.cfg.secret.encode(), self.cfg.app_password.encode(), hashlib.sha256).hexdigest()


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        server_version = "KindleReader/1"

        def log_message(self, fmt, *args):
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

        # -- plumbing
        def _cookies(self):
            c = cookies.SimpleCookie()
            try:
                c.load(self.headers.get("Cookie", ""))
            except cookies.CookieError:
                pass
            return {k: v.value for k, v in c.items()}

        def _send(self, status, body="", headers=None):
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (headers or []):
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def _redirect(self, to, headers=None):
            self._send(303, "", [("Location", to)] + (headers or []))

        def _form(self):
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(min(n, 1_000_000)).decode("utf-8", "replace")
            return parse_qs(raw)

        def _authed(self, ck):
            if not app.cfg.app_password:
                return True
            return hmac.compare_digest(ck.get("kr_auth", ""), app.session_token())

        def _cookie_header(self, name, value, max_age=31536000):
            return ("Set-Cookie", f"{name}={quote(value)}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Lax")

        # -- routes
        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            ck = self._cookies()
            prefs = {"size": ck.get("kr_size", "m"), "img": ck.get("kr_img", "1")}
            if u.path == "/login":
                return self._send(200, self._login_page(q.get("err")))
            if not self._authed(ck):
                return self._redirect("/login")
            try:
                if u.path == "/":
                    return self._send(200, view_feeds(app.client, prefs, q))
                if u.path == "/s":
                    return self._send(200, view_stream(app.client, app.cfg, prefs, q))
                if u.path == "/a":
                    return self._send(200, view_article(app.client, app.cfg, prefs, q))
                if u.path == "/settings":
                    return self._send(200, view_settings(prefs, q))
                if u.path == "/prefs":
                    hdrs = []
                    if q.get("size") in ("s", "m", "l", "xl"):
                        hdrs.append(self._cookie_header("kr_size", q["size"]))
                    if q.get("img") in ("0", "1"):
                        hdrs.append(self._cookie_header("kr_img", q["img"]))
                    return self._redirect(safe_next(q.get("next"), "/settings"), hdrs)
                if u.path == "/favicon.ico":
                    return self._send(404, "")
                return self._send(404, page("Not found", '<p class="empty">Page not found.</p>', prefs))
            except GReaderError as e:
                return self._send(502, page("FreshRSS error", f'<h1>FreshRSS error</h1><p>{E(str(e))}</p>'
                                                              '<p><a class="btn" href="">Try again</a></p>', prefs))
            except Exception:
                traceback.print_exc()
                return self._send(500, page("Error", '<h1>Something went wrong</h1><p><a class="btn" href="/">Back to feeds</a></p>', prefs))

        def do_POST(self):
            u = urlparse(self.path)
            f = self._form()
            g = lambda k, d=None: (f.get(k) or [d])[0]
            if u.path == "/login":
                if app.cfg.app_password and hmac.compare_digest(g("password", ""), app.cfg.app_password):
                    return self._redirect("/", [self._cookie_header("kr_auth", app.session_token(), 60 * 60 * 24 * 365)])
                return self._redirect("/login?err=1")
            if not self._authed(self._cookies()):
                return self._redirect("/login")
            nxt = safe_next(g("next"))
            try:
                if u.path == "/read":
                    ids = [long_id(i) for i in f.get("i", [])]
                    app.client.set_read(ids, read=g("read", "1") != "0")
                    if g("read") == "0" and nxt.startswith("/a?"):
                        # stay on the article without re-marking it read
                        nxt = nxt + ("&" if "?" in nxt else "?") + "keep=1"
                    return self._redirect(nxt)
                if u.path == "/star":
                    app.client.set_starred(long_id(g("i", "")), g("on", "1") == "1")
                    if "/a?" in nxt:
                        nxt += "&keep=1"
                    return self._redirect(nxt)
                if u.path == "/markall":
                    app.client.mark_all_read(g("s", READING_LIST), g("ts"))
                    return self._redirect(nxt)
                return self._send(404, "Not found")
            except GReaderError as e:
                return self._send(502, page("FreshRSS error", f"<h1>FreshRSS error</h1><p>{E(str(e))}</p>", {}))

        def _login_page(self, err):
            msg = '<p class="error">Wrong password.</p>' if err else ""
            return page("Sign in", f'<h1>Sign in</h1>{msg}<form method="post" action="/login" class="login">'
                                   '<label>Password<input type="password" name="password" autofocus></label>'
                                   '<button type="submit">Sign in</button></form>', {})

    return Handler


def main():
    cfg = Config()
    if not cfg.username or not cfg.api_password:
        sys.exit("Set FRESHRSS_USER and FRESHRSS_API_PASSWORD (see README).")
    if not cfg.app_password:
        print("Warning: APP_PASSWORD is not set, so anyone who can reach this server can read your feeds.", file=sys.stderr)
    app = App(cfg)
    srv = ThreadingHTTPServer((cfg.host, cfg.port), make_handler(app))
    print(f"Kindle reader on http://{cfg.host}:{cfg.port}  ->  {cfg.api_url}", file=sys.stderr)
    srv.serve_forever()
