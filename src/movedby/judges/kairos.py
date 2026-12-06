"""Kairos, DMind's decision model for event trading, behind the Minara Cloud gateway.

The same typed-question endpoint as Jev (`POST /v1/systemone`, one `state`, questions of
type `noul`, `choice`, `score`), so the request and the answers are read exactly as
`movedby.judges.typesafe` reads them. Two things differ, both recorded live on
2026-11-21 (desk101):

- The gateway is asked for `DMIND/Kairos` and answers as `kairos`. That pair is the
  pin: any other name in the answer is `ModelMoved`.
- No price was measured, so `price` is unknown. A run on Kairos takes a call cap
  (`Budget(calls=...)`), or a `price` you pass yourself.

A third was learned on 2026-12-06: the gateway refuses a request with more than eight
questions (HTTP 422, "does not match the Kairos schema"; its documentation gives 1 to 8
questions for Kairos). `limits` holds that with the gateway's other stated counts (2 to 26
options in a choice, 2 to 10 levels in a score; minara.cloud/docs/system-one, read
2026-12-06), and `explain` refuses a case that breaks one before any call.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

import httpx

from movedby.judges.base import AskError, Limits, Price, Served, post
from movedby.judges.typesafe import served
from movedby.result import Result

UNPRICED = Price()  # nothing measured yet: a run takes a call cap, or a price you pass


@dataclass(frozen=True)
class Kairos:
    model: str = "DMIND/Kairos"
    answers_as: str = "kairos"
    url: str = "https://minara.cloud/v1/systemone"
    key_env: str = "KAIROS_API_KEY"
    api_key: str | None = field(default=None, repr=False)
    timeout: float = 60.0
    client: httpx.Client | None = field(default=None, repr=False, compare=False)
    name: str = "kairos"
    price: Price = UNPRICED
    limits: Limits = Limits(questions=8, options=(2, 26), levels=(2, 10))  # as the gateway documents

    def request(self, state: Mapping, questions: Mapping) -> dict:
        return {"url": self.url, "body": {"model": self.model, "state": state, "questions": questions}}

    def send(self, request: Mapping) -> Result[dict, AskError]:
        return post(request["url"], request["body"], key_env=self.key_env, api_key=self.api_key,
                    timeout=self.timeout, client=self.client)

    def parse(self, body: Mapping) -> Result[Served, AskError]:
        return served(body, self.answers_as)
