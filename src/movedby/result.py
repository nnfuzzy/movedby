"""Ok / Err, the one ADT every validation and I/O boundary returns.

Pattern-match where it is used; `isinstance` reads fine in tests. No combinators: a `match`
on two cases is shorter than `map` / `and_then` and shows the failure path where it happens.
The pure core returns plain values.
"""

from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True, slots=True)
class Ok[T]:
    value: T
    is_ok: ClassVar[bool] = True
    is_err: ClassVar[bool] = False


@dataclass(frozen=True, slots=True)
class Err[E]:
    error: E
    is_ok: ClassVar[bool] = False
    is_err: ClassVar[bool] = True


type Result[T, E] = Ok[T] | Err[E]
