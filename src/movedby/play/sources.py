"""Four places to fetch news from: Serper, Tavily, Firecrawl and Hacker News.

For each: a pure `request` (what would be asked), a pure `parse` (the answer as items),
and one `send` for all of them. `fetch` puts the three together and returns a `Fetch`.

    sources.request("serper", "gold price", "2026-11-25", "2026-12-02", 10)    what would be asked; asks nothing
    sources.fetch("serper", "gold price", "2026-11-25", "2026-12-02", 10)      one request to the provider

The request and answer shapes are the providers' own, as their pages gave them on
2026-12-06: Serper's Google News with a date range, Tavily's search with topic `news`
at basic depth (the advanced depth costs double and is never asked), Firecrawl's v2
search with the `news` source, and Hacker News through Algolia's search by date.

A fetch holds at most the count that was asked for and keeps each item's entry as the
provider gave it. A provider may give an item no snippet at all: Serper's news answer to a
one-word query on 2026-12-06 had a title, a link, a date and a source, and nothing else to read.

A key is read from the process environment and is sent only in its provider's header.
It is not written to a saved fetch, a request preview or an error. Hacker News needs none.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from urllib.parse import urlsplit

import httpx

from movedby.play.news import Fetch, Item, dated, new
from movedby.result import Err, Ok, Result

TIMEOUT = 30.0
SNIPPET = 500  # characters of a snippet that are kept


@dataclass(frozen=True, slots=True)
class Source:
    name: str
    method: str
    url: str
    key_env: str | None  # None: no key is needed
    auth: str | None  # the header the key goes in: "bearer", or a header's name


SOURCES = {
    "serper": Source("serper", "POST", "https://google.serper.dev/news", "SERPER_API_KEY", "X-API-KEY"),
    "tavily": Source("tavily", "POST", "https://api.tavily.com/search", "TAVILY_API_KEY", "bearer"),
    "firecrawl": Source("firecrawl", "POST", "https://api.firecrawl.dev/v2/search", "FIRECRAWL_API_KEY", "bearer"),
    "hn": Source("hn", "GET", "https://hn.algolia.com/api/v1/search_by_date", None, None),
}


def utc_now() -> datetime:
    return datetime.now(UTC)


def host(url: str) -> str:
    name = urlsplit(url).hostname or ""
    return name.removeprefix("www.")


def text(x: object) -> str:
    return x.strip() if isinstance(x, str) else ""


# --- what would be asked ------------------------------------------------------------------------------------


def days(start: str, end: str) -> Result[tuple[date, date], str]:
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except (TypeError, ValueError):
        return Err(f"the range needs two days as YYYY-MM-DD: {start!r} to {end!r}")
    if first > last:
        return Err(f"the range ends before it starts: {start} to {end}")
    return Ok((first, last))


def request(provider: str, query: str, start: str, end: str, count: int) -> Result[dict, str]:
    """The request `provider` would be sent, without its key. Nothing is asked."""
    source = SOURCES.get(provider)
    if source is None:
        return Err(f"{provider} is not a provider: {', '.join(SOURCES)}")
    match days(start, end):
        case Ok((first, last)):
            pass
        case Err() as bad:
            return bad
    out: dict = {"method": source.method, "url": source.url, "key_env": source.key_env, "auth": source.auth}
    match provider:
        case "serper":
            span = f"cdr:1,cd_min:{first.month}/{first.day}/{first.year},cd_max:{last.month}/{last.day}/{last.year}"
            out["body"] = {"q": query, "num": count, "tbs": span}
        case "tavily":
            out["body"] = {"query": query, "topic": "news", "search_depth": "basic", "max_results": count,
                           "start_date": start, "end_date": end, "include_answer": False}
        case "firecrawl":
            span = f"cdr:1,cd_min:{first:%m/%d/%Y},cd_max:{last:%m/%d/%Y}"
            out["body"] = {"query": query, "limit": count, "sources": [{"type": "news"}], "tbs": span}
        case "hn":
            begins = int(datetime.combine(first, time.min, UTC).timestamp())
            ends = int(datetime.combine(last, time.max, UTC).timestamp())
            out["params"] = {"query": query, "tags": "story", "hitsPerPage": str(count),
                             "numericFilters": f"created_at_i>={begins},created_at_i<={ends}"}
    return Ok(out)


# --- the answer as items --------------------------------------------------------------------------------------


def listed(provider: str, body: Mapping, name: str) -> Result[list, str]:
    found = body.get(name)
    if not isinstance(found, list):
        return Err(f"{provider}: the answer has no `{name}` list")
    return Ok([entry for entry in found if isinstance(entry, Mapping)])


def parse(provider: str, body: Mapping, now: datetime) -> Result[list[Item], str]:
    """The items of one answer, each dated. An entry without a title or a link is dropped."""
    today = now.astimezone(UTC).date()
    if provider not in SOURCES:
        return Err(f"{provider} is not a provider: {', '.join(SOURCES)}")
    if provider == "firecrawl":
        if body.get("success") is False:
            return Err(f"firecrawl: the answer says no success: {text(body.get('error'))[:200] or 'no reason given'}")
        data = body.get("data")
        body = data if isinstance(data, Mapping) else {}
    name = {"serper": "news", "tavily": "results", "firecrawl": "news", "hn": "hits"}[provider]
    match listed(provider, body, name):
        case Ok(entries):
            pass
        case Err() as missing:
            return missing
    items = []
    for entry in entries:
        title = text(entry.get("title"))
        match provider:
            case "serper":
                url, snippet, source = text(entry.get("link")), text(entry.get("snippet")), text(entry.get("source"))
                raw, rule = entry.get("date"), "provider"
            case "tavily":
                url, snippet, source = text(entry.get("url")), text(entry.get("content")), ""
                raw, rule = entry.get("published_date"), "provider"
            case "firecrawl":
                url, snippet, source = text(entry.get("url")), text(entry.get("snippet")), ""
                raw, rule = entry.get("date"), "provider"
            case _:  # hn: the date is when the story was submitted, not when it was published
                url = text(entry.get("url")) or f"https://news.ycombinator.com/item?id={entry.get('objectID', '')}"
                snippet, source = text(entry.get("story_text")), ""
                raw, rule = entry.get("created_at"), "submitted"
        if not title or not url:
            continue
        raw = raw if isinstance(raw, str) and raw.strip() else None
        published, by = dated(raw, url, today, rule)
        items.append(Item(title=title, snippet=snippet[:SNIPPET], source=source or host(url), url=url,
                          published=published, dated_by=by, raw_date=raw, raw=dict(entry)))
    return Ok(items)


# --- the one send ---------------------------------------------------------------------------------------------------


def send(request: Mapping, *, client: httpx.Client | None = None, timeout: float = TIMEOUT) -> Result[dict, str]:
    """One request to a provider: the decoded JSON object, or why there is none. The key never leaves its header."""
    headers = {"Accept": "application/json"}
    key_env = request.get("key_env")
    if key_env:
        secret = os.environ.get(key_env)
        if not secret:
            return Err(f"no key in the environment ({key_env})")
        if request.get("auth") == "bearer":
            headers["Authorization"] = f"Bearer {secret}"
        else:
            headers[str(request["auth"])] = secret
    http = client or httpx.Client()
    try:
        if request["method"] == "GET":
            response = http.get(request["url"], params=request.get("params"), headers=headers, timeout=timeout)
        else:
            response = http.post(request["url"], json=request.get("body"), headers=headers, timeout=timeout)
    except httpx.HTTPError as e:
        return Err(f"{type(e).__name__}: {e}")
    finally:
        if client is None:
            http.close()
    if response.status_code != 200:
        return Err(f"HTTP {response.status_code}: {response.text[:200]}")
    try:
        data = response.json()
    except ValueError:
        return Err(f"the answer is not JSON: {response.text[:120]}")
    if not isinstance(data, dict):
        return Err("the answer is not a JSON object")
    return Ok(data)


def fetch(provider: str, query: str, start: str, end: str, count: int = 10, *, as_of: str | None = None,
          client: httpx.Client | None = None, now: datetime | None = None) -> Result[Fetch, str]:
    """One request to `provider`, as a fetch whose as-of day is `as_of` or the range's last day."""
    match request(provider, query, start, end, count):
        case Ok(asked):
            pass
        case Err() as bad:
            return bad
    guard = as_of or end
    match days(guard, guard):
        case Err(_):
            return Err(f"the as-of day needs to be YYYY-MM-DD: {guard!r}")
    moment = now or utc_now()
    match send(asked, client=client):
        case Ok(body):
            pass
        case Err(reason):
            return Err(f"{provider}: {reason}")
    match parse(provider, body, moment):
        case Ok(items):
            # A provider can return more than it was asked for (Serper: ten for a count of eight). The
            # fetch holds the count that was asked, the first ones in the provider's order, and says so.
            return Ok(new(provider, query, start, end, guard, moment, items[:count], returned=len(items)))
        case Err() as unreadable:
            return unreadable
