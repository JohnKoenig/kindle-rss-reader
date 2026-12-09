"""End-to-end tests: run the reader against the mock FreshRSS API.

Run from the project root:  python -m unittest discover tests
"""

import http.client
import os
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kindle_reader.app import App, Config, make_handler  # noqa: E402
from kindle_reader.sanitize import sanitize  # noqa: E402
from mock_freshrss import READ, STAR, make_server  # noqa: E402


class ReaderTest(unittest.TestCase):
    def setUp(self):
        self.mock, self.state = make_server()
        env = {"FRESHRSS_API_URL": f"http://127.0.0.1:{self.mock.server_port}/api/greader.php",
               "FRESHRSS_USER": "john", "FRESHRSS_API_PASSWORD": "secret", "PAGE_SIZE": "10",
               "APP_PASSWORD": self.app_pw()}
        self.app = App(Config(env))
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.cookie = ""

    def app_pw(self):
        return ""

    def tearDown(self):
        self.srv.shutdown()
        self.mock.shutdown()

    def req(self, method, path, form=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_port)
        headers = {"Cookie": self.cookie} if self.cookie else {}
        body = None
        if form is not None:
            body = urlencode(form, doseq=True)
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        c.request(method, path, body, headers)
        r = c.getresponse()
        text = r.read().decode()
        for k, v in r.getheaders():
            if k.lower() == "set-cookie":
                jar = dict(p.split("=", 1) for p in self.cookie.split("; ") if p)
                name, val = v.split(";")[0].split("=", 1)
                jar[name] = val
                self.cookie = "; ".join(f"{a}={b}" for a, b in jar.items())
        return r.status, text, r.getheader("Location")

    def item(self, n):
        return next(i for i in self.state.items if i["id"].endswith(f"{n:016x}"))

    def test_feed_list(self):
        s, body, _ = self.req("GET", "/")
        self.assertEqual(s, 200)
        self.assertIn("Unread: 25", body)
        self.assertIn("Tech News", body)
        self.assertIn("Cooking Blog", body)
        self.assertNotIn("Quiet Feed", body)  # no unread, hidden by default
        self.assertNotIn("<script", body)
        _, body, _ = self.req("GET", "/?all=1")
        self.assertIn("Quiet Feed", body)

    def test_stream_pagination(self):
        s, body, _ = self.req("GET", "/s?s=user%2F-%2Fstate%2Fcom.google%2Freading-list")
        self.assertEqual(s, 200)
        self.assertIn("Article 24 &lt;&amp;&gt; title", body)
        self.assertEqual(body.count('class="item"'), 10)
        self.assertIn("Older", body)
        self.assertNotIn("Newer", body)
        import re
        older = re.search(r'href="([^"]+)">Older', body).group(1).replace("&amp;", "&")
        _, body2, _ = self.req("GET", older)
        self.assertIn("Article 14", body2)
        self.assertIn("11–20", body2)
        newer = re.search(r'href="([^"]+)">← Newer', body2).group(1).replace("&amp;", "&")
        _, body3, _ = self.req("GET", newer)
        self.assertIn("Article 24", body3)
        self.assertIn("1–10", body3)

    def test_feed_stream(self):
        _, body, _ = self.req("GET", "/s?s=feed%2F1")
        self.assertIn("Tech News", body)
        self.assertNotIn("Cooking Blog ·", body)

    def test_article_marks_read_and_next(self):
        import re
        _, body, _ = self.req("GET", "/s?s=feed%2F2")
        first = re.search(r'class="item" href="([^"]+)"', body).group(1).replace("&amp;", "&")
        s, art, _ = self.req("GET", first)
        self.assertEqual(s, 200)
        self.assertIn("Body of article 23", art)
        self.assertIn(READ, self.item(23)["categories"])
        # sanitizer applied
        self.assertNotIn("<script", art)
        self.assertNotIn("javascript:", art)
        self.assertNotIn("onclick", art)
        self.assertNotIn("style=", art.split("<main>")[1])
        self.assertNotIn("t.co/p.gif", art)
        self.assertIn('src="https://example.com/img/23.png"', art)
        self.assertIn("[Embedded content: www.youtube.com]", art)
        self.assertIn("Next →", art)
        nxt = re.search(r'href="([^"]+)">Next', art).group(1).replace("&amp;", "&")
        _, art2, _ = self.req("GET", nxt)
        self.assertIn("Body of article 21", art2)

    def test_keep_unread_and_star(self):
        sid = f"{24:016x}"
        self.req("GET", f"/a?i={sid}&s=feed%2F2")
        self.assertIn(READ, self.item(24)["categories"])
        s, _, loc = self.req("POST", "/read", {"i": sid, "read": "0", "next": f"/a?i={sid}&s=feed%2F2"})
        self.assertEqual(s, 303)
        self.assertNotIn(READ, self.item(24)["categories"])
        self.assertIn("keep=1", loc)
        self.req("GET", loc)
        self.assertNotIn(READ, self.item(24)["categories"])
        self.req("POST", "/star", {"i": sid, "on": "1", "next": loc})
        self.assertIn(STAR, self.item(24)["categories"])
        _, body, _ = self.req("GET", "/s?s=user%2F-%2Fstate%2Fcom.google%2Fstarred&u=0")
        self.assertIn("Article 24", body)

    def test_mark_page_and_all(self):
        import re
        _, body, _ = self.req("GET", "/s?s=feed%2F1")
        ids = re.findall(r'name="i" value="([^"]+)"', body.split('class="actions"')[1])
        self.assertEqual(len(ids), 10)
        s, _, loc = self.req("POST", "/read", {"i": ids, "next": "/s?s=feed%2F1"})
        self.assertEqual(s, 303)
        _, body, _ = self.req("GET", loc)
        self.assertEqual(body.count('class="item"'), 3)
        self.req("POST", "/markall", {"s": "feed/1", "next": "/"})
        _, body, _ = self.req("GET", "/s?s=feed%2F1")
        self.assertIn("No articles here", body)

    def test_mark_single_from_list(self):
        import re
        here = "/s?s=feed%2F2"
        _, body, _ = self.req("GET", here)
        self.assertEqual(body.count('class="mark"'), 10)
        sid = f"{23:016x}"
        s, _, loc = self.req("POST", "/read", {"i": sid, "read": "1", "next": here})
        self.assertEqual((s, loc), (303, here))
        self.assertIn(READ, self.item(23)["categories"])
        _, body, _ = self.req("GET", loc)
        self.assertNotIn("Article 23 ", body)
        # In the all-articles view, read items get an unread toggle that returns to the same page
        _, body, _ = self.req("GET", here + "&u=0")
        self.assertIn('aria-label="Mark unread"', body)
        _, _, loc = self.req("POST", "/read", {"i": sid, "read": "0", "next": here + "&u=0"})
        self.assertEqual(loc, here + "&u=0")
        self.assertNotIn(READ, self.item(23)["categories"])

    def test_open_redirect_blocked(self):
        _, _, loc = self.req("POST", "/read", {"i": "x", "next": "//evil.com"})
        self.assertEqual(loc, "/")

    def test_settings_cookie(self):
        _, _, loc = self.req("GET", "/prefs?size=xl&next=/")
        self.assertEqual(loc, "/")
        _, body, _ = self.req("GET", "/")
        self.assertIn('class="size-xl"', body)
        self.req("GET", "/prefs?img=0")
        _, art, _ = self.req("GET", f"/a?i={24:016x}")
        self.assertNotIn("<img", art)
        self.assertIn('class="imglink"', art)


class PasswordTest(ReaderTest):
    def app_pw(self):
        return "kindle"

    def setUp(self):
        super().setUp()
        s, _, loc = self.req("GET", "/")
        self.assertEqual((s, loc), (303, "/login"))
        _, _, loc = self.req("POST", "/login", {"password": "wrong"})
        self.assertEqual(loc, "/login?err=1")
        _, _, loc = self.req("POST", "/login", {"password": "kindle"})
        self.assertEqual(loc, "/")
        self.assertIn("kr_auth=", self.cookie)


class SanitizeTest(unittest.TestCase):
    def test_basic(self):
        out = sanitize('<div><h1>T</h1><p onclick="x">a<b>b</p><style>x{}</style><svg><text>no</text></svg>'
                       '<img src="javascript:1"><a href="data:x">d</a>', "https://ex.com/a/")
        self.assertEqual(out, "<div><h2>T</h2><p>a<b>b</b></p><a>d</a></div>")


if __name__ == "__main__":
    unittest.main()
