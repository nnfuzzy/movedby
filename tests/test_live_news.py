"""Opt-in: `pytest -m live_news`. One real answer from each news provider, held against the invented shapes.

Serper, Tavily and Firecrawl cost one search each (a credit or two); Hacker News is free.
A provider without its key is skipped. No answer is kept: the test looks at its shape only.
"""

import os
from datetime import UTC, datetime, timedelta

import pytest

from movedby.play import news, sources
from movedby.result import Ok

pytestmark = [pytest.mark.live_news, pytest.mark.enable_socket]
LISTS = {"serper": "news", "tavily": "results", "firecrawl": "news", "hn": "hits"}


@pytest.mark.parametrize("provider", list(sources.SOURCES))
def test_a_real_answer_has_the_shape_the_parser_reads(provider):
    key_env = sources.SOURCES[provider].key_env
    if key_env and not os.environ.get(key_env):
        pytest.skip(f"{key_env} is not set")
    today = datetime.now(UTC).date()
    start, end = (today - timedelta(days=7)).isoformat(), today.isoformat()
    asked = sources.request(provider, "interest rates", start, end, 5).value
    body = sources.send(asked).value
    holder = body["data"] if provider == "firecrawl" else body
    assert isinstance(holder[LISTS[provider]], list) and holder[LISTS[provider]]
    match sources.parse(provider, body, datetime.now(UTC)):
        case Ok(items):
            assert items and all(i.title and i.url for i in items)
            dated = [i for i in items if i.published != news.UNKNOWN]
            assert dated, f"{provider}: no item of {len(items)} could be dated"
            print(provider, len(items), "items;", sorted({i.dated_by for i in items}))
        case other:
            raise AssertionError(other)
