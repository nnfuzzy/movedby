From the [movedby README](https://github.com/nnfuzzy/movedby#readme): a state put together from a news search.

# News into a state

```bash
movedby news fetch --provider hn --query "NVIDIA" --from 2026-11-28 --to 2026-12-04 --out nvda.fetch.json --pay
movedby news show nvda.fetch.json                    # the items, numbered, with how each was dated
movedby news keep nvda.fetch.json 1 3 4              # tick exactly these (--all: every one the as-of date allows)
movedby news state nvda.fetch.json --into case.json  # the kept items as the case's `news`, each a fact
movedby compare case.json                            # and three judges on it: the quote first
```

A case needs a state, and the tutorials' states were written by hand. `movedby news` puts one together from a news search. Four providers are asked in their own form: `serper` (Google News with a date range, `SERPER_API_KEY`), `tavily` (topic news at basic depth, `TAVILY_API_KEY`), `firecrawl` (its news source, `FIRECRAWL_API_KEY`) and `hn` (Hacker News through Algolia's search, no key and no cost). Without `--pay` the command prints the request it would send and asks nothing.

- **A fetch is saved once and read from then on.** The file holds who was asked what and when, every item with the provider's own entry beside it (`raw`), and the ticks. The state is rebuilt from the file, byte for byte, and never fetched again: what a provider returns today it does not return tomorrow. `fetch` does not write over a file that exists.
- **An item in the state has four fields:** `published`, `source`, `title`, `snippet`. Its URL stays in the file and is not sent to a judge.
- **The as-of date is the guard.** A fetch carries one (`--as-of`, by default the range's last day). An item dated after it is listed and cannot be kept, by `keep` or by editing the file: a state that holds the outcome it is asked about explains nothing. An item nobody could date can be kept and says `unknown`.
- **Every item says how it was dated**, by the first rule that gives a date: the provider's own date where it is a date and not a phrase (`provider`; for Hacker News `submitted`, because its date is the submission time and not the article's); a date in the URL (`url`); for "3 days ago" the later day that phrase allows (`relative`); otherwise `unknown`.
- **A provider does not always do what it is asked.** Asked on 2026-12-06 for eight items of one week, Serper returned ten, two of them dated after the week's last day, every date as a phrase, and no snippet on any: its news items had a title, a link, a date and a source. So a fetch is cut to the count that was asked and says how many came back, the guard refuses what is dated too late, and an item without a snippet is a title with an empty one.
- **Nothing is picked for you.** A new fetch keeps every item the guard allows. Which items you then untick is a choice, and it is yours: the reading of a case is a reading of the items you kept.
- **A key is sent only in its provider's header.** It is read from the environment, like the judges' keys, and is not in the saved fetch, the printed request or an error.

`--into case.json` replaces the case's `news` list and makes every item a fact (`list_facts`). Facts the file named inside the old list go with it, and the command says which. The case file has to exist: copy one and give it your question.

Fetched titles and snippets are other people's text. A saved fetch is a working file of yours; this repository ships none, and its tests use invented answers in each provider's shape. The shapes were taken from the providers' pages on 2026-12-06; `uv run pytest -m live_news` asks each provider once and holds a real answer against them.

From Python: `movedby.play.sources.fetch(provider, query, start, end)` returns the fetch, and `movedby.play.news` has `keep`, `state`, `into`, `dump` and `load`.
