"""Web search, webpage text extraction, and default browser launch without paid APIs."""

from __future__ import annotations

import html
import logging
import re
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from html.parser import HTMLParser
from typing import Any

logger = logging.getLogger("jarvis.web")

_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) JARVIS-Local-Assistant/1.0"


class _TextExtractor(HTMLParser):
    """Stdlib HTML-to-text fallback when BeautifulSoup is unavailable."""

    def __init__(self) -> None:
        super().__init__()
        self._skip = False
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self._skip = True

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self._skip = False
        if tag in {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr"}:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            text = data.strip()
            if text:
                self._parts.append(text + " ")

    def text(self) -> str:
        joined = "".join(self._parts)
        return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]{2,}", " ", joined)).strip()


def extract_readable_text(raw_html: str, max_chars: int = 8000) -> str:
    """Convert raw HTML into clean, readable plain text."""
    try:
        from bs4 import BeautifulSoup  # type: ignore

        soup = BeautifulSoup(raw_html, "html.parser")
        for tag in soup(["script", "style", "noscript", "nav", "footer", "svg"]):
            tag.decompose()
        text = soup.get_text(separator="\n", strip=True)
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        return "\n".join(lines)[:max_chars]
    except ImportError:
        parser = _TextExtractor()
        parser.feed(raw_html)
        return parser.text()[:max_chars]


class BrowserIntegration:
    """Provides offline-safe web search (DuckDuckGo HTML), page fetch, and browser open."""

    def open_url(self, url: str) -> tuple[bool, str]:
        target = self._normalize_url(url)
        if not target:
            return False, "Only http:// and https:// URLs are allowed."
        try:
            webbrowser.open(target, new=2)
            return True, f"Opened {target} in your default browser."
        except Exception as exc:
            return False, f"Failed to open URL: {exc}"

    def search_web(self, query: str, max_results: int = 6) -> tuple[bool, list[dict[str, str]], str]:
        cleaned = (query or "").strip()
        if not cleaned:
            return False, [], "Provide a search query."

        encoded = urllib.parse.urlencode({"q": cleaned})
        url = f"https://duckduckgo.com/html/?{encoded}"
        req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})

        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw_html = resp.read().decode("utf-8", errors="replace")
        except urllib.error.URLError as exc:
            return False, [], f"Web search unavailable (offline or blocked): {exc.reason}"
        except OSError as exc:
            return False, [], f"Web search request failed: {exc}"

        results = self._parse_ddg_html(raw_html, max_results=max_results)
        return True, results, f"Retrieved {len(results)} results for '{cleaned}'."

    def fetch_page_summary_text(self, url: str, max_chars: int = 7000) -> tuple[bool, str, str]:
        target = self._normalize_url(url)
        if not target:
            return False, "", "Only http:// and https:// URLs are allowed."

        req = urllib.request.Request(target, headers={"User-Agent": _USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=14) as resp:
                raw_html = resp.read().decode("utf-8", errors="replace")
        except urllib.error.URLError as exc:
            return False, "", f"Could not fetch webpage (offline or unreachable): {exc.reason}"
        except OSError as exc:
            return False, "", f"Webpage request failed: {exc}"

        text = extract_readable_text(raw_html, max_chars=max_chars)
        return True, text, f"Extracted {len(text)} chars from {target}"

    @staticmethod
    def _normalize_url(url: str) -> str:
        raw = (url or "").strip()
        if not raw:
            return ""
        if "://" in raw or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", raw):
            parsed = urllib.parse.urlparse(raw)
            if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
                return ""
            return raw
        candidate = "https://" + raw
        parsed = urllib.parse.urlparse(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return ""
        return candidate

    @staticmethod
    def _parse_ddg_html(raw_html: str, max_results: int = 6) -> list[dict[str, str]]:
        results: list[dict[str, str]] = []
        pattern = re.compile(
            r'<a[^>]*class="[^"]*result__a[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
            re.DOTALL | re.IGNORECASE,
        )
        snippet_pattern = re.compile(
            r'<a[^>]*class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>|'
            r'<div[^>]*class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</div>',
            re.DOTALL | re.IGNORECASE,
        )
        snippets = [
            re.sub(r"<[^>]+>", "", html.unescape(m.group(1) or m.group(2) or "")).strip()
            for m in snippet_pattern.finditer(raw_html)
        ]

        for idx, match in enumerate(pattern.finditer(raw_html)):
            if len(results) >= max_results:
                break
            href = html.unescape(match.group(1))
            # Unwrap DDG redirect parameter when present
            if "uddg=" in href:
                parsed_qs = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
                if "uddg" in parsed_qs and parsed_qs["uddg"]:
                    href = parsed_qs["uddg"][0]
            title = re.sub(r"<[^>]+>", "", html.unescape(match.group(2))).strip()
            snippet = snippets[idx] if idx < len(snippets) else ""
            results.append({"title": title, "url": href, "snippet": snippet})
        return results
