"""News into a state: the saved fetch, how an item is dated, the as-of guard, and the four providers.

Sockets are disabled. Every provider answer here is invented, in the shape that provider
answers in (the towns and the papers do not exist). A provider is reached only through a
mock transport.
"""

import json
from datetime import UTC, date, datetime

import httpx
import pytest

from movedby.casefile import load as load_case
from movedby.cli import main
from movedby.play import news, sources
from movedby.play.news import Fetch, Item
from movedby.render import canonical, render
from movedby.result import Err, Ok

NOW = datetime(2026, 12, 6, 9, 30, tzinfo=UTC)
TODAY = date(2026, 12, 6)

# --- invented answers, one a provider ---------------------------------------------------------------

SERPER = {
    "searchParameters": {"q": "Hallerbruck bridge", "type": "news"},
    "news": [
        {"title": "Hallerbruck council approves new river bridge, 11 to 6",
         "link": "https://hallerbruck-anzeiger.example/2026/12/04/bridge-vote",
         "snippet": "The vote ends two years of debate.", "date": "2 days ago", "source": "Hallerbruck Anzeiger",
         "position": 1},
        {"title": "Engineers present cost estimate for Hallerbruck bridge", "link": "https://tagblatt.example/bridge-cost",
         "snippet": "The estimate is 41 million.", "date": "3 days ago", "source": "Tagblatt", "position": 2},
        {"title": "Residents split on Hallerbruck river bridge", "link": "https://tagblatt.example/residents",
         "snippet": "A poll finds no majority.", "date": "Nov 28, 2026", "source": "Tagblatt", "position": 3},
        {"title": "Bridge opening pencilled in", "link": "https://tagblatt.example/opening", "snippet": "",
         "date": "sometime", "source": "Tagblatt", "position": 4},
        {"title": "No link, so no item", "snippet": "dropped", "date": "1 day ago", "source": "Nowhere"},
    ],
    "credits": 1,
}
TAVILY = {
    "query": "Hallerbruck bridge",
    "answer": None,
    "images": [],
    "results": [
        {"title": "Hallerbruck council puts river bridge on its November agenda",
         "url": "https://www.rathausbote.example/agenda", "content": "The council meets on the 26th.", "score": 0.81,
         "published_date": "Wed, 18 Nov 2026 17:00:00 GMT"},
        {"title": "A bridge too dear?", "url": "https://kurier.example/2026/11/30/too-dear/", "content": "Opinion.",
         "score": 0.52, "published_date": None},
    ],
    "response_time": "1.67",
}
FIRECRAWL = {
    "success": True,
    "data": {
        "news": [
            {"title": "Hallerbruck bridge: the vote is in", "url": "https://kurier.example/vote",
             "snippet": "Eleven for, six against.", "date": "5 hours ago", "position": 1},
            {"title": "What the bridge costs", "url": "https://kurier.example/costs", "snippet": "A breakdown.",
             "date": "2026-12-01T08:00:00Z", "position": 2},
        ],
    },
    "creditsUsed": 2,
}
HN = {
    "hits": [
        {"title": "Hallerbruck approves its bridge", "url": "https://hallerbruck-anzeiger.example/bridge",
         "created_at": "2026-12-05T06:11:15Z", "created_at_i": 1796451075, "objectID": "50781436", "points": 5},
        {"title": "Ask HN: who builds small bridges?", "url": None, "created_at": "2026-12-01T10:00:00Z",
         "created_at_i": 1796032800, "objectID": "50700001", "points": 2},
    ],
    "nbHits": 2,
}
ANSWERS = {"serper": SERPER, "tavily": TAVILY, "firecrawl": FIRECRAWL, "hn": HN}
STATE_FIELDS = {"published", "source", "title", "snippet"}


# --- how an item is dated ----------------------------------------------------------------------------


@pytest.mark.parametrize(("raw", "url", "said"), [
    ("2026-12-01T08:00:00Z", "https://x.example/a", ("2026-12-01", "provider")),
    ("2026-12-01", "https://x.example/2026/11/20/a", ("2026-12-01", "provider")),  # the provider's date comes first
    ("Wed, 18 Nov 2026 17:00:00 GMT", "https://x.example/a", ("2026-11-18", "provider")),
    ("Nov 28, 2026", "https://x.example/a", ("2026-11-28", "provider")),
    ("3 days ago", "https://x.example/2026/12/02/a", ("2026-12-02", "url")),  # a date in the URL before a phrase
    (None, "https://x.example/2026/11/30/too-dear/", ("2026-11-30", "url")),
    ("5 hours ago", "https://x.example/a", ("2026-12-06", "relative")),  # the later day the phrase allows
    ("2 days ago", "https://x.example/a", ("2026-12-04", "relative")),
    ("1 week ago", "https://x.example/a", ("2026-11-29", "relative")),
    ("2 months ago", "https://x.example/a", ("2026-10-07", "relative")),
    ("sometime", "https://x.example/a", ("unknown", "unknown")),
    (None, "https://x.example/a", ("unknown", "unknown")),
    ("2026-13-45", "https://x.example/2026/13/45/a", ("unknown", "unknown")),  # neither is a date
], ids=["iso-time", "iso-day-beats-url", "rfc2822", "month-name", "url-beats-phrase", "url-only", "hours", "days",
        "weeks", "months", "nonsense", "nothing", "impossible"])
def test_an_item_is_dated_by_the_first_rule_that_gives_a_date(raw, url, said):
    assert news.dated(raw, url, TODAY) == said


# --- one item shape, whoever was asked (C3) ------------------------------------------------------------


@pytest.mark.parametrize("provider", ["serper", "tavily", "firecrawl", "hn"])
def test_every_provider_reduces_to_the_same_item(provider):
    items = sources.parse(provider, ANSWERS[provider], NOW).value
    assert items and all(isinstance(i, Item) for i in items)
    for item in items:
        assert item.title and item.url.startswith("https://")
        assert item.dated_by in {"provider", "submitted", "url", "relative", "unknown"}
        assert item.published == "unknown" or date.fromisoformat(item.published)
        assert set(news.for_state(item)) == STATE_FIELDS  # the URL never reaches a judge
        assert "url" not in news.for_state(item) and item.url not in canonical(news.for_state(item))


def test_serper_items_are_read_as_its_answer_gives_them():
    first, second, third, fourth = sources.parse("serper", SERPER, NOW).value  # the entry without a link is dropped
    assert (first.source, first.published, first.dated_by) == ("Hallerbruck Anzeiger", "2026-12-04", "url")
    assert (second.published, second.dated_by, second.raw_date) == ("2026-12-03", "relative", "3 days ago")
    assert (third.published, third.dated_by) == ("2026-11-28", "provider")
    assert (fourth.published, fourth.dated_by, fourth.snippet) == ("unknown", "unknown", "")


def test_tavily_has_no_source_field_so_the_source_is_the_host():
    first, second = sources.parse("tavily", TAVILY, NOW).value
    assert (first.source, first.snippet) == ("rathausbote.example", "The council meets on the 26th.")
    assert (first.published, first.dated_by) == ("2026-11-18", "provider")
    assert (second.published, second.dated_by) == ("2026-11-30", "url")


def test_firecrawl_news_sits_under_data_and_is_read_from_there():
    first, second = sources.parse("firecrawl", FIRECRAWL, NOW).value
    assert (first.source, first.published, first.dated_by) == ("kurier.example", "2026-12-06", "relative")
    assert (second.published, second.dated_by) == ("2026-12-01", "provider")


def test_hacker_news_gives_the_submission_time_and_the_item_says_so():
    first, second = sources.parse("hn", HN, NOW).value
    assert (first.published, first.dated_by, first.snippet) == ("2026-12-05", "submitted", "")
    assert first.source == "hallerbruck-anzeiger.example"
    assert second.url == "https://news.ycombinator.com/item?id=50700001" and second.source == "news.ycombinator.com"


@pytest.mark.parametrize(("provider", "body", "words"), [
    ("serper", {"message": "Unauthorized."}, "no `news` list"),
    ("tavily", {"detail": "bad"}, "no `results` list"),
    ("firecrawl", {"success": False, "error": "Payment required"}, "Payment required"),
    ("firecrawl", {"success": True, "data": {"web": []}}, "no `news` list"),
    ("hn", {"message": "x"}, "no `hits` list"),
], ids=["serper", "tavily", "firecrawl-refused", "firecrawl-no-news", "hn"])
def test_an_answer_in_another_shape_is_an_err_that_says_what_is_missing(provider, body, words):
    match sources.parse(provider, body, NOW):
        case Err(reason):
            assert words in reason and provider in reason
        case other:
            raise AssertionError(other)


def test_an_unknown_provider_is_refused_by_name():
    assert sources.request("bing", "q", "2026-12-01", "2026-12-02", 5) == Err(
        "bing is not a provider: serper, tavily, firecrawl, hn")


# --- what each provider is asked ----------------------------------------------------------------------------


def test_the_requests_are_what_each_providers_page_asks_for():
    ask = {p: sources.request(p, "Hallerbruck bridge", "2026-11-25", "2026-12-02", 8).value for p in ANSWERS}
    assert ask["serper"] == {
        "method": "POST", "url": "https://google.serper.dev/news", "key_env": "SERPER_API_KEY", "auth": "X-API-KEY",
        "body": {"q": "Hallerbruck bridge", "num": 8, "tbs": "cdr:1,cd_min:11/25/2026,cd_max:12/2/2026"}}
    assert ask["tavily"] == {
        "method": "POST", "url": "https://api.tavily.com/search", "key_env": "TAVILY_API_KEY", "auth": "bearer",
        "body": {"query": "Hallerbruck bridge", "topic": "news", "search_depth": "basic", "max_results": 8,
                 "start_date": "2026-11-25", "end_date": "2026-12-02", "include_answer": False}}
    assert ask["firecrawl"] == {
        "method": "POST", "url": "https://api.firecrawl.dev/v2/search", "key_env": "FIRECRAWL_API_KEY",
        "auth": "bearer",
        "body": {"query": "Hallerbruck bridge", "limit": 8, "sources": [{"type": "news"}],
                 "tbs": "cdr:1,cd_min:11/25/2026,cd_max:12/02/2026"}}
    assert ask["hn"] == {
        "method": "GET", "url": "https://hn.algolia.com/api/v1/search_by_date", "key_env": None, "auth": None,
        "params": {"query": "Hallerbruck bridge", "tags": "story", "hitsPerPage": "8",
                   "numericFilters": "created_at_i>=1795564800,created_at_i<=1796255999"}}


def test_tavily_is_never_asked_for_the_depth_that_costs_double():
    assert sources.request("tavily", "q", "2026-12-01", "2026-12-02", 5).value["body"]["search_depth"] == "basic"


@pytest.mark.parametrize(("start", "end"), [("2026-12-02", "2026-12-01"), ("yesterday", "2026-12-01")],
                         ids=["backwards", "not-a-date"])
def test_a_range_that_is_not_one_is_refused_before_anything_is_asked(start, end):
    assert isinstance(sources.request("serper", "q", start, end, 5), Err)


# --- the one send ---------------------------------------------------------------------------------------------


def client_for(answers: dict, seen: list) -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=answers[request.url.host])

    return httpx.Client(transport=httpx.MockTransport(handle))


HOSTS = {"google.serper.dev": SERPER, "api.tavily.com": TAVILY, "api.firecrawl.dev": FIRECRAWL, "hn.algolia.com": HN}


@pytest.mark.parametrize(("provider", "header", "starts"), [
    ("serper", "x-api-key", "test-"), ("tavily", "authorization", "Bearer test-"),
    ("firecrawl", "authorization", "Bearer test-")])
def test_a_provider_is_sent_its_key_in_its_own_header_and_nowhere_else(provider, header, starts, monkeypatch):
    monkeypatch.setenv(sources.SOURCES[provider].key_env, f"test-{provider}")
    seen: list = []
    got = sources.fetch(provider, "Hallerbruck bridge", "2026-11-25", "2026-12-06", 8, client=client_for(HOSTS, seen),
                        now=NOW).value
    (sent,) = seen
    assert sent.headers[header].startswith(starts) and f"test-{provider}" not in str(sent.url)
    assert f"test-{provider}" not in sent.content.decode() and f"test-{provider}" not in news.dump(got)
    assert got.provider == provider and got.items


def test_hacker_news_is_asked_without_a_key():
    seen: list = []
    got = sources.fetch("hn", "Hallerbruck bridge", "2026-11-25", "2026-12-06", 8, client=client_for(HOSTS, seen),
                        now=NOW).value
    (sent,) = seen
    assert sent.method == "GET" and "authorization" not in sent.headers and "x-api-key" not in sent.headers
    assert [i.dated_by for i in got.items] == ["submitted", "submitted"]


def test_without_its_key_a_provider_is_not_asked_and_the_err_names_the_variable(monkeypatch):
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    seen: list = []
    said = sources.fetch("serper", "q", "2026-12-01", "2026-12-06", 5, client=client_for(HOSTS, seen), now=NOW)
    assert said == Err("serper: no key in the environment (SERPER_API_KEY)") and seen == []


@pytest.mark.parametrize(("status", "text", "words"), [(401, "Unauthorized", "HTTP 401"), (200, "<html>", "not JSON")],
                         ids=["refused", "not-json"])
def test_a_refusal_or_a_page_that_is_not_json_is_an_err_and_no_fetch(status, text, words, monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-tavily")
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(status, text=text)))
    match sources.fetch("tavily", "q", "2026-12-01", "2026-12-06", 5, client=client, now=NOW):
        case Err(reason):
            assert words in reason and "tavily" in reason and "test-tavily" not in reason
        case other:
            raise AssertionError(other)


# --- the saved fetch, the ticks and the guard (C4, C5) ------------------------------------------------------------


def fetched(as_of: str = "2026-12-04") -> Fetch:
    items = sources.parse("serper", SERPER, NOW).value
    return news.new("serper", "Hallerbruck bridge", "2026-11-25", "2026-12-06", as_of, NOW, items)


def test_a_new_fetch_keeps_every_item_the_guard_allows_and_none_it_does_not():
    got = fetched(as_of="2026-12-03")
    assert [(i.published, i.kept) for i in got.items] == [
        ("2026-12-04", False), ("2026-12-03", True), ("2026-11-28", True), ("unknown", True)]
    assert [news.blocked(i, got.as_of) for i in got.items] == [True, False, False, False]


def test_an_item_dated_after_the_as_of_date_cannot_be_kept_and_an_undated_one_can():
    got = fetched(as_of="2026-12-03")
    match news.keep(got, [1, 2]):
        case Err(reason):
            assert "item 1" in reason and "2026-12-04" in reason and "as of 2026-12-03" in reason
        case other:
            raise AssertionError(other)
    kept = news.keep(got, [4]).value
    assert [i.kept for i in kept.items] == [False, False, False, True]
    assert news.state(kept) == {"news": [{"published": "unknown", "source": "Tagblatt",
                                          "title": "Bridge opening pencilled in", "snippet": ""}]}


def test_keeping_an_item_that_is_not_in_the_fetch_is_refused():
    assert news.keep(fetched(), [9]) == Err("there is no item 9: the fetch has 4")


def test_the_state_holds_the_kept_items_newest_first_with_the_undated_last():
    state = news.state(fetched())
    assert [n["published"] for n in state["news"]] == ["2026-12-04", "2026-12-03", "2026-11-28", "unknown"]
    assert all(set(n) == STATE_FIELDS for n in state["news"])
    assert news.state(fetched(), key="evidence").keys() == {"evidence"}


def test_a_saved_fetch_gives_the_same_state_bytes_after_it_is_written_and_read_again(tmp_path):
    got = news.keep(fetched(), [2, 3]).value
    path = tmp_path / "bridge.fetch.json"
    path.write_text(news.dump(got))
    again = news.load(path).value
    assert again == got
    assert canonical(news.state(again)) == canonical(news.state(got))
    assert news.dump(again) == path.read_text()  # and writing it again changes no byte


def test_the_saved_fetch_says_who_was_asked_what_and_when_and_keeps_the_url(tmp_path):
    saved = json.loads(news.dump(fetched()))
    assert {k: saved[k] for k in ("provider", "query", "from", "to", "as_of", "fetched_at")} == {
        "provider": "serper", "query": "Hallerbruck bridge", "from": "2026-11-25", "to": "2026-12-06",
        "as_of": "2026-12-04", "fetched_at": "2026-12-06T09:30:00Z"}
    assert saved["items"][0]["url"].startswith("https://") and saved["items"][1]["raw_date"] == "3 days ago"


@pytest.mark.parametrize(("text", "words"), [
    ("{", "not JSON"), ("[]", "not a saved fetch"), (json.dumps({"provider": "serper"}), "missing"),
    (json.dumps({"provider": "serper", "query": "q", "from": "2026-12-01", "to": "2026-12-02", "as_of": "2026-12-02",
                 "fetched_at": "2026-12-06T09:30:00Z", "items": [{"title": "t"}]}), "item 1"),
], ids=["broken", "a-list", "fields-missing", "item-incomplete"])
def test_a_file_that_is_not_a_saved_fetch_is_an_err_with_the_reason(tmp_path, text, words):
    path = tmp_path / "x.json"
    path.write_text(text)
    match news.load(path):
        case Err(reason):
            assert words in reason
        case other:
            raise AssertionError(other)


def test_a_saved_fetch_edited_to_keep_a_blocked_item_does_not_load(tmp_path):
    saved = json.loads(news.dump(fetched(as_of="2026-12-03")))
    saved["items"][0]["kept"] = True
    path = tmp_path / "x.json"
    path.write_text(json.dumps(saved))
    match news.load(path):
        case Err(reason):
            assert "item 1" in reason and "as of 2026-12-03" in reason
        case other:
            raise AssertionError(other)


# --- the provider's own entry is kept, and the count is held -------------------------------------------------------


def test_the_saved_fetch_keeps_every_item_as_the_provider_gave_it(tmp_path):
    got = fetched()
    assert got.items[0].raw == SERPER["news"][0] and got.items[1].raw["position"] == 2
    saved = json.loads(news.dump(got))
    assert saved["items"][0]["raw"] == SERPER["news"][0]
    path = tmp_path / "bridge.fetch.json"
    path.write_text(news.dump(got))
    assert news.load(path).value == got and news.dump(news.load(path).value) == path.read_text()
    sent = canonical(news.state(got))
    assert "position" not in sent and "link" not in sent  # what only the provider's entry has never reaches a judge


@pytest.mark.parametrize("provider", ["serper", "tavily", "firecrawl", "hn"])
def test_every_providers_entry_is_kept_whole(provider):
    name = {"serper": "news", "tavily": "results", "firecrawl": "news", "hn": "hits"}[provider]
    holder = ANSWERS[provider]["data"] if provider == "firecrawl" else ANSWERS[provider]
    items = sources.parse(provider, ANSWERS[provider], NOW).value
    assert items[0].raw == holder[name][0]


def test_a_saved_fetch_from_before_the_entries_were_kept_still_loads(tmp_path):
    saved = json.loads(news.dump(fetched()))
    del saved["returned"]
    for item in saved["items"]:
        del item["raw"]
    path = tmp_path / "old.fetch.json"
    path.write_text(json.dumps(saved))
    old = news.load(path).value
    assert old.returned is None and all(i.raw is None for i in old.items)
    assert canonical(news.state(old)) == canonical(news.state(fetched()))  # and gives the same state


def test_an_entry_kept_in_a_saved_fetch_has_to_be_an_object(tmp_path):
    saved = json.loads(news.dump(fetched()))
    saved["items"][0]["raw"] = "a sentence"
    path = tmp_path / "x.json"
    path.write_text(json.dumps(saved))
    match news.load(path):
        case Err(reason):
            assert "item 1" in reason and "raw" in reason
        case other:
            raise AssertionError(other)


def test_a_provider_that_returns_more_than_was_asked_is_cut_to_the_count_and_the_fetch_says_so(monkeypatch):
    monkeypatch.setenv("SERPER_API_KEY", "test-serper")
    got = sources.fetch("serper", "Hallerbruck bridge", "2026-11-25", "2026-12-06", 2, client=client_for(HOSTS, []),
                        now=NOW).value
    assert len(got.items) == 2 and got.returned == 4  # the answer held four items with a link
    assert [i.title for i in got.items] == [e["title"] for e in SERPER["news"][:2]]  # the first ones, in its order
    assert "serper returned 4 items for a count of 2" in news.table(got)
    whole = sources.fetch("serper", "Hallerbruck bridge", "2026-11-25", "2026-12-06", 8, client=client_for(HOSTS, []),
                          now=NOW).value
    assert (len(whole.items), whole.returned) == (4, 4) and "returned" not in news.table(whole)


def test_an_answer_whose_items_have_no_snippet_field_gives_items_with_an_empty_one():
    # Serper's news answer to a one-word query on 2026-12-06 had title, link, date, source and imageUrl, and no snippet.
    bare = {"news": [{"title": "Hallerbruck approves its bridge", "link": "https://tagblatt.example/a",
                      "date": "1 day ago", "source": "Tagblatt", "imageUrl": "https://tagblatt.example/a.jpg"}]}
    (item,) = sources.parse("serper", bare, NOW).value
    assert item.snippet == "" and news.for_state(item)["snippet"] == ""


# --- into a case file, and out again with the same bytes (C4) ---------------------------------------------------

CASE = {
    "judge": {"kind": "function", "ref": "cli_judges:against"},
    "state": {"question": "Will Hallerbruck build the bridge?", "news": ["an old item"]},
    "questions": {"against": {"type": "noul", "instructions": "Does the news speak against it?"}},
    "target": {"p": "against"}, "estimator": "loo", "line": 0.05,
}


def test_into_a_case_file_the_news_replaces_the_list_and_every_item_becomes_a_fact(tmp_path):
    got = news.keep(fetched(), [2, 3]).value
    case = news.into(CASE, got).value
    assert case["state"]["question"] == CASE["state"]["question"]  # what else the state holds stays
    assert case["state"]["news"] == news.state(got)["news"]
    assert case["list_facts"] == [{"path": ["news"], "prefix": "n"}]
    assert news.into(case, got).value == case  # and doing it twice adds no second entry
    assert CASE["state"]["news"] == ["an old item"]  # the case handed in is not changed

    path = tmp_path / "case.json"
    path.write_text(json.dumps(case))
    spec = load_case(path).value
    assert spec.case.players == ("n0", "n1")
    sent = render(spec.case, frozenset(spec.case.players))
    assert canonical(sent["news"]) == canonical(news.state(got)["news"])  # the bytes a judge gets are the fetch's


def test_into_a_case_that_named_facts_in_the_old_list_those_facts_and_their_stories_go(tmp_path):
    old = {**CASE, "state": {"tape": "flat", "news": ["a", "b"]},
           "facts": [{"id": "first", "path": ["news", 0]}, {"id": "second", "path": ["news", 1]},
                     {"id": "tape", "path": ["tape"], "replace": "no price given"}],
           "stories": [["first", "second"], ["tape"]]}
    got = news.keep(fetched(), [2, 3]).value
    case = news.into(old, got).value
    assert case["facts"] == [{"id": "tape", "path": ["tape"], "replace": "no price given"}]  # not in the list: kept
    assert case["stories"] == [["tape"]]
    assert news.dropped(old, "news") == ["first", "second"]
    path = tmp_path / "case.json"
    path.write_text(json.dumps(case))
    assert load_case(path).value.case.players == ("n0", "n1", "tape")


def test_into_a_case_whose_state_is_not_an_object_is_refused():
    assert news.into({**CASE, "state": "a sentence"}, fetched()) == Err(
        "the case's state is not a JSON object, so the news has no field to go into")


# --- the command -------------------------------------------------------------------------------------------------


def test_news_fetch_without_pay_says_what_would_be_asked_and_asks_nothing(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(sources, "send", lambda *a, **k: (_ for _ in ()).throw(AssertionError("asked")))
    out = tmp_path / "bridge.fetch.json"
    code = main(["news", "fetch", "--provider", "serper", "--query", "Hallerbruck bridge", "--from", "2026-11-25",
                 "--to", "2026-12-02", "--out", str(out)])
    said = capsys.readouterr().out
    assert code == 0 and not out.exists()
    assert "POST https://google.serper.dev/news" in said and "cd_min:11/25/2026" in said
    assert said.rstrip().endswith("nothing was asked: add --pay to ask")


def test_news_fetch_with_pay_writes_the_fetch_and_shows_it(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(sources, "send", lambda request, **k: Ok(SERPER))
    monkeypatch.setattr(sources, "utc_now", lambda: NOW)
    out = tmp_path / "bridge.fetch.json"
    args = ["news", "fetch", "--provider", "serper", "--query", "Hallerbruck bridge", "--from", "2026-11-25",
            "--to", "2026-12-06", "--as-of", "2026-12-03", "--out", str(out), "--pay"]
    assert main(args) == 0
    said = capsys.readouterr().out
    got = news.load(out).value
    assert (got.as_of, [i.kept for i in got.items]) == ("2026-12-03", [False, True, True, True])
    assert "after the as-of date" in said and "Hallerbruck Anzeiger" in said
    assert main(args) == 1  # a saved fetch is not fetched over
    assert "already exists" in capsys.readouterr().err


def test_news_fetch_without_the_key_exits_one_and_writes_nothing(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    out = tmp_path / "x.fetch.json"
    code = main(["news", "fetch", "--provider", "tavily", "--query", "q", "--from", "2026-12-01", "--to", "2026-12-02",
                 "--out", str(out), "--pay"])
    assert code == 1 and not out.exists()
    assert "no key in the environment (TAVILY_API_KEY)" in capsys.readouterr().err


@pytest.fixture
def saved(tmp_path):
    path = tmp_path / "bridge.fetch.json"
    path.write_text(news.dump(fetched(as_of="2026-12-03")))
    return path


def test_news_show_lists_every_item_with_its_number_its_date_and_how_it_was_dated(saved, capsys):
    assert main(["news", "show", str(saved)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "serper" in lines[0] and "Hallerbruck bridge" in lines[0] and "as of 2026-12-03" in lines[0]
    rows = [line for line in lines if line[:2].strip().isdigit()]
    assert len(rows) == 4
    assert "after the as-of date" in rows[0] and "url" in rows[0]
    assert "kept" in rows[1] and "relative" in rows[1] and "unknown" in rows[3]


def test_a_fetch_whose_every_item_is_after_the_as_of_date_says_what_to_do():
    said = news.table(fetched(as_of="2026-11-01"))
    assert "Kept: 1 of 4" in said  # the undated item is not blocked, so it is kept
    assert "fetch again with a range that ends on that day" not in said  # and so not every item is after the day
    dated_only = news.new("serper", "q", "2026-11-25", "2026-12-06", "2026-11-01", NOW,
                          sources.parse("serper", SERPER, NOW).value[:3])
    assert "Every item is dated after 2026-11-01" in news.table(dated_only)


def test_news_keep_sets_the_ticks_and_refuses_a_blocked_item_without_writing(saved, capsys):
    before = saved.read_text()
    assert main(["news", "keep", str(saved), "1", "2"]) == 1
    assert "item 1" in capsys.readouterr().err and saved.read_text() == before
    assert main(["news", "keep", str(saved), "3"]) == 0
    assert [i.kept for i in news.load(saved).value.items] == [False, False, True, False]
    assert main(["news", "keep", str(saved), "--all"]) == 0  # all the guard allows
    assert [i.kept for i in news.load(saved).value.items] == [False, True, True, True]


def test_news_state_prints_the_state_and_into_a_case_file_writes_it_there(saved, tmp_path, capsys):
    assert main(["news", "state", str(saved)]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed == news.state(news.load(saved).value)

    case = tmp_path / "case.json"
    case.write_text(json.dumps(CASE))
    assert main(["news", "state", str(saved), "--into", str(case)]) == 0
    written = json.loads(case.read_text())
    assert written["state"]["news"] == printed["news"] and written["list_facts"] == [{"path": ["news"], "prefix": "n"}]
    assert written["questions"] == CASE["questions"]
    assert main(["news", "state", str(saved), "--into", str(tmp_path / "missing.json")]) == 1
    assert "copy a case file" in capsys.readouterr().err


# --- the core stays the core -----------------------------------------------------------------------------------

PROBE = """
import sys
from movedby.cli import main
import movedby.play.news, movedby.play.sources
code = main(["news", "show", sys.argv[1]])
loaded = sorted({m.split(".")[0] for m in sys.modules} & {"matplotlib", "PySide6", "shiboken6"})
print(loaded)
sys.exit(1 if loaded or code else 0)
"""


def test_the_news_commands_load_neither_qt_nor_matplotlib(saved):
    import subprocess
    import sys

    done = subprocess.run([sys.executable, "-c", PROBE, str(saved)], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "[]" in done.stdout
