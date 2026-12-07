"""News into a state: the items of one fetch, how each is dated, which may be kept, and the state they make.

A fetch is saved once and read from then on. The state is rebuilt from the file, never
fetched again: what a provider returns today it does not return tomorrow.

    fetch = news.load(path).value
    fetch = news.keep(fetch, [1, 3]).value      # the ticks, by the numbers `movedby news show` prints
    state = news.state(fetch)                   # {"news": [...]} newest first, four fields an item

An item in the state has four fields: `published`, `source`, `title`, `snippet`. Its URL
stays in the saved fetch and is not sent to a judge. So does the provider's own entry
(`raw`), whole: what a provider said can be looked at again without asking it again.

**The as-of date.** A fetch carries one. An item dated after it cannot be kept: a state
that holds the outcome it is asked about explains nothing. An item nobody could date can
be kept, and says `unknown`.

**How an item is dated**, by the first rule that gives a date:

1. `provider`: the provider's own date, where it is a date and not a phrase
   (`submitted` for Hacker News, whose date is the submission time);
2. `url`: a date in the item's URL;
3. `relative`: for "3 days ago", the later day that phrase allows;
4. `unknown`.

Fetched titles and snippets are other people's text. A saved fetch is a working file.
"""

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

from movedby.result import Err, Ok, Result

UNKNOWN = "unknown"
RULES = ("provider", "submitted", "url", "relative", UNKNOWN)
FACTS_PREFIX = "n"
IN_URL = re.compile(r"/(20\d\d)/(\d\d?)/(\d\d?)(?:/|$)")
AGO = re.compile(r"^(\d+)\s+(minute|min|hour|hr|day|week|month)s?\s+ago$")
DAYS = {"minute": 0, "min": 0, "hour": 0, "hr": 0, "day": 1, "week": 7, "month": 30}
NAMED = ("%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y")
RFC = re.compile(r"\d{1,2} [A-Z][a-z]{2} \d{4} \d{1,2}:\d{2}")


@dataclass(frozen=True, slots=True)
class Item:
    title: str
    snippet: str
    source: str
    url: str
    published: str  # an ISO day, or "unknown"
    dated_by: str  # one of RULES
    raw_date: str | None = None  # what the provider said, as it said it
    kept: bool = False
    raw: Mapping | None = None  # the provider's own entry, whole; None in a file saved before it was kept


@dataclass(frozen=True, slots=True)
class Fetch:
    provider: str
    query: str
    start: str  # ISO days: the range asked for
    end: str
    as_of: str  # no item dated after this day can be kept
    fetched_at: str  # UTC, to the second
    items: tuple[Item, ...]
    returned: int | None = None  # how many items the provider's answer held; more than `items` when it was cut


# --- dating ---------------------------------------------------------------------------------------------


def absolute(raw: str) -> date | None:
    """`raw` as a day, when it is a date and not a phrase: ISO, RFC 2822, or a month by name."""
    text = raw.strip()
    try:
        if "T" in text or " " not in text:
            stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
            return (stamp.astimezone(UTC) if stamp.tzinfo else stamp).date()
    except ValueError:
        pass
    for form in NAMED:
        try:
            return datetime.strptime(text, form).date()
        except ValueError:
            continue
    if RFC.search(text):  # "Tue, 11 Mar 2025 17:00:00 GMT"; the looser parser is asked only for that shape
        try:
            stamp = parsedate_to_datetime(text)
            return (stamp.astimezone(UTC) if stamp.tzinfo else stamp).date()
        except (TypeError, ValueError):
            pass
    return None


def in_url(url: str) -> date | None:
    found = IN_URL.search(url)
    if not found:
        return None
    try:
        return date(int(found.group(1)), int(found.group(2)), int(found.group(3)))
    except ValueError:
        return None


def ago(raw: str, today: date) -> date | None:
    """The later day "N units ago" allows, counted back from `today`."""
    found = AGO.match(raw.strip().lower())
    if not found:
        return None
    return today - timedelta(days=int(found.group(1)) * DAYS[found.group(2)])


def dated(raw: str | None, url: str, today: date, provider_rule: str = "provider") -> tuple[str, str]:
    """`(published, dated_by)` for an item: the first rule that gives a date, or unknown twice."""
    if raw:
        day = absolute(raw)
        if day is not None:
            return day.isoformat(), provider_rule
    day = in_url(url)
    if day is not None:
        return day.isoformat(), "url"
    if raw:
        day = ago(raw, today)
        if day is not None:
            return day.isoformat(), "relative"
    return UNKNOWN, UNKNOWN


# --- the guard and the ticks ------------------------------------------------------------------------------


def blocked(item: Item, as_of: str) -> bool:
    """Whether `item` is dated after the as-of day. An undated item is not blocked."""
    return item.published != UNKNOWN and item.published > as_of


def new(provider: str, query: str, start: str, end: str, as_of: str, now: datetime,
        items: Sequence[Item], returned: int | None = None) -> Fetch:
    """A fetch as it comes back: every item the guard allows is kept, so nothing is picked by default."""
    stamp = now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return Fetch(provider, query, start, end, as_of, stamp,
                 tuple(replace(i, kept=not blocked(i, as_of)) for i in items),
                 len(items) if returned is None else returned)


def keep(fetch: Fetch, numbers: Sequence[int]) -> Result[Fetch, str]:
    """`fetch` with exactly the items `numbers` kept (counted from 1). A blocked item is refused."""
    wanted = set(numbers)
    for n in sorted(wanted):
        if not 1 <= n <= len(fetch.items):
            return Err(f"there is no item {n}: the fetch has {len(fetch.items)}")
        item = fetch.items[n - 1]
        if blocked(item, fetch.as_of):
            return Err(f"item {n} is dated {item.published}, after the fetch's as of {fetch.as_of}: "
                       "it cannot be kept")
    return Ok(replace(fetch, items=tuple(replace(i, kept=n in wanted) for n, i in enumerate(fetch.items, 1))))


def keep_all(fetch: Fetch) -> Fetch:
    """Every item the guard allows."""
    return replace(fetch, items=tuple(replace(i, kept=not blocked(i, fetch.as_of)) for i in fetch.items))


# --- the state ----------------------------------------------------------------------------------------------


def for_state(item: Item) -> dict:
    """The four fields of an item that a judge is sent."""
    return {"published": item.published, "source": item.source, "title": item.title, "snippet": item.snippet}


def state(fetch: Fetch, key: str = "news") -> dict:
    """The kept items under `key`, newest first, the undated last; ties stay in the fetch's order."""
    kept = [i for i in fetch.items if i.kept]
    kept.sort(key=lambda i: (i.published != UNKNOWN, i.published), reverse=True)
    return {key: [for_state(i) for i in kept]}


def dropped(case: Mapping, key: str = "news") -> list[str]:
    """The ids of a case file's own facts that point into `state[key]`: `into` replaces that list, so they go."""
    facts = case.get("facts")
    if not isinstance(facts, list):
        return []
    return [str(f["id"]) for f in facts
            if isinstance(f, dict) and "id" in f and isinstance(f.get("path"), list) and f["path"][:1] == [key]]


def into(case: Mapping, fetch: Fetch, key: str = "news") -> Result[dict, str]:
    """A case file's content with the fetch's items as `state[key]`, each a fact. `case` is not changed.

    Facts the file named inside the old list, and the stories that hold them, are removed with it.
    """
    if not isinstance(case.get("state"), Mapping):
        return Err("the case's state is not a JSON object, so the news has no field to go into")
    out = json.loads(json.dumps(case))
    out["state"][key] = state(fetch, key)[key]
    gone = set(dropped(case, key))
    if gone:  # facts that pointed at items of the list that is replaced
        out["facts"] = [f for f in out["facts"] if not (isinstance(f, dict) and f.get("id") in gone)]
        if isinstance(out.get("stories"), list):
            out["stories"] = [g for g in out["stories"] if not (isinstance(g, list) and gone & set(g))]
    entries = [e for e in out.get("list_facts", []) if not (isinstance(e, dict) and e.get("path") == [key])]
    out["list_facts"] = [*entries, {"path": [key], "prefix": FACTS_PREFIX}]
    return Ok(out)


# --- the file -------------------------------------------------------------------------------------------------

TOP = ("provider", "query", "from", "to", "as_of", "fetched_at", "items")
FIELDS = ("title", "snippet", "source", "url", "published", "dated_by", "raw_date", "kept")
SAVED = (*FIELDS, "raw")  # `raw` and the fetch's `returned` came later: a file without them still loads


def dump(fetch: Fetch) -> str:
    """The fetch as the text of its file: the same fetch always gives the same bytes."""
    items = [{name: getattr(i, name) for name in SAVED} for i in fetch.items]
    out = {"provider": fetch.provider, "query": fetch.query, "from": fetch.start, "to": fetch.end,
           "as_of": fetch.as_of, "fetched_at": fetch.fetched_at, "returned": fetch.returned, "items": items}
    return json.dumps(out, indent=1, ensure_ascii=False) + "\n"


def is_day(text: object) -> bool:
    if not isinstance(text, str):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def item_of(n: int, raw: object, problems: list[str]) -> Item | None:
    if not isinstance(raw, dict):
        problems.append(f"item {n} is not an object")
        return None
    missing = [name for name in FIELDS if name not in raw]
    if missing:
        problems.append(f"item {n} lacks {', '.join(missing)}")
        return None
    for name in ("title", "snippet", "source", "url", "published", "dated_by"):
        if not isinstance(raw[name], str):
            problems.append(f"item {n}: `{name}` is not text")
            return None
    if raw["published"] != UNKNOWN and not is_day(raw["published"]):
        problems.append(f"item {n}: `published` is neither a day nor \"{UNKNOWN}\"")
        return None
    if raw["dated_by"] not in RULES:
        problems.append(f"item {n}: `dated_by` is none of {', '.join(RULES)}")
        return None
    if not isinstance(raw["kept"], bool) or not (raw["raw_date"] is None or isinstance(raw["raw_date"], str)):
        problems.append(f"item {n}: `kept` is not true or false, or `raw_date` is not text")
        return None
    if not (raw.get("raw") is None or isinstance(raw["raw"], dict)):
        problems.append(f"item {n}: `raw` is not an object")
        return None
    return Item(**{name: raw[name] for name in FIELDS}, raw=raw.get("raw"))


def load(path: Path) -> Result[Fetch, str]:
    """The saved fetch at `path`, or every reason it is not one. A kept item past the as-of day is a reason."""
    try:
        raw = json.loads(Path(path).read_text())
    except OSError as e:
        return Err(f"{path}: {e.strerror or e}")
    except ValueError as e:
        return Err(f"{path} is not JSON: {e}")
    if not isinstance(raw, dict):
        return Err(f"{path} is not a saved fetch: its content is not a JSON object")
    missing = [name for name in TOP if name not in raw]
    if missing:
        return Err(f"{path} is not a saved fetch: missing {', '.join(missing)}")
    problems: list[str] = []
    for name in ("provider", "query", "fetched_at"):
        if not isinstance(raw[name], str):
            problems.append(f"`{name}` is not text")
    for name in ("from", "to", "as_of"):
        if not is_day(raw[name]):
            problems.append(f"`{name}` is not a day (YYYY-MM-DD)")
    if not isinstance(raw["items"], list):
        problems.append("`items` is not a list")
    returned = raw.get("returned")
    if not (returned is None or (isinstance(returned, int) and not isinstance(returned, bool))):
        problems.append("`returned` is not a number")
    if problems:
        return Err(f"{path} is not a saved fetch: " + "; ".join(problems))
    items = [item_of(n, entry, problems) for n, entry in enumerate(raw["items"], 1)]
    for n, item in enumerate(items, 1):
        if item is not None and item.kept and blocked(item, raw["as_of"]):
            problems.append(f"item {n} is kept and dated {item.published}, after the fetch's as of {raw['as_of']}")
    if problems:
        return Err(f"{path} is not a saved fetch: " + "; ".join(problems))
    return Ok(Fetch(raw["provider"], raw["query"], raw["from"], raw["to"], raw["as_of"], raw["fetched_at"],
                    tuple(i for i in items if i is not None), returned))


# --- saying it -----------------------------------------------------------------------------------------------------


def mark(item: Item, as_of: str) -> str:
    if blocked(item, as_of):
        return "after the as-of date"
    return "kept" if item.kept else "-"


def table(fetch: Fetch) -> str:
    """The fetch as text: who was asked what, then one numbered line an item."""
    head = (f"{fetch.provider}: \"{fetch.query}\", {fetch.start} to {fetch.end}, as of {fetch.as_of}, "
            f"fetched {fetch.fetched_at}")
    cells = [("#", "", "published", "dated by", "source", "title")]
    cells += [(f"{n:>2}", mark(i, fetch.as_of), i.published, i.dated_by, i.source, i.title)
              for n, i in enumerate(fetch.items, 1)]
    widths = [max(len(line[c]) for line in cells) for c in range(5)]
    lines = ["  ".join([*(cell.ljust(w) for cell, w in zip(line[:5], widths, strict=True)), line[5]]).rstrip()
             for line in cells]
    return "\n".join([head, *lines, foot(fetch)])


def foot(fetch: Fetch) -> str:
    """What stands under the items: how many are kept, and what the reader should know about the fetch."""
    kept = sum(i.kept for i in fetch.items)
    said = f"Kept: {kept} of {len(fetch.items)}. The state holds the kept items, newest first."
    if fetch.returned is not None and fetch.returned > len(fetch.items):
        said += (f" {fetch.provider} returned {fetch.returned} items for a count of {len(fetch.items)}: "
                 "the first of them are here.")
    if fetch.items and all(blocked(i, fetch.as_of) for i in fetch.items):
        said += f" Every item is dated after {fetch.as_of}: fetch again with a range that ends on that day."
    return said
