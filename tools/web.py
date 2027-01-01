"""Uta — Web tools: structured search, HTTP fetch, and optional Playwright rendering."""

from __future__ import annotations

import html
import json
import urllib.parse
from html.parser import HTMLParser

try:
    import requests
except ImportError:
    requests = None


USER_AGENT = "Mozilla/5.0 (compatible; Uta/7.2)"


def _ddg_url(href: str) -> str:
    href = html.unescape(href or "")
    if href.startswith("//"):
        href = "https:" + href
    parsed = urllib.parse.urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        target = urllib.parse.parse_qs(parsed.query).get("uddg")
        if target:
            return target[0]
    return href


class _DDGParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.results: list[dict[str, str]] = []
        self._field: str | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if tag == "a" and "result__a" in cls:
            self.results.append({"title": "", "url": _ddg_url(a.get("href", "")), "snippet": ""})
            self._field = "title"
        elif "result__snippet" in cls and self.results:
            self._field = "snippet"

    def handle_endtag(self, tag):
        if tag in ("a", "td", "div"):
            self._field = None

    def handle_data(self, data):
        if self._field and self.results:
            self.results[-1][self._field] += data


class _TextExtractor(HTMLParser):
    BASE_SKIP = {"script", "style", "noscript", "svg", "head", "template", "iframe"}
    CHROME_SKIP = {"nav", "header", "footer", "aside"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "pre"}

    def __init__(self, strip_chrome: bool = True):
        super().__init__(convert_charrefs=True)
        self.skip_tags = self.BASE_SKIP | (self.CHROME_SKIP if strip_chrome else set())
        self.parts: list[str] = []
        self._skip = 0
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        if tag in self.skip_tags:
            self._skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self.skip_tags and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if not self._skip:
            self.parts.append(data)

    def text(self) -> str:
        raw = "".join(self.parts)
        lines = [" ".join(line.split()) for line in raw.splitlines()]
        return "\n".join(line for line in lines if line)


def html_to_text(markup: str) -> tuple[str, str]:
    p = _TextExtractor(strip_chrome=True)
    p.feed(markup or "")
    title, text = p.title.strip(), p.text()
    if len(text) < 100 and markup:
        # Fallback for sparse pages whose main copy sits inside header/aside/nav
        p_full = _TextExtractor(strip_chrome=False)
        p_full.feed(markup)
        full_text = p_full.text()
        if len(full_text) > len(text):
            return (p_full.title.strip() or title), full_text
    return title, text


class WebTools:
    def __init__(self, browser=None):
        self.browser = browser

    def search_structured(self, q: str, max_results: int = 5) -> list[dict[str, str]]:
        """Search the web via DuckDuckGo and return structured [{title, url, snippet}] results."""
        if not requests:
            return []
        n = max(1, min(int(max_results or 5), 20))
        r = requests.post(
            "https://html.duckduckgo.com/html/",
            data={"q": q},
            headers={"User-Agent": USER_AGENT},
            timeout=15,
        )
        r.raise_for_status()
        parser = _DDGParser()
        parser.feed(r.text)
        return [
            {k: " ".join(v.split()) for k, v in res.items()}
            for res in parser.results
            if res.get("url")
        ][:n]

    def search(self, q: str, max_results: int = 5) -> str:
        """Search the web via DuckDuckGo. Returns structured JSON results with titles, URLs, and snippets."""
        if not requests:
            return "requests library not available"
        try:
            results = self.search_structured(q, max_results=max_results)
            if results:
                return json.dumps(results, ensure_ascii=False, indent=1)[:4000]
            return f"No results for {q!r}."
        except Exception as e:
            return f"search error: {e}"

    def fetch(self, url: str, render_js: bool = False) -> str:
        """Fetch and extract readable text from a URL (set render_js=True to use Playwright)."""
        url = str(url or "").strip()
        clean_url, _frag = urllib.parse.urldefrag(url)
        if urllib.parse.urlparse(clean_url).scheme not in ("http", "https"):
            return "fetch error: only http and https URLs are supported"
        if render_js and self.browser is not None:
            out = self.browser.action(action="navigate", url=clean_url, max_chars=8000)
            if not out.startswith("Browser error:"):
                return out
        if not requests:
            if self.browser is not None:
                return self.browser.action(action="navigate", url=clean_url, max_chars=8000)
            return "requests library not available"
        try:
            r = requests.get(clean_url, timeout=30, headers={"User-Agent": USER_AGENT})
            if r.status_code >= 400:
                return f"fetch error: HTTP {r.status_code} for {clean_url}"
            final_url = r.url or clean_url
            ctype = r.headers.get("content-type", "")
            if "html" in ctype or not ctype:
                title, text = html_to_text(r.text)
                if not text and self.browser is not None:
                    # Fallback to JS rendering for SPA/empty-body HTML when Playwright is available
                    pw_out = self.browser.action(action="navigate", url=final_url, max_chars=8000)
                    if not pw_out.startswith("Browser error:"):
                        return pw_out
                prefix = f"# {title}\n{final_url}\n\n" if title else f"{final_url}\n\n"
                return (prefix + text)[:8000]
            if ctype.startswith("text/") or "json" in ctype or "xml" in ctype:
                header = f"{final_url}\n\n" if final_url != clean_url else ""
                return (header + r.text)[:8000]
            return f"fetch error: unsupported content-type {ctype}"
        except Exception as e:
            return f"fetch error: {e}"
