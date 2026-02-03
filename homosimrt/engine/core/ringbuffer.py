from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Deque, Generic, Iterable, TypeVar


T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class TimedValue(Generic[T]):
    t: float
    value: T


class RingBuffer(Generic[T]):
    def __init__(self, *, maxlen: int):
        if maxlen <= 0:
            raise ValueError("maxlen must be > 0")
        self._buf: Deque[TimedValue[T]] = deque(maxlen=maxlen)

    def append(self, t: float, value: T) -> None:
        self._buf.append(TimedValue(t=t, value=value))

    def iter(self) -> Iterable[TimedValue[T]]:
        return list(self._buf)

    def window(self, *, t_min: float) -> list[TimedValue[T]]:
        return [x for x in self._buf if x.t >= t_min]

    def clear(self) -> None:
        self._buf.clear()

