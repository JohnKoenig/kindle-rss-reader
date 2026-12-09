"""Whitelist HTML sanitizer that also simplifies article markup for e-ink.

Removes scripts, styles, iframes, forms, tracking pixels and inline styling, keeps
readable structure, and turns embedded video/iframes into plain links.
"""

from html import escape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

ALLOWED = {
    "p", "br", "a", "strong", "b", "em", "i", "u", "s", "ul", "ol", "li",
    "blockquote", "pre", "code", "h2", "h3", "h4", "img", "figure",
    "figcaption", "table", "thead", "tbody", "tr", "th", "td", "hr", "sup",
    "sub", "dl", "dt", "dd", "small", "abbr", "q", "cite", "span", "div",
}
VOID = {"br", "img", "hr"}
# Content inside these is dropped entirely.
DROP_CONTENT = {"script", "style", "noscript", "template", "svg", "math",
                "form", "button", "select", "textarea", "object", "head", "title"}
# Headings are shifted down so the article title stays the only h1.
REMAP = {"h1": "h2", "h5": "h4", "h6": "h4", "section": "div", "article": "div",
         "main": "div", "header": "div", "footer": "div", "aside": "div",
         "picture": "span", "center": "div", "font": "span", "big": "span",
         "strike": "s", "del": "s", "ins": "u", "mark": "strong", "tt": "code"}
ATTRS = {"a": {"href", "title"}, "img": {"src", "alt", "title"},
         "abbr": {"title"}, "td": {"colspan", "rowspan"}, "th": {"colspan", "rowspan"}}


def _safe_url(url, base):
    if not url:
        return None
    url = url.strip()
    if base:
        url = urljoin(base, url)
    if urlparse(url).scheme not in ("http", "https", "mailto"):
        return None
    return url


class _Sanitizer(HTMLParser):
    def __init__(self, base_url, images):
        super().__init__(convert_charrefs=True)
        self.base = base_url
        self.images = images
        self.out = []
        self.stack = []
        self.drop_depth = 0

    def handle_starttag(self, tag, attrs):
        if self.drop_depth:
            if tag in DROP_CONTENT:
                self.drop_depth += 1
            return
        if tag in DROP_CONTENT:
            self.drop_depth = 1
            return
        a = dict(attrs)
        if tag in ("iframe", "video", "audio", "embed"):
            src = _safe_url(a.get("src") or a.get("data-src"), self.base)
            if src:
                label = {"iframe": "Embedded content", "video": "Video",
                         "audio": "Audio", "embed": "Embedded content"}[tag]
                self.out.append(f'<p class="embed"><a href="{escape(src)}">[{label}: '
                                f'{escape(urlparse(src).netloc)}]</a></p>')
            return
        tag = REMAP.get(tag, tag)
        if tag not in ALLOWED:
            return
        if tag == "img":
            src = _safe_url(a.get("src") or a.get("data-src"), self.base)
            w, h = a.get("width"), a.get("height")
            if not src or (w in ("1", "0") or h in ("1", "0")):
                return  # tracking pixel or unusable
            if not self.images:
                alt = a.get("alt") or "image"
                self.out.append(f'<a class="imglink" href="{escape(src)}">[{escape(alt)}]</a>')
                return
            a["src"] = src
        out_attrs = []
        for k in sorted(ATTRS.get(tag, ())):
            v = a.get(k)
            if v is None:
                continue
            if k in ("href", "src"):
                v = _safe_url(v, self.base)
                if not v:
                    continue
            out_attrs.append(f' {k}="{escape(v)}"')
        if tag == "img":
            out_attrs.append(' loading="lazy"')
        self.out.append(f"<{tag}{''.join(out_attrs)}>")
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        tag = REMAP.get(tag, tag)
        if tag not in VOID and self.stack and self.stack[-1] == tag:
            self.stack.pop()
            self.out.append(f"</{tag}>")

    def handle_endtag(self, tag):
        if self.drop_depth:
            if tag in DROP_CONTENT:
                self.drop_depth -= 1
            return
        tag = REMAP.get(tag, tag)
        if tag not in ALLOWED or tag in VOID or tag not in self.stack:
            return
        while self.stack:
            t = self.stack.pop()
            self.out.append(f"</{t}>")
            if t == tag:
                break

    def handle_data(self, data):
        if not self.drop_depth:
            self.out.append(escape(data, quote=False))

    def result(self):
        while self.stack:
            self.out.append(f"</{self.stack.pop()}>")
        return "".join(self.out)


def sanitize(html, base_url=None, images=True):
    p = _Sanitizer(base_url, images)
    p.feed(html or "")
    p.close()
    return p.result()


def plain_text(html, limit=None):
    class T(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.parts, self.skip = [], 0

        def handle_starttag(self, tag, attrs):
            if tag in DROP_CONTENT:
                self.skip += 1

        def handle_endtag(self, tag):
            if tag in DROP_CONTENT and self.skip:
                self.skip -= 1

        def handle_data(self, d):
            if not self.skip:
                self.parts.append(d)

    t = T()
    t.feed(html or "")
    text = " ".join("".join(t.parts).split())
    if limit and len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + "…"
    return text
