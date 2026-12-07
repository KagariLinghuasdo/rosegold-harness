import json
import re
from datetime import UTC, datetime
from itertools import chain
from pathlib import Path
from types import TracebackType
from typing import Self
from uuid import UUID, uuid4

_EVENT_FIELDS = {"seq", "id", "parent", "kind", "time", "data"}
_SENSITIVE_FIELDS = {
    "authorization",
    "proxy_authorization",
    "api_key",
    "x_api_key",
    "deepseek_api_key",
    "token",
    "access_token",
    "refresh_token",
    "secret",
    "client_secret",
    "password",
}
_REDACTED = "[REDACTED]"


class Trace:
    def __init__(self, directory: Path, secrets: tuple[str, ...] = ()) -> None:
        # The lookahead finds overlapping secrets. Longest first covers a
        # shorter secret that starts at the same position.
        patterns = [
            re.escape(secret) for secret in sorted(set(secrets), key=len, reverse=True) if secret
        ]
        self._secret_pattern = (
            re.compile(r"(?=(" + "|".join(patterns) + r"))") if patterns else None
        )
        self._secret_characters = set("".join(secrets))
        self._replacement = "" if self._contains_secret(_REDACTED) else _REDACTED
        directory.mkdir(parents=True, exist_ok=True)
        self.run_id = str(uuid4())
        self._stream = (directory / f"{self.run_id}.jsonl").open("xb")
        self._seq = 0

    def emit(self, kind: str, data: dict, *, parent: str | None = None) -> str:
        event_id = str(uuid4())
        seq = self._seq + 1
        event = {
            "seq": seq,
            "id": event_id,
            "parent": parent,
            "kind": kind,
            "time": datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z"),
            "data": self._redact(data),
        }
        line = json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n"
        # JSON permits escaped lone surrogates, while UTF-8 cannot encode them directly.
        self._stream.write(line.encode("utf-8", errors="backslashreplace"))
        self._stream.flush()
        self._seq = seq
        return event_id

    def _redact(self, value: object) -> object:
        if isinstance(value, dict):
            return self._redact_object(value)
        if isinstance(value, (list, tuple)):
            return [self._redact(item) for item in value]
        if isinstance(value, str):
            text = self._redact_text(value)
            return self._replacement if self._contains_secret(text) else text
        return value

    def _redact_object(self, value: dict) -> dict:
        entries = []
        used_names: set[str] = set()
        for key, item in value.items():
            key_text = _json_key(key)
            name = self._redact_text(key_text)
            keep_name = isinstance(key, str) and name == key_text
            if keep_name:
                # Reserve literal names before disambiguating transformed keys.
                used_names.add(name)
            if key_text.lower().replace("-", "_") in _SENSITIVE_FIELDS:
                item = self._replacement
            else:
                item = self._redact(item)
            entries.append((name, keep_name, item))

        result = {}
        next_suffix: dict[str, int] = {}
        for name, keep_name, item in entries:
            output_name = name
            if not keep_name and output_name in used_names:
                suffix = next_suffix.get(name, 2)
                output_name = f"{name} ({suffix})"
                while output_name in used_names:
                    suffix += 1
                    output_name = f"{name} ({suffix})"
                next_suffix[name] = suffix + 1
            if not keep_name and self._contains_secret(output_name):
                output_name = self._fallback_key(used_names)
            used_names.add(output_name)
            result[output_name] = item
        return result

    def _contains_secret(self, text: str) -> bool:
        return self._secret_pattern is not None and self._secret_pattern.search(text) is not None

    def _fallback_key(self, used_names: set[str]) -> str:
        # A character absent from every secret cannot complete a secret or
        # introduce one when repeated. Exclude surrogates and JSON escape characters.
        candidates = chain("~^*", map(chr, range(0xA1, 0xD800)), map(chr, range(0xE000, 0x110000)))
        separator = next((char for char in candidates if char not in self._secret_characters), None)
        if separator is None:
            raise ValueError("Cannot generate a safe redacted trace key")

        name = self._replacement + separator
        while name in used_names:
            name += separator
        return name

    def _redact_text(self, value: str) -> str:
        if self._secret_pattern is None:
            return value

        parts = []
        cursor = 0
        for match in self._secret_pattern.finditer(value):
            start, end = match.span(1)
            if start >= cursor:
                parts.extend((value[cursor:start], self._replacement))
            cursor = max(cursor, end)
        parts.append(value[cursor:])
        return "".join(parts)

    def close(self) -> None:
        self._stream.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


def _json_key(key: object) -> str:
    if isinstance(key, str):
        return key
    if key is None or isinstance(key, (bool, int, float)):
        return json.dumps(key, allow_nan=False)
    raise TypeError("JSON object keys must be str, bool, int, float, or None")


def _reject_non_json_constant(value: str) -> None:
    raise ValueError(f"Invalid JSON constant {value}")


def read_events(directory: Path, run_id: str) -> list[dict]:
    canonical_id = str(UUID(run_id))
    if canonical_id != run_id.lower():
        raise ValueError("Expected a hyphenated UUID")

    events = []
    with (directory / f"{canonical_id}.jsonl").open("rb") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.endswith(b"\n"):
                break
            try:
                event = json.loads(line.decode("utf-8"), parse_constant=_reject_non_json_constant)
            except ValueError as exc:
                raise ValueError(f"Invalid trace event on line {line_number}") from exc
            if not isinstance(event, dict) or not _EVENT_FIELDS.issubset(event):
                raise ValueError(f"Invalid trace event on line {line_number}")
            events.append(event)
    return events
