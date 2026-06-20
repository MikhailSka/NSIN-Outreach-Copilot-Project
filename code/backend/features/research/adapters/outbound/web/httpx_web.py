"""Free web-research adapter implementing ``WebResearchPort`` (FR-06 / NFR-01).

No paid web-research API: ``search`` scrapes DuckDuckGo's HTML endpoint
(``https://duckduckgo.com/html/``) and ``fetch`` pulls a single page, both via
``httpx`` and parsed with ``selectolax``. This is the sole place ``httpx`` /
``selectolax`` are used for research; the use-case stays I/O-free behind the port.

Resilience (NFR-04): both methods swallow their own errors — ``search`` returns
``[]`` and ``fetch`` returns ``None`` on any timeout / non-2xx / parse failure
rather than raising. ``BuildBrief`` also guards every call, so a transient
failure degrades into a ``fit_flag`` and never breaks the pipeline.
"""

from urllib.parse import parse_qs, urlparse

import httpx
from selectolax.parser import HTMLParser

from features.research.domain.models import WebSource

# A browser-like UA: DuckDuckGo's HTML endpoint returns an empty page to obvious
# bots. Kept here (adapter detail), never in the domain/application layers.
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
_DDG_HTML = "https://duckduckgo.com/html/"
_TIMEOUT_SECONDS = 8.0
_MAX_RESULTS = 5
# Keep fetched pages bounded so a huge document can't blow up memory / the prompt.
_MAX_PAGE_CHARS = 6000


class HttpxWebResearch:
    """Implements ``features.research.application.ports.outbound.WebResearchPort``."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        # An injected client (tests / shared pool) is used as-is and NOT closed
        # here; otherwise each call opens a short-lived client of its own.
        self._client = client

    @staticmethod
    def _unwrap_ddg_url(href: str) -> str:
        """DuckDuckGo wraps result links as ``/l/?uddg=<encoded-target>``.

        Return the real target when the redirect shape is present, else ``href``.
        """
        parsed = urlparse(href)
        if parsed.path.startswith("/l/") or "uddg" in parsed.query:
            target = parse_qs(parsed.query).get("uddg")
            if target:
                return target[0]
        if href.startswith("//"):
            return f"https:{href}"
        return href

    def _parse_results(self, html: str) -> list[WebSource]:
        """Extract the top result anchors from a DuckDuckGo HTML results page."""
        tree = HTMLParser(html)
        results: list[WebSource] = []
        seen: set[str] = set()
        for node in tree.css("a.result__a"):
            href = node.attributes.get("href")
            if not href:
                continue
            url = self._unwrap_ddg_url(href)
            if not url or url in seen:
                continue
            title = node.text(strip=True)
            snippet = ""
            # The snippet lives in a sibling ``.result__snippet`` within the same
            # result block; walk up to the result container and look for it.
            container = node.parent
            while container is not None and "result" not in (
                container.attributes.get("class") or ""
            ):
                container = container.parent
            if container is not None:
                snippet_node = container.css_first(".result__snippet")
                if snippet_node is not None:
                    snippet = snippet_node.text(strip=True)
            seen.add(url)
            results.append(WebSource(title=title or url, url=url, snippet=snippet))
            if len(results) >= _MAX_RESULTS:
                break
        return results

    async def search(self, query: str) -> list[WebSource]:
        headers = {"User-Agent": _USER_AGENT}
        try:
            if self._client is not None:
                response = await self._client.get(
                    _DDG_HTML,
                    params={"q": query},
                    headers=headers,
                    timeout=_TIMEOUT_SECONDS,
                )
            else:
                async with httpx.AsyncClient(
                    timeout=_TIMEOUT_SECONDS, follow_redirects=True
                ) as client:
                    response = await client.get(
                        _DDG_HTML, params={"q": query}, headers=headers
                    )
            response.raise_for_status()
            return self._parse_results(response.text)
        except Exception:
            # Never raise from the adapter — the use-case flags "limited research".
            return []

    @staticmethod
    def _extract_text(html: str) -> str:
        """Return the visible text of a page, scripts/styles stripped, bounded."""
        tree = HTMLParser(html)
        for tag in tree.css("script, style, noscript"):
            tag.decompose()
        body = tree.body or tree.root
        text = body.text(separator=" ", strip=True) if body is not None else ""
        return text[:_MAX_PAGE_CHARS]

    async def fetch(self, url: str) -> str | None:
        headers = {"User-Agent": _USER_AGENT}
        try:
            if self._client is not None:
                response = await self._client.get(
                    url,
                    headers=headers,
                    timeout=_TIMEOUT_SECONDS,
                    follow_redirects=True,
                )
            else:
                async with httpx.AsyncClient(
                    timeout=_TIMEOUT_SECONDS, follow_redirects=True
                ) as client:
                    response = await client.get(url, headers=headers)
            response.raise_for_status()
            return self._extract_text(response.text)
        except Exception:
            # Unreachable / non-2xx / parse error → the use-case flags it.
            return None
