"""What every judge shares: the closed set of ask errors, what a served answer holds, one POST.

A judge has three parts: `request(state, questions)` (pure: the URL and the body, never the
key), `send(request)` (the one network call, no retry) and `parse(body)` (pure). A refused
question is a `Refusal` answer; a refused, failed or malformed call is an `AskError`, never
a probability.
"""

import math
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

import httpx

from movedby.answers import Answer, Answers, ChoiceAnswer, ScoreAnswer
from movedby.render import canonical
from movedby.result import Err, Ok, Result


@dataclass(frozen=True, slots=True)
class Missing:
    """No key: nothing was sent."""

    name: str


@dataclass(frozen=True, slots=True)
class Transport:
    """The call did not come back with 200: `status` is None for a timeout or a dropped connection."""

    status: int | None
    detail: str


@dataclass(frozen=True, slots=True)
class Malformed:
    detail: str


@dataclass(frozen=True, slots=True)
class ModelMoved:
    """Another model answered than the one pinned."""

    pinned: str
    served: str | None


@dataclass(frozen=True, slots=True)
class OutOfRange:
    question: str
    value: object


type AskError = Missing | Transport | Malformed | ModelMoved | OutOfRange


@dataclass(frozen=True, slots=True)
class Served:
    answers: Answers
    model: str
    usage: Mapping


TOKENS_PER_CHAR = 0.5  # high for a judge that bills its characters alone (Decisions: 0.27 to 0.37)


@dataclass(frozen=True, slots=True)
class Price:
    """What a call costs in USD: per call, per input token, or not known (both None).

    A per-token judge is quoted before it is asked, from the size of its requests: at most
    `tokens_per_call` tokens with every call and `tokens_per_char` for each character of the
    request. The two are a bound, not a measurement. A judge whose billed calls are known to
    go over the default states its own.
    """

    per_call: float | None = None
    per_input_token: float | None = None
    tokens_per_call: float = 0.0
    tokens_per_char: float = TOKENS_PER_CHAR

    @property
    def known(self) -> bool:
        return self.per_call is not None or self.per_input_token is not None


@dataclass(frozen=True, slots=True)
class Limits:
    """What one request to a judge may hold, as its vendor states it. None: no limit is stated.

    A judge carries its own as `limits`; a judge without the field states none. `explain` and
    `movedby compare` read them there and refuse a case that breaks one, before any call.
    """

    questions: int | None = None
    options: tuple[int, int] | None = None  # of a choice
    levels: tuple[int, int] | None = None  # of a score


class Judge(Protocol):
    """A judge. `name` and `price` are read-only, so a frozen dataclass is one."""

    @property
    def name(self) -> str: ...

    @property
    def price(self) -> Price: ...

    def request(self, state: Mapping, questions: Mapping) -> dict: ...

    def send(self, request: Mapping) -> Result[dict, AskError]: ...

    def parse(self, body: Mapping) -> Result[Served, AskError]: ...


def cannot(judge: Judge, questions: Mapping, who: str | None = None) -> str | None:
    """The stated limit of `judge` that `questions` break, in words; None when there is none.

    Counts only. A request that is too long in tokens cannot be seen from here and comes back
    as the provider's own refusal. `who` is the name to say it with, the judge's own by default.
    """
    limits = getattr(judge, "limits", None)
    if limits is None:
        return None
    who = who or judge.name
    if limits.questions is not None and len(questions) > limits.questions:
        return f"{who} takes at most {limits.questions} questions in one request; this case asks {len(questions)}"
    for name, q in questions.items():
        criteria = q.get("criteria") if isinstance(q, Mapping) else None
        match q.get("type") if isinstance(q, Mapping) else None:
            case "choice" if limits.options is not None and isinstance(criteria, Mapping):
                low, high = limits.options
                if not low <= len(criteria) <= high:
                    return f"{who} takes {low} to {high} options in a choice; `{name}` has {len(criteria)}"
            case "score" if limits.levels is not None and isinstance(criteria, Sequence):
                low, high = limits.levels
                if not low <= len(criteria) <= high:
                    return f"{who} takes {low} to {high} levels in a score; `{name}` has {len(criteria)}"
    return None


def ask(judge: Judge, state: Mapping, questions: Mapping) -> Result[Served, AskError]:
    """One call: request, send, parse."""
    match judge.send(judge.request(state, questions)):
        case Ok(body):
            return judge.parse(body)
        case Err() as failed:
            return failed


def post(
    url: str,
    body: Mapping,
    *,
    key_env: str,
    api_key: str | None,
    timeout: float,
    client: httpx.Client | None,
) -> Result[dict, AskError]:
    """One POST with a bearer key: the decoded JSON object, or why there is none."""
    secret = api_key or os.environ.get(key_env)
    if not secret:
        return Err(Missing(key_env))
    headers = {"Authorization": f"Bearer {secret}", "Content-Type": "application/json"}
    content = canonical(body).encode()  # exactly the bytes the cache key is made of
    try:
        if client is None:
            response = httpx.post(url, content=content, headers=headers, timeout=timeout)
        else:
            response = client.post(url, content=content, headers=headers, timeout=timeout)
    except httpx.HTTPError as e:
        return Err(Transport(None, f"{type(e).__name__}: {e}"))
    if response.status_code != 200:
        return Err(Transport(response.status_code, response.text[:300]))
    try:
        data = response.json()
    except ValueError:
        return Err(Malformed(f"not JSON: {response.text[:200]}"))
    if not isinstance(data, dict):
        return Err(Malformed(f"not a JSON object: {str(data)[:200]}"))
    return Ok(data)


def probability(question: str, x) -> Result[float, AskError]:
    if isinstance(x, bool) or not isinstance(x, int | float) or not 0 <= x <= 1:
        return Err(OutOfRange(question, x))
    return Ok(float(x))


def distribution(question: str, probs: Mapping) -> Result[dict[str, float], AskError]:
    out = {}
    for option, x in probs.items():
        match probability(question, x):
            case Ok(p):
                out[str(option)] = p
            case Err() as failed:
                return failed
    return Ok(out)


def confidence(question: str, x) -> Result[float | None, AskError]:
    if x is None:
        return Ok(None)
    return probability(question, x)


def score(question: str, x) -> Result[float | None, AskError]:
    """A provider's own score: a finite number, or absent."""
    if x is None:
        return Ok(None)
    if isinstance(x, bool) or not isinstance(x, int | float):
        return Err(OutOfRange(question, x))
    try:  # JSON carries integers of any size; one too large for a float is no score
        finite = math.isfinite(x)
    except OverflowError:
        finite = False
    return Ok(float(x)) if finite else Err(OutOfRange(question, x))


def graded(question: str, kind: str, probs, raw: Mapping) -> Result[Answer, AskError]:
    """A choice or a score from its probabilities (`{option: p}`) and the provider's own pick."""
    if not isinstance(probs, Mapping):
        return Err(Malformed(f"answer to {question!r}: its probabilities are not listed by option"))
    conf, own = confidence(question, raw.get("confidence")), score(question, raw.get("score"))
    match distribution(question, probs), conf, own:
        case Ok(dist), Ok(sure), Ok(level):
            if kind == "choice":
                choice = raw.get("choice")
                return Ok(ChoiceAnswer(dist, choice if isinstance(choice, str) else None, sure))
            return Ok(ScoreAnswer(dist, score=level, confidence=sure))
        case (Err() as failed, _, _) | (_, Err() as failed, _) | (_, _, Err() as failed):
            return failed
    return Err(Malformed(f"answer to {question!r} could not be read"))


def numbers(usage: object) -> dict[str, float]:
    """The numeric fields of a provider's usage block; anything else is dropped, never raised on."""
    if not isinstance(usage, Mapping):
        return {}
    return {str(k): v for k, v in usage.items() if isinstance(v, int | float) and not isinstance(v, bool)}
