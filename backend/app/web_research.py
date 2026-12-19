"""Opt-in retrieval from OpenAlex and Wikipedia."""
import html
import os
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx


def configured():
    return True


def plain(value, limit):
    return html.unescape(re.sub(r"<[^>]*>", "", str(value or "")))[:limit]


def select_sources(payload):
    results = (payload.get("web") or {}).get("results") or []
    sources, seen = [], set()
    for item in results:
        url = str(item.get("url") or "")
        if len(url) > 2048 or any(char.isspace() or ord(char) < 32 for char in url):
            continue
        try:
            parsed = urlparse(url)
            host = parsed.hostname
            parsed.port  # Validate malformed ports as well as bracketed hosts.
        except ValueError:
            continue
        if (parsed.scheme != "https" or not host or parsed.username is not None
                or parsed.password is not None or url in seen):
            continue
        excerpt = plain(item.get("description"), 800)
        if not excerpt:
            continue
        seen.add(url)
        host = host.lower()
        preferred = any(host == d or host.endswith("." + d) for d in
                        ("edu", "gov", "ac.jp", "go.jp", "stanford.edu", "nih.gov"))
        sources.append({"title": plain(item.get("title"), 300), "url": url,
                        "excerpt": excerpt, "preferred": preferred})
    sources.sort(key=lambda s: not s["preferred"])
    checked = datetime.now(timezone.utc).isoformat()
    return [{"id": f"web.{i}", "title": s["title"], "url": s["url"],
             "excerpt": s["excerpt"], "retrieved_at": checked}
            for i, s in enumerate(sources[:4], 1)]


async def retrieve(query, language="auto"):
    import asyncio
    lang = language if language in ("ja", "en") else ("ja" if re.search(r"[\u3040-\u30ff\u3400-\u9fff]", query) else "en")
    headers = {"User-Agent": "WisdomAI/0.1 (local research assistant)", "Accept": "application/json"}
    async with httpx.AsyncClient(timeout=12, follow_redirects=False, headers=headers) as client:
        async def academic():
            params = {"search": query.strip()[:300], "per-page": 5}
            key = os.getenv("OPENALEX_API_KEY", "").strip()
            if key:
                params["api_key"] = key
            response = await client.get("https://api.openalex.org/works", params=params)
            response.raise_for_status()
            return [{"url": "https://openalex.org/" + w["id"].rsplit("/", 1)[-1],
                     "title": w.get("display_name"), "description": abstract_text(w.get("abstract_inverted_index"))}
                    for w in response.json().get("results", []) if w.get("id")]

        async def wikipedia():
            response = await client.get(f"https://{lang}.wikipedia.org/w/api.php", params={
                "action": "query", "generator": "search", "gsrsearch": query.strip()[:300],
                "gsrlimit": 5, "prop": "extracts|info", "exintro": 1, "explaintext": 1, "exlimit": 5,
                "inprop": "url", "format": "json"})
            response.raise_for_status()
            pages = response.json().get("query", {}).get("pages", {})
            return [{"url": p.get("fullurl"), "title": p.get("title"), "description": p.get("extract")}
                    for p in sorted(pages.values(), key=lambda p: p.get("index", 999))]

        results = await asyncio.gather(academic(), wikipedia(), return_exceptions=True)
        if all(isinstance(r, Exception) for r in results):
            raise ValueError("Both web sources failed")
        groups = [r if isinstance(r, list) else [] for r in results]
        items = [group[i] for i in range(5) for group in groups if i < len(group)]
        return select_sources({"web": {"results": items}})


def abstract_text(index):
    if not isinstance(index, dict):
        return ""
    words = sorted((position, word) for word, positions in index.items()
                   if isinstance(positions, list) for position in positions if isinstance(position, int))
    return " ".join(word for _, word in words)[:1600]
