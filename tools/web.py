"""Uta — Web tools: search and fetch"""

import re
try:
    import requests
except ImportError:
    requests = None


class WebTools:
    def search(self, q: str) -> str:
        """Search the web via DuckDuckGo. Returns text results."""
        if not requests:
            return "requests library not available"
        try:
            r = requests.get(
                f"https://html.duckduckgo.com/html/?q={requests.utils.quote(q)}",
                headers={"User-Agent": "UTA/2.0"}, timeout=10
            )
            txt = re.sub(r'<[^>]+>', ' ', r.text)
            txt = re.sub(r'\s+', ' ', txt)[:3000]
            return txt
        except Exception as e:
            return f"search error: {e}"

    def fetch(self, url: str) -> str:
        """Fetch and extract text content from a URL."""
        if not requests:
            return "requests library not available"
        try:
            r = requests.get(url, timeout=30,
                            headers={"User-Agent": "Mozilla/5.0"})
            txt = re.sub(r'<(script|style)[^>]*>.*?</\1>', '', r.text, 0, re.DOTALL)
            txt = re.sub(r'<[^>]+>', '\n', txt)
            txt = "\n".join(l.strip() for l in txt.split('\n') if l.strip())
            return txt[:8000]
        except Exception as e:
            return f"fetch error: {e}"
