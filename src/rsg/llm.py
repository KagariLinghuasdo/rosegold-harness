from collections.abc import Iterable
from copy import deepcopy
from typing import Protocol

from rsg.contracts import Reply


class Provider(Protocol):
    def prepare(
        self, messages: list[dict], tools: list[dict], model: str, effort: str | None = None
    ) -> dict: ...

    async def send(self, body: dict) -> Reply: ...


class ScriptedProvider:
    def __init__(self, replies: Iterable[Reply]) -> None:
        self._replies = iter(replies)
        self.received: list[dict] = []

    def prepare(
        self, messages: list[dict], tools: list[dict], model: str, effort: str | None = None
    ) -> dict:
        body = {"model": model, "messages": messages, "tools": tools}
        if effort is not None:
            body["effort"] = effort
        return body

    async def send(self, body: dict) -> Reply:
        self.received.append(deepcopy(body))
        try:
            return next(self._replies)
        except StopIteration:
            raise RuntimeError("Scripted provider script exhausted") from None
