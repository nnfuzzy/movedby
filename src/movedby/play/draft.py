"""The playground's case while it is put together: a state, the news ticked into it, one question.

A draft is the content of a case file (`movedby.casefile`'s format, unchanged), the saved
fetch its news came from, and the place the file has, if it has one yet. Every step returns
a new draft or the reason it cannot be taken; nothing here asks a judge or a provider, and
only `save` and `moved` write a file.

    draft = taken(blank(), text).value                 a bare state, or a whole case file, from JSON text
    draft = fetched(draft, fetch).value                a saved fetch's kept items as `state.news`, each a fact
    draft = ticked(draft, [1, 3]).value                exactly these items
    draft = asked(draft, "direction", "choice", "Where does it close?", "fall: ...\\nrise: ...", "fall").value
    spec(draft)                                        the case as the library reads it, or its problems
    save(draft)                                        the case file, and the fetch beside it

**A bare state** has no facts of its own, and a case without facts explains nothing. So
each of its top-level fields is taken as one fact, and each item of a top-level list as
one. Left out, a list item is deleted and a field reads "not given". A case file brings
its own facts and is taken as it is.

**One question.** The window edits the first question of a case and leaves the others as
they are. The target follows the question: the probability of a yes/no, one option of a
choice, the expected level of a score.

This module is plain values. It loads neither Qt nor matplotlib.
"""

import json
import os
import shutil
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from movedby.case import BadCase
from movedby.casefile import Spec, spec_of
from movedby.judges import Decisions, Judge, Kairos, TypeSafe
from movedby.play import news
from movedby.play.model import Row, cannot
from movedby.play.news import Fetch
from movedby.play.sources import SOURCES
from movedby.report import money, problem_text
from movedby.result import Err, Ok, Result
from movedby.run import Ask, prepare

VENDORS: dict[str, type[TypeSafe | Kairos | Decisions]] = {"jev": TypeSafe, "kairos": Kairos, "decisions": Decisions}
KINDS = {"yes/no": "noul", "choice": "choice", "score": "score"}  # what the window calls a type: the form's own name
ABSENT = "not given"  # what stands in a bare state's field when that fact is left out
UNSAVED = Path("unsaved-case.json")  # where a case without a place would lie: its ledger is never written
BLANK: dict = {
    "judge": {"kind": "jev"},
    "state": {},
    "questions": {"q": {"type": "noul", "instructions": ""}},
    "target": {"p": "q"},
    "estimator": "loo",
    "line": 0.05,
    "budget": {"usd": 0.10},
}


@dataclass(frozen=True, slots=True)
class Draft:
    raw: Mapping  # the case file's content, as it would be written
    fetch: Fetch | None = None  # the saved fetch `state.news` was built from
    path: Path | None = None  # where the case file is, or will be; None until a place is chosen
    said: str = ""  # what the last step has to tell the reader


@dataclass(frozen=True, slots=True)
class Question:
    """The first question of a draft, as the window's fields hold it."""

    id: str
    kind: str  # "noul", "choice" or "score"
    instructions: str
    criteria: str  # one line an option (`option: what it means`), a level, or `true:` / `false:`
    option: str  # the option of a choice the target reads; empty otherwise
    others: int  # further questions in the case, which the window does not edit


def copy(raw: Mapping) -> dict:
    return json.loads(json.dumps(raw))


def blank() -> Draft:
    """A case with nothing in it and no place."""
    return Draft(copy(BLANK))


# --- a state comes in -------------------------------------------------------------------------------------------


def is_case(raw: object) -> bool:
    """Whether `raw` is a case file's content and not a bare state."""
    return isinstance(raw, dict) and isinstance(raw.get("state"), dict) and isinstance(raw.get("questions"), dict)


def facts_for(state: Mapping) -> dict:
    """A bare state's facts: each top-level field, and each item of a top-level list."""
    lists = [{"path": [key], "prefix": f"{key}_"} for key, value in state.items() if isinstance(value, list)]
    fields = [{"id": key, "path": [key], "replace": ABSENT} for key, value in state.items()
              if not isinstance(value, list)]
    return {"list_facts": lists, "facts": fields}


def with_state(draft: Draft, state: dict) -> Draft:
    raw = {k: v for k, v in copy(draft.raw).items() if k not in ("stories", "facts", "list_facts")}
    raw["state"] = state
    raw.update(facts_for(state))
    fields = len(raw["facts"])
    items = sum(len(state[e["path"][0]]) for e in raw["list_facts"])
    said = (f"A bare state: its {fields} field(s) and {items} list item(s) are its facts. "
            "The question and the plan are as they were.")
    return Draft(raw, None, draft.path, said)


def parsed(text: str, what: str) -> Result[dict, str]:
    try:
        raw = json.loads(text)
    except ValueError as broken:
        return Err(f"{what} is not JSON: {broken}")
    if not isinstance(raw, dict):
        return Err(f"{what} is not a JSON object: a state here is an object with named fields, "
                   "and a case file is one too")
    return Ok(raw)


def taken(draft: Draft, text: str) -> Result[Draft, str]:
    """`text` as the draft's state, or as its whole case when it is a case file. The place stays."""
    match parsed(text, "the text"):
        case Ok(raw):
            pass
        case Err() as bad:
            return bad
    if is_case(raw):
        return Ok(Draft(raw, None, draft.path, "A case file: its facts, question, target and plan came with it."))
    return Ok(with_state(draft, raw))


def fetch_file(path: Path) -> Path:
    """Where the saved fetch of the case at `path` lies: beside it."""
    return path.with_name(f"{path.stem}.fetch.json")


def named_otherwise(path: Path, raw: Mapping) -> tuple[Path, Fetch] | None:
    """The one saved fetch in the case's folder whose kept items are the case's news, under whatever name.

    `movedby news fetch --out` lets the reader name the file. Two files that both hold the news, or none, is None.
    """
    state = raw.get("state")
    held = state.get("news") if isinstance(state, Mapping) else None
    if not isinstance(held, list) or not held:
        return None
    found = []
    for other in sorted(path.parent.glob("*.fetch.json")):
        match news.load(other):
            case Ok(fetch) if news.state(fetch)["news"] == held:
                found.append((other, fetch))
    return found[0] if len(found) == 1 else None


def opened(path: Path) -> Result[Draft, str]:
    """The file at `path` as a draft: a case file with the fetch beside it, or a bare state without a place."""
    path = Path(path)
    try:
        text = path.read_text()
    except (OSError, UnicodeError) as e:
        return Err(f"{path}: {e}")
    match parsed(text, str(path)):
        case Ok(raw):
            pass
        case Err() as bad:
            return bad
    if not is_case(raw):
        state = with_state(blank(), raw)
        return Ok(replace(state, said=f"{path.name} is a bare state and stays as it is. {state.said} "
                                      "Choose a place for the case before anything is asked."))
    beside = fetch_file(path)
    if not beside.exists():
        own = named_otherwise(path, raw)
        if own is None:
            return Ok(Draft(raw, None, path))
        return Ok(Draft(raw, own[1], path, f"{own[0].name} holds this case's news. It stays as it is; a tick is "
                                            f"saved to {beside.name}."))
    match news.load(beside):
        case Ok(fetch):
            return Ok(Draft(raw, fetch, path))
        case Err(reason):
            return Ok(Draft(raw, None, path, f"The fetch beside the case was not read: {reason}"))
    return Ok(Draft(raw, None, path))


# --- the news -------------------------------------------------------------------------------------------------


def fetched(draft: Draft, fetch: Fetch) -> Result[Draft, str]:
    """The draft with `fetch`'s kept items as `state.news`, each a fact."""
    gone = news.dropped(draft.raw)
    match news.into(draft.raw, fetch):
        case Ok(raw):
            said = f"removed with the old list: the facts {', '.join(gone)}" if gone else ""
            return Ok(Draft(raw, fetch, draft.path, said))
        case Err() as bad:
            return bad
    return Err("the news could not be put into the state")


def ticked(draft: Draft, numbers: Sequence[int]) -> Result[Draft, str]:
    """The draft with exactly the items `numbers` kept (counted from 1). A blocked item is refused."""
    if draft.fetch is None:
        return Err("no news was fetched: there is nothing to tick")
    match news.keep(draft.fetch, numbers):
        case Ok(fetch):
            return fetched(draft, fetch)
        case Err() as bad:
            return bad
    return Err("the ticks could not be taken")


def regarded(draft: Draft, as_of: str) -> Result[Draft, str]:
    """The draft's fetch under another as-of day: an item dated after it is no longer kept."""
    if draft.fetch is None:
        return Err("no news was fetched: the as-of day is the next fetch's")
    if not news.is_day(as_of):
        return Err(f"the as-of day needs to be YYYY-MM-DD: {as_of!r}")
    items = tuple(replace(i, kept=i.kept and not news.blocked(i, as_of)) for i in draft.fetch.items)
    return fetched(draft, replace(draft.fetch, as_of=as_of, items=items))


# --- the question -----------------------------------------------------------------------------------------------


def criteria_text(kind: str, criteria: object) -> str:
    if kind == "score" and isinstance(criteria, list):
        return "\n".join(str(level) for level in criteria)
    if isinstance(criteria, Mapping):
        return "\n".join(f"{name}: {meaning}" for name, meaning in criteria.items())
    return ""


def question(draft: Draft) -> Question:
    """The draft's first question as the window's fields hold it."""
    questions = draft.raw.get("questions")
    if not isinstance(questions, Mapping) or not questions:
        return Question("", "noul", "", "", "", 0)
    qid, q = next(iter(questions.items()))
    q = q if isinstance(q, Mapping) else {}
    kind = str(q.get("type", "noul"))
    target = draft.raw.get("target")
    option = ""
    if kind == "choice" and isinstance(q.get("criteria"), Mapping) and q["criteria"]:
        option = next(iter(q["criteria"]))
        if isinstance(target, Mapping) and target.get("choice") == qid and target.get("option") in q["criteria"]:
            option = str(target["option"])
    return Question(str(qid), kind, str(q.get("instructions", "")), criteria_text(kind, q.get("criteria")), option,
                    len(questions) - 1)


def named_lines(text: str, what: str) -> Result[dict[str, str], str]:
    out: dict[str, str] = {}
    for line in (ln.strip() for ln in text.splitlines()):
        if not line:
            continue
        name, colon, meaning = line.partition(":")
        if not colon or not name.strip():
            return Err(f"{what}, one a line as `option: what it means`; this line has no name before a colon: {line!r}")
        if name.strip() in out:
            return Err(f"`{name.strip()}` is there twice")
        out[name.strip()] = meaning.strip()
    return Ok(out)


def criteria_of(kind: str, text: str) -> Result[object, str]:
    """The criteria of a question from the lines of its field; None for a yes/no without any."""
    match kind:
        case "choice":
            match named_lines(text, "a choice needs its options"):
                case Ok(options) if options:
                    return Ok(options)
                case Ok(_):
                    return Err("a choice needs its options, one a line as `option: what it means`")
                case Err() as bad:
                    return bad
        case "score":
            levels = [ln.strip() for ln in text.splitlines() if ln.strip()]
            return Ok(levels) if levels else Err("a score needs its levels, one a line, the lowest first")
        case "noul":
            match named_lines(text, "a yes/no takes `true:` and `false:`"):
                case Ok(sides) if set(sides) <= {"true", "false"}:
                    return Ok(sides or None)
                case Ok(_):
                    return Err("a yes/no takes no criteria, or the two lines `true: ...` and `false: ...`")
                case Err() as bad:
                    return bad
    return Err(f"{kind!r} is not a type of question: {', '.join(KINDS.values())}")


def asked(draft: Draft, qid: str, kind: str, instructions: str, criteria: str, option: str) -> Result[Draft, str]:
    """The draft with its first question replaced, and the target moved to it when the question changed."""
    qid = qid.strip()
    if not qid:
        return Err("the question needs an id: the name its answer is read under")
    match criteria_of(kind, criteria):
        case Ok(found):
            pass
        case Err() as bad:
            return bad
    q: dict = {"type": kind, "instructions": instructions}
    if found is not None:
        q["criteria"] = found
    if kind == "choice":
        option = option or next(iter(q["criteria"]))
        if option not in q["criteria"]:
            return Err(f"the target's option `{option}` is not one of the question's: {', '.join(q['criteria'])}")
        base: dict = {"choice": qid, "option": option}
    elif kind == "score":
        base = {"expected": qid}
    else:
        base = {"p": qid}
    raw = copy(draft.raw)
    given = raw.get("questions")
    old: dict = given if isinstance(given, dict) else {}
    first = next(iter(old), None)
    if qid != first and qid in old:
        return Err(f"the case already has another question called `{qid}`")
    raw["questions"] = {qid: q, **{name: other for name, other in old.items() if name != first}}
    target = raw.get("target")
    plain = {k: v for k, v in target.items() if k not in ("reference", "outcome", "rule")} \
        if isinstance(target, dict) else None
    if plain != base:  # the same question and option: what else the target carries is kept
        raw["target"] = base
    return Ok(Draft(raw, draft.fetch, draft.path))


# --- the case as the library reads it ---------------------------------------------------------------------------


def spec(draft: Draft, judge: Judge | None = None) -> Result[Spec, BadCase]:
    """The draft as a spec, with its ledger beside its place; with `judge`, that judge in the file's place."""
    match spec_of(copy(draft.raw), draft.path or UNSAVED):
        case Ok(found):
            return Ok(found if judge is None else replace(found, judge=judge))
        case Err() as bad:
            return bad
    return Err(BadCase(("the case could not be read",)))


def judges(draft: Draft) -> dict[str, Judge]:
    """The three vendors' judges. The case's own keeps what the file says of it; the others are the defaults."""
    out: dict[str, Judge] = {name: make() for name, make in VENDORS.items()}
    match spec(draft):
        case Ok(found) if found.judge.name in out:
            out[found.judge.name] = found.judge
    return out


def needs(judge: Judge) -> str | None:
    """The name of the key `judge` needs and the environment does not have; None when it can be asked."""
    key_env = getattr(judge, "key_env", None)
    if not key_env or getattr(judge, "api_key", None) or os.environ.get(key_env):
        return None
    return str(key_env)


def provider_needs(provider: str) -> str | None:
    """The name of the key `provider` needs and the environment does not have."""
    key_env = SOURCES[provider].key_env
    return None if not key_env or os.environ.get(key_env) else key_env


def sent(draft: Draft, the_judges: Mapping[str, Judge]) -> list[tuple[str, str]]:
    """For each judge, the body of the request with every fact, as JSON; or why it is not asked."""
    match spec(draft):
        case Ok(found):
            pass
        case Err(bad):
            return [(name, problem_text(bad)) for name in the_judges]
    everyone = (Ask(frozenset(found.case.players)),)
    out = []
    for name, judge in the_judges.items():
        refusal = cannot(judge, found.case.questions)
        if refusal is not None:
            out.append((name, f"not asked: {refusal}"))
            continue
        request = prepare(judge, found.case, everyone)[0][1]
        out.append((name, json.dumps(request.get("body", request), indent=1, ensure_ascii=False, sort_keys=True)))
    return out


def pay_label(rows: Sequence[Row]) -> str:
    """The quotes of several judges as one button's label: the calls a click asks, and what they cost at most."""
    owed = [r.quote for r in rows if r.quote.calls]
    calls = sum(q.calls for q in owed)
    unpriced = sum(q.calls for q in owed if q.upper_usd is None)
    known = sum(q.upper_usd for q in owed if q.upper_usd is not None)
    count = "1 call" if calls == 1 else f"{calls} calls"
    if not unpriced:
        return f"Pay: {count}, at most {money(known)}"
    if unpriced == calls:
        return f"Pay: {count}, no price known"
    return f"Pay: {count}, at most {money(known)} for {calls - unpriced}, no price known for {unpriced}"


# --- the files ----------------------------------------------------------------------------------------------------


def text(draft: Draft) -> str:
    """The draft as the text of its case file."""
    return json.dumps(draft.raw, indent=1, ensure_ascii=False) + "\n"


def aside(path: Path, fetch: Fetch) -> Path:
    """Where an earlier fetch goes when a new one takes its file: named by the time it was fetched."""
    stamp = "".join(c for c in fetch.fetched_at if c.isalnum())
    return path.with_name(f"{path.stem}.fetch.{stamp}.json")


def save(draft: Draft) -> Result[Draft, str]:
    """Write the case file and the fetch beside it. An earlier fetch is moved aside, never written over."""
    if draft.path is None:
        return Err("the case has no place yet: choose where it is saved")
    try:
        draft.path.parent.mkdir(parents=True, exist_ok=True)
        draft.path.write_text(text(draft))
        if draft.fetch is not None:
            beside = fetch_file(draft.path)
            if beside.exists():
                match news.load(beside):
                    case Ok(before) if (before.provider, before.query, before.fetched_at) != (
                            draft.fetch.provider, draft.fetch.query, draft.fetch.fetched_at):
                        beside.rename(aside(draft.path, before))
            beside.write_text(news.dump(draft.fetch))
    except OSError as e:
        return Err(f"{draft.path}: {e.strerror or e}")
    return Ok(draft)


def moved(draft: Draft, path: Path) -> Result[Draft, str]:
    """The draft at another place: its case file and fetch written there, its ledger copied. The old place stays."""
    path = Path(path)
    there = replace(draft, path=path)
    try:
        match spec(draft), spec(there):
            case Ok(old), Ok(new) if draft.path is not None and old.ledger.exists() and not new.ledger.exists():
                new.ledger.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(old.ledger, new.ledger)
    except OSError as e:
        return Err(f"{path}: {e.strerror or e}")
    return save(there)
