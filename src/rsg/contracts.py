from dataclasses import dataclass


@dataclass
class Reply:
    message: dict
    finish_reason: str
    reported_model: str | None = None
    usage: dict | None = None


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class ToolResult:
    content: str
    is_error: bool
    exit_code: int | None = None
