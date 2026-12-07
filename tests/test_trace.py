import json
import os
import re
import subprocess
import sys
from copy import deepcopy
from pathlib import Path, PureWindowsPath
from uuid import UUID

import pytest

from rsg import paths
from rsg.trace import Trace, read_events


def test_trace_survives_partial_line(tmp_path):
    directory = tmp_path / "data" / "runs"
    with Trace(directory) as trace:
        run_start = trace.emit("run.start", {"run_id": trace.run_id})
        turn_start = trace.emit("turn.start", {}, parent=run_start)

    path = directory / f"{trace.run_id}.jsonl"
    with path.open("ab") as stream:
        stream.write(b'{"seq":3,"data":')

    events = read_events(directory, trace.run_id)
    assert len(events) == 2
    assert events[1]["parent"] == events[0]["id"] == run_start
    assert events[1]["id"] == turn_start
    assert events[1]["seq"] > events[0]["seq"]


def test_emit_is_readable_before_close_and_close_emits_nothing(tmp_path):
    with Trace(tmp_path) as trace:
        event_id = trace.emit("run.start", {"run_id": trace.run_id})
        disk = tmp_path / f"{trace.run_id}.jsonl"
        written = disk.read_bytes()
        assert written.endswith(b"\n")
        assert written.count(b"\n") == 1
        event = json.loads(written)
        assert event["id"] == event_id
        assert event["seq"] == 1
        assert event["parent"] is None
        assert event["kind"] == "run.start"
        assert event["data"] == {"run_id": trace.run_id}
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z", event["time"])
        for identifier in (trace.run_id, event_id):
            parsed_id = UUID(identifier)
            assert str(parsed_id) == identifier
            assert parsed_id.version == 4
        assert trace.run_id != event_id
        assert read_events(tmp_path, trace.run_id) == [event]

    trace.close()
    assert disk.read_bytes() == written
    with pytest.raises(ValueError):
        trace.emit("run.end", {}, parent=event_id)


def test_trace_links_retries_and_nested_tool_calls_by_event_id(tmp_path):
    with Trace(tmp_path) as trace:
        run = trace.emit("run.start", {"run_id": trace.run_id})
        turn = trace.emit("turn.start", {}, parent=run)
        first = trace.emit("model.start", {"attempt": 1}, parent=turn)
        trace.emit("model.end", {"status": "timeout", "duration_ms": 21}, parent=first)
        second = trace.emit("model.start", {"attempt": 2}, parent=turn)
        trace.emit("model.end", {"status": "ok", "duration_ms": 4}, parent=second)
        tool = trace.emit("tool.start", {"call_id": "outer", "request_id": second}, parent=second)
        child = trace.emit("tool.start", {"call_id": "inner", "request_id": second}, parent=tool)
        trace.emit("tool.end", {"call_id": "inner"}, parent=child)
        trace.emit("tool.end", {"call_id": "outer"}, parent=tool)
        trace.emit("turn.end", {"reason": "done"}, parent=turn)
        trace.emit("run.end", {"reason": "done"}, parent=run)

    events = read_events(tmp_path, trace.run_id)
    assert [event["seq"] for event in events] == list(range(1, 13))
    assert len({event["id"] for event in events}) == 12
    assert [event["parent"] for event in events] == [
        None,
        run,
        turn,
        first,
        turn,
        second,
        second,
        tool,
        child,
        tool,
        turn,
        run,
    ]
    assert events[3]["data"] == {"status": "timeout", "duration_ms": 21}
    assert events[4]["data"] == {"attempt": 2}
    assert events[7]["data"] == {"call_id": "inner", "request_id": second}
    assert events[9]["data"] == {"call_id": "outer"}


@pytest.mark.parametrize(
    "tail",
    [
        b'{"seq":2,"id":"event","parent":null,"kind":"input","time":"now","data":{}}',
        b'{"data":"\xe9\x9b',
    ],
)
def test_read_ignores_any_unterminated_tail(tmp_path, tail):
    with Trace(tmp_path) as trace:
        event = trace.emit("run.start", {})
    with (tmp_path / f"{trace.run_id}.jsonl").open("ab") as stream:
        stream.write(tail)

    assert [entry["id"] for entry in read_events(tmp_path, trace.run_id)] == [event]


@pytest.mark.parametrize(
    "bad_line",
    [
        b"",
        b"\xff",
        b"{",
        b"[]",
        b'{"seq":2}',
        b'{"seq":2,"id":"event","parent":null,"kind":"input","time":"now","data":NaN}',
    ],
    ids=["blank", "utf8", "json", "array", "missing-fields", "nan"],
)
@pytest.mark.parametrize("has_later_event", [True, False], ids=["middle", "last"])
def test_read_rejects_malformed_committed_line(tmp_path, bad_line, has_later_event):
    with Trace(tmp_path) as trace:
        trace.emit("run.start", {})
        trace.emit("turn.start", {})

    path = tmp_path / f"{trace.run_id}.jsonl"
    first, later = path.read_bytes().splitlines(keepends=True)
    path.write_bytes(first + bad_line + b"\n" + (later if has_later_event else b""))

    with pytest.raises(ValueError, match=r"\bline 2\b"):
        read_events(tmp_path, trace.run_id)


def test_writer_rejects_nonfinite_json_without_leaving_partial_line(tmp_path):
    with Trace(tmp_path) as trace:
        with pytest.raises(ValueError):
            trace.emit("model.end", {"duration_ms": float("nan")})
        trace.emit("model.end", {"duration_ms": 1})
        events = read_events(tmp_path, trace.run_id)

    assert [event["seq"] for event in events] == [1]
    assert events[0]["data"] == {"duration_ms": 1}


@pytest.mark.parametrize(
    "invalid_id", ["../outside", r"..\outside", "bad-id", "825f842208d246ae9e900f9f574131ae"]
)
def test_read_rejects_invalid_run_id(tmp_path, invalid_id):
    with pytest.raises(ValueError):
        read_events(tmp_path, invalid_id)


def test_read_distinguishes_missing_file_from_empty_file(tmp_path):
    run_id = "825f8422-08d2-46ae-9e90-0f9f574131ae"
    with pytest.raises(FileNotFoundError):
        read_events(tmp_path, run_id)

    (tmp_path / f"{run_id}.jsonl").touch()
    assert read_events(tmp_path, run_id) == []


def test_trace_redacts_credential_fields_recursively_on_disk(tmp_path):
    data = {
        "body": {
            "Authorization": "fake-auth-123",
            "pROXY-Authorization": "fake-proxy-auth-123",
            "API-KEY": "fake-api-key-123",
            "x-API-Key": "fake-header-key-123",
            "DeepSeek_Api_Key": "fake-deepseek-key-123",
            "messages": [
                {
                    "ToKen": "fake-token-123",
                    "Access-Token": "fake-access-123",
                    "refresh_token": "fake-refresh-123",
                    "SeCrEt": {"embedded": "fake-embedded-123"},
                    "CLIENT-SECRET": ["fake-client-123"],
                    "PassWord": "fake-password-123",
                }
            ],
        },
        "usage": {"total_tokens": 19},
    }
    original = deepcopy(data)
    with Trace(tmp_path) as trace:
        trace.emit("model.start", data)
    expected = {
        "body": {
            "Authorization": "[REDACTED]",
            "pROXY-Authorization": "[REDACTED]",
            "API-KEY": "[REDACTED]",
            "x-API-Key": "[REDACTED]",
            "DeepSeek_Api_Key": "[REDACTED]",
            "messages": [
                {
                    "ToKen": "[REDACTED]",
                    "Access-Token": "[REDACTED]",
                    "refresh_token": "[REDACTED]",
                    "SeCrEt": "[REDACTED]",
                    "CLIENT-SECRET": "[REDACTED]",
                    "PassWord": "[REDACTED]",
                }
            ],
        },
        "usage": {"total_tokens": 19},
    }

    assert read_events(tmp_path, trace.run_id)[0]["data"] == expected
    assert "fake-" not in (tmp_path / f"{trace.run_id}.jsonl").read_text(encoding="utf-8")
    assert data == original


def test_trace_redacts_known_secrets_at_every_occurrence_in_keys_and_strings(tmp_path):
    data = {
        "debug-test-value-42": [
            "Bearer test-value-42; retry test-value-42.",
            {"nested": "test-value-42" * 2},
            ("snapshot test-value-42",),
        ],
        "note": "ordinary text",
    }
    original = deepcopy(data)
    with Trace(tmp_path, secrets=("", "test-value-42")) as trace:
        trace.emit("input", data)

    assert read_events(tmp_path, trace.run_id)[0]["data"] == {
        "debug-[REDACTED]": [
            "Bearer [REDACTED]; retry [REDACTED].",
            {"nested": "[REDACTED][REDACTED]"},
            ["snapshot [REDACTED]"],
        ],
        "note": "ordinary text",
    }
    assert "test-value-42" not in (tmp_path / f"{trace.run_id}.jsonl").read_text(encoding="utf-8")
    assert data == original


def test_trace_redacts_overlapping_configured_secrets_as_one_span(tmp_path):
    with Trace(tmp_path, secrets=("left-", "left-middle", "middle-right")) as trace:
        trace.emit("input", {"text": "prefix left-middle-right suffix"})

    assert read_events(tmp_path, trace.run_id)[0]["data"]["text"] == "prefix [REDACTED] suffix"


@pytest.mark.parametrize(
    ("platform", "local_app_data", "xdg_data_home", "expected"),
    [
        ("win32", "win-data", "xdg-data", "win-data/rsg"),
        ("win32", None, "xdg-data", "home/AppData/Local/rsg"),
        ("linux", "win-data", "xdg-data", "xdg-data/rsg"),
        ("darwin", None, "", "home/.local/share/rsg"),
        ("linux", None, None, "home/.local/share/rsg"),
    ],
)
@pytest.mark.parametrize("override", [None, "", " \t "], ids=["unset", "empty", "blank"])
def test_data_dir_platform_default(
    tmp_path, monkeypatch, platform, local_app_data, xdg_data_home, expected, override
):
    monkeypatch.setattr(paths.sys, "platform", platform)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    for name, value in (("LOCALAPPDATA", local_app_data), ("XDG_DATA_HOME", xdg_data_home)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, str(tmp_path / value) if value else "")

    if override is None:
        monkeypatch.delenv("RSG_DATA_DIR", raising=False)
    else:
        monkeypatch.setenv("RSG_DATA_DIR", override)

    assert paths.data_dir() == tmp_path / expected


def _run_python(source, *args, cwd, data_dir):
    env = os.environ | {
        "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
        "PYTHONIOENCODING": "utf-8",
        "RSG_DATA_DIR": str(data_dir),
    }
    process = subprocess.run(
        [sys.executable, "-c", source, *(str(arg) for arg in args)],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=10,
    )
    assert process.returncode == 0, process.stderr
    return process.stdout


def test_relative_data_dir_uses_process_start_directory_and_reads_live_environment(tmp_path):
    start = tmp_path / "start"
    start.mkdir()
    later = tmp_path / "later"
    later.mkdir()
    stdout = _run_python(
        """
import json
import os
import sys

from rsg.paths import data_dir

os.chdir(sys.argv[1])
first = data_dir()
os.environ["RSG_DATA_DIR"] = sys.argv[2]
second = data_dir()
os.environ["RSG_DATA_DIR"] = "new location"
print(json.dumps([str(first), str(second), str(data_dir())]))
""",
        later,
        tmp_path / "absolute",
        cwd=start,
        data_dir="relative",
    )
    assert json.loads(stdout) == [
        str(start / "relative"),
        str(tmp_path / "absolute"),
        str(start / "new location"),
    ]


def test_absolute_data_dir_shares_runs_between_different_start_directories(tmp_path):
    writer = tmp_path / "writer"
    writer.mkdir()
    reader = tmp_path / "reader"
    reader.mkdir()
    shared = tmp_path / "shared"
    run_id = _run_python(
        """
from rsg.paths import data_dir
from rsg.trace import Trace

with Trace(data_dir() / "runs") as trace:
    trace.emit("input", {"text": "hi \\N{SNOWMAN}"})
print(trace.run_id)
""",
        cwd=writer,
        data_dir=shared,
    ).strip()
    assert (shared / "runs" / f"{run_id}.jsonl").is_file()

    stdout = _run_python(
        """
import json
import sys

from rsg.paths import data_dir
from rsg.trace import read_events

events = read_events(data_dir() / "runs", sys.argv[1])
print(json.dumps([event["data"] for event in events]))
""",
        run_id,
        cwd=reader,
        data_dir=shared,
    )
    assert json.loads(stdout) == [{"text": "hi \N{SNOWMAN}"}]


def test_trace_preserves_colliding_redacted_keys_and_literal_marker_keys(tmp_path):
    data = {
        "known-alpha": "first",
        "[REDACTED] (2)": "literal suffix",
        "known-beta": "second",
        "[REDACTED]": "literal marker",
        "known-gamma": "third",
    }
    with Trace(tmp_path, secrets=("known-alpha", "known-beta", "known-gamma")) as trace:
        trace.emit("input", data)
        trace.emit("input", data)

    events = read_events(tmp_path, trace.run_id)
    expected = {
        "[REDACTED] (3)": "first",
        "[REDACTED] (2)": "literal suffix",
        "[REDACTED] (4)": "second",
        "[REDACTED]": "literal marker",
        "[REDACTED] (5)": "third",
    }
    assert [list(event["data"].items()) for event in events] == [list(expected.items())] * 2
    assert "known-" not in (tmp_path / f"{trace.run_id}.jsonl").read_text(encoding="utf-8")


@pytest.mark.parametrize("secrets", [(), ("alternate-value",)], ids=["default", "with-secrets"])
def test_trace_accepts_json_serializable_object_keys(tmp_path, secrets):
    with Trace(tmp_path, secrets=secrets) as trace:
        trace.emit(
            "input",
            {"nested": [{42: "int", 3.5: "float", True: "true", False: "false", None: "none"}]},
        )

    assert read_events(tmp_path, trace.run_id)[0]["data"] == {
        "nested": [{"42": "int", "3.5": "float", "true": "true", "false": "false", "null": "none"}]
    }


def test_trace_redacts_numeric_key_after_json_normalization(tmp_path):
    with Trace(tmp_path, secrets=("90210",)) as trace:
        trace.emit("input", {"nested": {90210: "preserved"}})

    assert read_events(tmp_path, trace.run_id)[0]["data"] == {"nested": {"[REDACTED]": "preserved"}}
    assert "90210" not in (tmp_path / f"{trace.run_id}.jsonl").read_text(encoding="utf-8")


def test_trace_preserves_collisions_created_by_json_key_normalization(tmp_path):
    with Trace(tmp_path) as trace:
        trace.emit("input", {12: "numeric key", "12": "literal key"})

    assert read_events(tmp_path, trace.run_id)[0]["data"] == {
        "12 (2)": "numeric key",
        "12": "literal key",
    }


@pytest.mark.parametrize(
    ("additional_secret", "literal_key"),
    [
        ("credential-1234 (2)", "[REDACTED]~"),
        (" (", "[REDACTED]~"),
        ("[REDACTED]credential-1234", "[REDACTED]~"),
    ],
    ids=["suffix-completes-secret", "all-numbered-suffixes-unsafe", "replacement-completes-secret"],
)
def test_trace_generated_keys_do_not_reconstruct_secrets(tmp_path, additional_secret, literal_key):
    original = {
        "alphacredential-1234": "first",
        "betacredential-1234": "second",
        literal_key: "literal name",
    }
    with Trace(tmp_path, secrets=("alpha", "beta", additional_secret)) as trace:
        trace.emit("input", original)
        trace.emit("input", original)

    first, second = (event["data"] for event in read_events(tmp_path, trace.run_id))
    assert list(first.items()) == list(second.items())
    assert list(first.values()) == ["first", "second", "literal name"]
    assert first[literal_key] == "literal name"
    disk = (tmp_path / f"{trace.run_id}.jsonl").read_text(encoding="utf-8")
    assert additional_secret not in disk


def test_trace_checks_string_values_after_substituting_redaction_markers(tmp_path):
    recreated_secret = "[REDACTED]credential-1234"
    with Trace(tmp_path, secrets=("alpha", recreated_secret)) as trace:
        trace.emit("input", {"nested": ["alphacredential-1234", "prefix alpha suffix"]})

    assert read_events(tmp_path, trace.run_id)[0]["data"] == {
        "nested": ["[REDACTED]", "prefix [REDACTED] suffix"],
    }
    assert recreated_secret not in (tmp_path / f"{trace.run_id}.jsonl").read_text(encoding="utf-8")


def test_trace_uses_empty_replacement_when_marker_contains_a_secret(tmp_path):
    with Trace(tmp_path, secrets=("REDACTED",)) as trace:
        trace.emit("input", {"password": {"nested": "do not retain"}, "text": "prefix REDACTED"})

    assert read_events(tmp_path, trace.run_id)[0]["data"] == {"password": "", "text": "prefix "}
    assert "REDACTED" not in (tmp_path / f"{trace.run_id}.jsonl").read_text(encoding="utf-8")


def test_trace_roundtrips_lone_surrogates_from_json_strings(tmp_path):
    data = json.loads(r'{"text":"\ud800","\udc00":"\u2665"}')
    with Trace(tmp_path) as trace:
        trace.emit("input", data)

    disk = (tmp_path / f"{trace.run_id}.jsonl").read_text(encoding="utf-8")
    assert len(disk.splitlines()) == 1
    assert r"\ud800" in disk and r"\udc00" in disk
    assert read_events(tmp_path, trace.run_id)[0]["data"] == data


def test_data_dir_rejects_cross_drive_relative_override(monkeypatch):
    monkeypatch.setattr(paths, "_START_DIRECTORY", PureWindowsPath(r"C:\launch"))
    monkeypatch.setenv("RSG_DATA_DIR", r"D:target")

    with pytest.raises(ValueError, match=r"RSG_DATA_DIR.*absolute path"):
        paths.data_dir()


@pytest.mark.parametrize(
    ("override", "expected"),
    [
        ("target", r"C:\launch\target"),
        ("c:target", r"C:\launch\target"),
        (r"\target", r"C:\target"),
        (r"D:\target", r"D:\target"),
        (r"\\server\share\target", r"\\server\share\target"),
    ],
)
def test_data_dir_keeps_valid_windows_overrides_anchored(monkeypatch, override, expected):
    monkeypatch.setattr(paths, "_START_DIRECTORY", PureWindowsPath(r"C:\launch"))
    monkeypatch.setenv("RSG_DATA_DIR", override)

    assert paths.data_dir() == PureWindowsPath(expected)
