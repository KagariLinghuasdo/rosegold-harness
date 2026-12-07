import asyncio
import json
from pathlib import Path

import pytest

from rsg.contracts import Reply, ToolCall, ToolResult
from rsg.llm import Provider, ScriptedProvider


def test_mock_receives_frozen_request() -> None:
    messages = [{"role": "user", "content": "你好"}]
    mock = ScriptedProvider([Reply({"role": "assistant", "content": "你好"}, "stop")])

    reply = asyncio.run(mock.send(mock.prepare(messages, [], "mock")))
    messages[0]["content"] = "changed"

    assert mock.received[0]["messages"][0]["content"] == "你好"
    assert reply.message["content"] == "你好"
    assert reply.finish_reason == "stop"


def test_mock_prepares_request_without_sending() -> None:
    mock = ScriptedProvider([])
    expected = {"model": "mock", "messages": [], "tools": []}

    assert mock.prepare([], [], "mock") == expected
    assert mock.prepare([], [], "mock", effort=None) == expected
    assert mock.prepare([], [], "mock", effort="max") == {**expected, "effort": "max"}
    assert mock.received == []


def test_mock_records_send_when_script_is_exhausted() -> None:
    mock = ScriptedProvider([])
    body = mock.prepare([{"role": "user", "content": "hello"}], [], "mock")

    with pytest.raises(RuntimeError, match="script exhausted"):
        asyncio.run(mock.send(body))

    assert mock.received == [body]


def test_mock_preserves_tool_roundtrip() -> None:
    path = Path(__file__).parent / "fixtures" / "read_roundtrip.json"
    fixture = json.loads(path.read_text(encoding="utf-8"))
    mock = ScriptedProvider(
        [
            Reply(message=fixture["assistant_message"], finish_reason="tool_calls"),
            Reply(message={"role": "assistant", "content": "rose-17"}, finish_reason="stop"),
        ]
    )
    provider: Provider = mock
    messages = [{"role": "user", "content": "请读取 note.txt"}]
    tools = fixture["tools"]

    reply = asyncio.run(provider.send(provider.prepare(messages, tools, "mock")))
    assert mock.received[0]["tools"] == tools
    assert reply.finish_reason == "tool_calls"
    assert reply.message["content"] == "我先读取文件。"
    call = reply.message["tool_calls"][0]
    assert call["id"] == "call_read_1"
    assert call["function"]["arguments"] == '{"path":"note.txt"}'

    messages.extend([reply.message, fixture["tool_message"]])
    final_reply = asyncio.run(provider.send(provider.prepare(messages, tools, "mock")))

    assert len(mock.received[0]["messages"]) == 1
    assert mock.received[1]["messages"] == [
        {"role": "user", "content": "请读取 note.txt"},
        fixture["assistant_message"],
        fixture["tool_message"],
    ]
    assert final_reply.message["content"] == "rose-17"


def test_tool_contracts_expose_call_and_result_fields() -> None:
    call = ToolCall("call_read_1", "read", {"path": "note.txt"})
    result = ToolResult("rose-17", False)

    assert (call.id, call.name, call.args) == ("call_read_1", "read", {"path": "note.txt"})
    assert (result.content, result.is_error, result.exit_code) == ("rose-17", False, None)
