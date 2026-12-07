# Rosegold Harness v1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL for implementation · 正式实施可使用 `superpowers:subagent-driven-development`（建议）或 `superpowers:executing-plans`，按下列复选框逐项交付。
>
> **状态**　2026-12-02，第一版规约已由项目负责人确认。2026-12-07，T01、T02 已实施并通过本地验收。

**Goal**　让用户用轻量的 Python coding agent 自主完成工作区任务，逐次检查真实模型请求与工具结果，并通过独立插件可逆地替换工具执行器。

**Architecture**　一个会话持有历史和待处理输入；每一轮可以直接回答、澄清或调用工具。宿主组装请求、授权最终操作、记录事件。真实 provider、Mock 和各执行器共用这条路径，轨迹查看器只读事件。

**Tech Stack**　Python 3.11+、pytest、Hatchling。实现选型为标准库 `asyncio`、`argparse`、`importlib.metadata`、JSONL 和本机 HTTP 服务，异步 HTTP 使用 `httpx`，系统钥匙串使用 `keyring`。首个交付平台为 Windows。

**Spec**　[SPEC.md](SPEC.md)（初始签字稿为 `a12832c`，现行规约含负责人随后明确的轻量化要求）。跨 harness 派单属于第二版。冷启动验证由项目负责人另行组织。

## Global Constraints

- 尽量精简宿主自带提示，工具参数只在工具定义里说明。项目的 `AGENTS.md` 正文默认注入，轨迹区分项目指令和宿主文字。低频能力留给插件。产品不设计划模式或 Goal 模式；第一阶段始终由单个 agent 执行任务。
- 每次实际发送保存一份脱敏请求快照；原始消息顺序、工具定义、实际发送的上下文可核对。重试另记，请求配置和服务回报分开。轨迹不持久化认证头、凭据字段或已知密钥值。
- 插件来自 Python 入口点 `rsg.plugins`，显式启用、启动时固定配置；同一次运行只有一个执行器。启停不改安装源码。核心继续掌管轨迹与最终命令授权。
- 同一任务可零工具回答。结束原因与验证结果独立；Astra 6.2 极高的入口和模型角色由实测确认。工程验收、公开检查和留出成绩分别记录。
- 执行时在仓库根使用 `python -m pip install -e ".[dev]"`。编码任务从红测起，红测必须暴露该项缺失的行为，环境错误先修正。编码按可独立验证的行为走红绿循环。每项完成后提交实现或证据，并在提交说明中带任务 ID。每个阶段收尾时统一核对 `git log`、回填本阶段各交付行的提交号并勾选，通过一份文档提交保存。T20 按真实运行证据验收。
- 起点只有 `src/rsg/__init__.py` 和 `tests/test_smoke.py`。2026-12-02 在 Windows、Python 3.14.6 上运行 `python -m pytest -q`，基线为 1 passed。下列其他命令和测试是实施时的验收条件。

## Review Focus

1. 模型已给出工具调用但响应遭截断，缺损调用应零执行。见 T05a。
2. 插件将已授权命令换成别的参数，重新校验最终调用，拒绝时零副作用。见 T11b。
3. 工具已经写入磁盘，后置钩子才失败，失败应可定位且写入只发生一次。见 T12。
4. 请求超时重试或进程写到半行崩溃，能分辨每次真实尝试并回看所有完整事件。见 T02、T09r、T09、T13s、T13a、T13b。
5. 长命令期间用户先补充要求再取消，队列、终止原因、在途子进程和已产生的修改都能解释。见 T04、T07a、T07c。

## 文件分工与交付顺序

| 任务 | 主要位置 | 交付 |
|---|---|---|
| T01–T07c、T15 | `src/rsg/contracts.py`、`llm.py`、`paths.py`、`trace.py`、`tools.py`、`commands.py`、`dispatch.py`、`requests.py`、`core.py`、`cli.py`、`cli_io.py`、`demo.py` | 无密钥也能走通的单 agent、工具、运行记录、终端与离线演示 |
| T08、T09r、T09 | `src/rsg/auth.py`、`requests.py`、`deepseek.py`、`runtime.py` | 真实 provider 与凭据处理 |
| T10–T12 | `src/rsg/plugins.py`、`hooks.py`、`core.py` | 发现、启停、钩子与可逆替换 |
| T13s、T13a、T13b、T14 | `src/rsg/trace_view.py`、`src/rsg/web/`、`examples/workspace_plugin/` | 轨迹 UI 与可分享的示例插件 |
| T16–T20 | `benchmarks/`、`pyproject.toml`、`.github/workflows/ci.yml`、`README.md` | 两道改编题、独立评分、wheel 和真实模型记录 |

按本文顺序可串行执行，沿用原编号方便对照评审。T06 → T07b → T15 先交付一次性 CLI 与离线修复演示，随后 T07a → T07c 接入交互终端；每个交付行列出直接前置任务。T01 与 T02 可同时启动，T03 在 T01 定下共享类型后接手文件工具。T08 的存储逻辑可先开发，整项在 CLI 接入后验收。路径相对仓库根，未存在的目标由其首个任务创建。测试中的简短断言列出必须成立的行为；大写样例和描述过的 fixture 由该任务在所列测试文件内构造，避免误用真实网络、用户钥匙串或个人工作目录。`dict` 在接口中指可 JSON 序列化的对象。I/O 使用异步调用，普通 pytest 用 `asyncio.run` 驱动即可。

## 阶段一 · 单 agent 与工作区

### T01 Mock 模型走真实的请求边界

- [x] 交付 T01 · 实现提交 43f7d0e · 依赖 无

**文件**　`src/rsg/contracts.py`、`src/rsg/llm.py`。测试 `tests/test_llm.py`，共用样例 `tests/fixtures/read_roundtrip.json`。

**接口**　`Provider.prepare(messages: list[dict], tools: list[dict], model: str, effort: str | None = None) -> dict` 组装请求，异步 `Provider.send(body: dict) -> Reply` 发送一次。`contracts.py` 定义 `Reply(message: dict, finish_reason: str, reported_model: str | None = None, usage: dict | None = None)`、`ToolCall(id: str, name: str, args: dict)`、`ToolResult(content: str, is_error: bool, exit_code: int | None = None)`。普通 dataclass 即可，验收关注字段和快照行为，`frozen=True` 可选。

**Mock 请求体**　`ScriptedProvider.prepare` 固定返回 `model`、`messages`、`tools`，即使工具为空也保留 `"tools": []`。`effort` 为 `None` 时省略该键，有显式值时原样放入 `effort`。DeepSeek 的请求字段由 T09 定义。

`ScriptedProvider(replies)` 在 T01 接受按序消费的 `Reply` 实例。`prepare` 不写 `received`；每次进入 `send` 先把请求体的深拷贝追加到 `received`，然后取下一条回复。耗尽时抛标准 `RuntimeError`，消息说明脚本耗尽。T09r 在自己的测试中用可抛异常的 provider 替身。

**工具往返样例**　T01 将下例存入上述测试夹具。`definitions()` 返回与 `tools` 同形的数组；每个 `function.parameters` 是 JSON Schema。`Provider.prepare` 将定义放入请求体的 `tools`，`Reply.message` 保留服务返回的 assistant 消息与协议要求回传的附加字段，`finish_reason` 单独存在 `Reply`。夹具顶层只有 `tools`、`assistant_message`、`tool_message` 三个键；测试以 `Reply(message=fixture['assistant_message'], finish_reason='tool_calls')` 构造回复。

```json
{
  "tools": [{
    "type": "function",
    "function": {
      "name": "read",
      "description": "读取 UTF-8 文本文件",
      "parameters": {
        "type": "object", "properties": {"path": {"type": "string"}},
        "required": ["path"], "additionalProperties": false
      }
    }
  }],
  "assistant_message": {
    "role": "assistant", "content": "我先读取文件。",
    "tool_calls": [{
      "id": "call_read_1", "type": "function",
      "function": {"name": "read", "arguments": "{\"path\":\"note.txt\"}"}
    }]
  },
  "tool_message": {"role": "tool", "tool_call_id": "call_read_1", "content": "rose-17"}
}
```

模型协议中的 `function.arguments` 是 JSON 字符串。T05a 先解析整批调用，再构造 `ToolCall(id, name, args)`，其中 `args` 是对象。下一次请求的 `messages` 依次保留 assistant 消息和以原 `tool_call_id` 关联的工具消息。纯文本回答可省略 `tool_calls`。

- [x] 在 `test_mock_receives_frozen_request` 及相邻用例写下可观察行为。给模型发“你好”，脚本返回 text-only assistant。随后修改调用者的历史。断言 `mock.received[0]['messages'][0]['content'] == '你好'`、`reply.message['content'] == '你好'`；另测省略 `effort` 和传 `None` 的结果相同、空工具键存在、显式强度原样输出、调用 `prepare` 后 `received` 仍为空，以及脚本耗尽抛 `RuntimeError`。
- [x] 运行 `python -m pytest tests/test_llm.py::test_mock_receives_frozen_request -q`，确认目标用例因本项行为缺失而失败。
- [x] 实现序列化、深拷贝与脚本顺序；保留服务返回的 assistant 消息供下一轮使用。从共用夹具读取 `assistant_message`，断言正文与 `tool_calls` 同时保留，`function.arguments` 在 `Reply.message` 中仍为字符串。
- [x] 运行 `python -m pytest tests/test_llm.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [x] 仅暂存本项文件，提交 `feat: add provider contract and offline model`。

### T02 先落盘、可配对的运行事件

- [x] 交付 T02 · 实现提交 f63f42b、e8188b3 · 依赖 无

**文件**　`src/rsg/trace.py`、`src/rsg/paths.py`。测试 `tests/test_trace.py`。

**接口**　`Trace(directory: Path, secrets: tuple[str, ...] = ())` 自动创建所需目录并持有本次运行的写句柄。`emit(kind: str, data: dict, *, parent: str | None = None) -> str` 追加一行并立即 `flush`，返回事件 ID。支持 `with Trace(...)` 和幂等 `close()`；关闭只释放资源，不生成 `run.end`。T13a 的独立 `.lock` 与写句柄共享运行生命周期。

`Trace.run_id` 和每条事件的 `id` 各自取 `str(uuid4())`。`read_events(directory: Path, run_id: str) -> list[dict]` 先验证带连字符的标准 UUID，再构造路径。含路径片段、非 UUID 或无连字符的 32 位串抛 `ValueError`；合法 ID 对应文件缺失抛 `FileNotFoundError`，已有空文件返回 `[]`。

**数据目录**　`paths.data_dir() -> Path` 统一供 `run`、`demo`、`trace` 和插件配置使用。进程入口在任何 `chdir` 前捕获启动工作目录。每次 `data_dir()` 都读取当前环境；`RSG_DATA_DIR` 有效时优先使用，相对值以捕获的目录为基准。变量缺失、为空或全为空白时回退到平台默认值，即 Windows 取 `%LOCALAPPDATA%/rsg`（缺变量时取 `~/AppData/Local/rsg`），其余平台取 `${XDG_DATA_HOME:-~/.local/share}/rsg`。运行写入 `<data_dir>/runs/<run_id>.jsonl`；上述 Trace 和 read_events 的 `directory` 均指 `runs/`。测试显式传临时目录或覆盖变量。

**落盘脱敏**　嵌套字典、列表均递归处理。键名忽略大小写并将 `-` 归一为 `_`，对 `authorization`、`proxy_authorization`、`api_key`、`x_api_key`、`deepseek_api_key`、`token`、`access_token`、`refresh_token`、`secret`、`client_secret`、`password` 的整个值替换为 `[REDACTED]`。其他字符串里出现已知非空密钥也逐处替换。用混合大小写、嵌套数组和 `usage.total_tokens` 验证敏感值消失、计量保留、送出的原对象未被修改。HTTP 认证头仅在传输层添加。

**共享事件表**　每行含 `seq`、唯一事件 `id`、父事件 `parent`、`kind`、墙钟 `time` 和 `data`。开始事件的 `id` 标识一次操作，结束事件用 `parent` 指回它。每个运行的 `seq` 从 1 开始逐条加一，`time` 为带六位小数和 `Z` 后缀的 UTC ISO 8601 字符串（如 `2026-12-02T14:30:00.123456Z`）。下表的业务字段均位于 `data`。耗时 `duration_ms` 取单调钟差值，适用于已结束的请求与工具。

| `kind` | `parent` | 业务字段与含义 |
|---|---|---|
| `run.start` / `run.end` | 无 / 对应开始 | `run_id` / `reason`、`verification` |
| `turn.start` / `turn.end` | `run.start` / 对应开始 | 发起回合 / `reason`、`verification` |
| `input` | 所属回合，跨回合排队时先挂运行 | `input_id`、`text`、`state`（`queued` 或 `sent`）；送入某次请求时另记 `request_id` |
| `model.start` | `turn.start` | 该事件 `id` 即 `request_id`。记录 `attempt`、`requested_model`、`effort`、最终脱敏 `body` 与 `prompt_sources`。同一模型决策的重试另起事件 |
| `model.end` | 对应 `model.start` | `status`、`duration_ms`、`reported_model`、`usage`；错误另记 `error`，服务未回报的值取 `null` |
| `tool.start` | 发起调用的 `model.start`；子调用挂父 `tool.start` | `call_id`（工具协议 ID）、`request_id`、`name`、`original_args`、`source` |
| `tool.end` | 对应 `tool.start` | `call_id`、`effective_name`、`effective_args`、`executor`、`status`、`duration_ms`、`raw_result`、`sent_result`、按执行顺序的 `hook_sources`；拒绝时 `raw_result` 为 `null`，原因随错误结果记录 |
| `verify.start` / `verify.end` | `turn.start` / 对应开始 | 宿主执行的公开检查 / `status`、`result`（含退出码） |

同一运行中用事件 `id` 配对，协议 `call_id` 用来核对送回模型的 tool 消息。运行与回合各记一次结束。T13a 负责检测写入端是否仍存活，查看端只从已经落盘的事件还原操作。

- [x] 在 `test_trace_survives_partial_line` 及相邻用例写下可观察行为。临时目录开一个 run，写父、子两条事件后模拟中断，在尾部追加不完整 JSON。断言 `len(events) == 2`、`events[1]['parent'] == events[0]['id']`、`events[1]['seq'] > events[0]['seq']`。另测递归敏感字段和字符串中已知假 key 被屏蔽，输入对象未被修改。
- [x] 运行 `python -m pytest tests/test_trace.py::test_trace_survives_partial_line -q`，确认目标用例因本项行为缺失而失败。
- [x] 以字节 `\n` 判定提交边界。末尾无 `\n` 的片段无条件忽略（即使可解析为 JSON，或停在多字节字符中间）。每条已结束的行必须是 UTF-8 JSON 事件对象，含表中公共字段。空行、非法 UTF-8、坏 JSON、非对象或缺公共字段均抛 `ValueError`，消息含从 1 起算的物理行号。用同一坏行分别放在中间和已换行的末尾，验证两者都报错；再用事件表核对嵌套调用与两次模型尝试的关联。
- [x] 用临时环境验证显式、全空白和平台默认值；启动后更换 cwd，相对覆盖仍以启动目录为基准，再切换环境变量应立即生效。两个不同启动目录的进程用同一绝对覆盖值回读同一运行。检查句柄关闭前可读到刚刷新的首行（`seq=1`），重复关闭不多写事件。将新写入的 JSONL 保存在临时目录，逐行解析并查找合成的敏感值；磁盘原文同样应通过脱敏断言。
- [x] 运行 `python -m pytest tests/test_trace.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [x] 仅暂存本项文件，提交 `feat: persist redacted run events`。

### T03 工作区文件工具

- [ ] 交付 T03 · 实现提交 ________ · 依赖 T01

**文件**　`src/rsg/tools.py`。测试 `tests/test_tools.py`。

**接口**　消费 T01 的 `ToolCall`、`ToolResult`，产出 `WorkspaceTools(root: Path).execute(call: ToolCall, *, on_write=None) -> ToolResult` 和实例入口 `WorkspaceTools(root).definitions() -> list[dict]`。

**模型工具 schema**　五种工具均接收 JSON 对象，字段类型均为字符串，设置 `additionalProperties: false`。`list` 保留 `required: []`，`list/search` 的 `path` 写 `default: "."`，`search.pattern` 与 `edit.old_text` 写 `minLength: 1`。`read` 定义与 T01 的夹具一致，其他工具的 `description` 准确且非空即可。

| 工具名 | 必填字段 | 可选字段 | 行为 |
|---|---|---|---|
| `list` | 无 | `path`，默认 `.` | 仅列直接子项，包括点开头项，按原名称排序，每行一项，目录名加 `/`。跳过越界链接；传普通文件返回错误 |
| `search` | `pattern`，非空字面文本 | `path`，默认 `.` | 区分大小写，每个匹配行输出一次 `相对路径:行号:原行文本`。行号从 1 起，仅移除行结束符，按相对路径、行号排序。跳过非 UTF-8 或含 NUL 的文件，遍历跳过越界链接 |
| `read` | `path` | 无 | 读取完整 UTF-8 文本；首版不接受行范围或截断参数 |
| `create` | `path`、`content` | 无 | 确认已有祖先和链接目标在工作区内后补建缺失的父目录，再排他创建。目标已存在时返回错误并保留原文 |
| `edit` | `path`、`old_text`、`new_text` | 无 | `old_text` 非空且唯一匹配时，跟随区内文件链接并原子替换真实目标，链接保留。新旧文本相同则成功返回目标相对路径，零写入、零回调 |

`list/search` 以 `\n` 拼接各项，无末尾换行；空目录、零匹配均返回 `ToolResult(content="", is_error=False)`。`read/create/edit` 使用严格 UTF-8 并保留原始或传入的换行（文本 I/O 可使用 `newline=""`）。例如 CRLF 文件以 CRLF 的 `old_text` 精确匹配。成功的 `create/edit` 返回真实目标的工作区相对路径；所有工具输出的路径、`on_write` 和 `changed_files` 均用 `/`，如 `sub/file.txt`。

`execute` 将未知工具、非字典参数、缺字段、额外字段、类型或取值错误、直接请求越界、文件系统与编解码错误转成 `ToolResult(content=可读原因, is_error=True, exit_code=None)`。错误测试断言原因和关键上下文。`search` 对非文本候选采用上表的跳过语义。

- [ ] 对 `definitions()` 做表驱动测试，逐项核对名称、必填项、默认值和未知字段拒绝，再用同一组样例调用 `execute`。其中 `read` 定义与 T01 共用夹具的 `tools[0]` 一致，按样例参数读取 `note.txt` 可得到 `tool_message.content`。
- [ ] 在 `test_workspace_edit_is_scoped` 及相邻用例写下可观察行为。在临时子目录创建 UTF-8 文件、读取、精确替换后搜索。断言 `result.is_error is False`、`path.read_text(encoding='utf-8') == '新内容'`。零处或多处匹配返回错误且原文不动。绝对外部路径、越界父路径、指向外部的链接均不能读写。
- [ ] 运行 `python -m pytest tests/test_tools.py::test_workspace_edit_is_scoped -q`，确认目标用例因本项行为缺失而失败。
- [ ] 分切片实现 list/search/read、create、edit。每个工具的 JSON 定义注明必填参数；create 用排他创建；edit 检查唯一旧文本并原子替换。对已存在项和新建目标的父目录解析真实位置。内置 `create/edit` 实际成功写入后、返回前同步调用 `on_write(relative_path: str)`（若提供）；读、拒绝、冲突或失败时回调次数为零。用临时文件和收集列表验证。
- [ ] 用混合 LF/CRLF、点开头项、含 NUL 文件及空搜索结果核对精确输出。用缺失的父目录和无变化替换验证回调路径及次数。Windows 上以临时目录联接（Junction）覆盖越界读写；文件符号链接可用时，另测编辑保留链接且只登记真实目标。仅在创建符号链接确实缺少权限时跳过该特定用例，并在支持链接的环境运行它。
- [ ] 运行 `python -m pytest tests/test_tools.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: add scoped workspace file tools`。

### T04 命令子进程、输出和取消

- [ ] 交付 T04 · 实现提交 ________ · 依赖 T01

**文件**　`src/rsg/commands.py`。测试 `tests/test_commands.py`。

**接口**　消费 ToolResult；产出异步 `run_command(argv: list[str], cwd: Path, cancel: asyncio.Event) -> ToolResult`。这是收到已授权命令后的底层进程入口，供 T04b 的内置执行器调用。

- [ ] 在 `test_cancel_command_keeps_prior_write` 及相邻用例写下可观察行为。用当前 Python 解释器启动受控 fixture，先写 marker 再等待。收到 marker 后 cancel。断言 `marker.exists()`、`result.is_error`，子进程在超时界限内退出。另测输出非 ASCII、stderr 与非零退出码均保留。
- [ ] 运行 `python -m pytest tests/test_commands.py::test_cancel_command_keeps_prior_write -q`，确认目标用例因本项行为缺失而失败。
- [ ] 分切片实现子进程启动、输出收集、取消与清理。用参数数组启动；持续排空输出并保留可读摘要。只清理此次启动的进程树，对 Windows 做真实子进程验证。向调用者区分命令失败和取消。
- [ ] 另起一个受控的父子进程，用显式取消和超时分别验证清理路径。
- [ ] 运行 `python -m pytest tests/test_commands.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: run cancellable workspace commands`。

### T04b 把默认工具接到同一个授权和分派入口

- [ ] 交付 T04b · 实现提交 ________ · 依赖 T02、T03、T04

**文件**　`src/rsg/dispatch.py`。测试 `tests/test_dispatch.py`。

**接口**　`ToolDispatcher(workspace, authorize)` 提供 `definitions()` 和异步 `execute(call: ToolCall, ctx: ExecutionContext) -> ToolResult`。`ExecutionContext(trace: Trace, request_id: str, parent_id: str, cancel: asyncio.Event, writes: WriteSet)` 由宿主创建。顶层 `parent_id` 等于发起请求的 ID，子调用取父 `tool.start` 的事件 ID。`WriteSet` 提供 `record(relative_path: str)` 和 `paths() -> list[str]`，按首次登记顺序去重。每回合创建一个实例，所有子调用共享该实例和取消信号；默认文件执行路径把 `ctx.writes.record` 作为 T03 的 `on_write`。模型可用的文件工具是 T03 的 `list/search/read/create/edit`。命令工具名为 `run_command`，必填 `argv`（非空字符串数组），可选 `cwd`（相对工作区的目录，默认 `.`）。`authorize(cwd: Path, argv: list[str])` 为异步回调，返回布尔值。

- [ ] 编写 `test_dispatch_authorizes_final_command_once`。从 `definitions()` 取到命令定义，按该定义分派受控命令；允许时授权一次、启动一次并拿到退出码，拒绝时启动次数为零。另测同步读取、未知工具、无效参数和越界 `cwd`。
- [ ] 运行 `python -m pytest tests/test_dispatch.py::test_dispatch_authorizes_final_command_once -q`，确认缺少统一分派时失败。
- [ ] 在分派入口验证工具名和参数、解析工作目录、绑定本次运行的取消信号。对命令按规范化的最终目录与完整 `argv` 授权，通过后才调用执行器。默认实现适配 T03 的同步文件工具与 T04 的异步命令函数；在分派边界实际写入 T02 的 `tool.start/end`，用内存授权器和临时轨迹核对原 `call.id`、父事件、退出码与拒绝记录。无钩子时两份结果相同。验证 `create` 后对同一路径 `edit` 两次只登记一次，伪造成功的工具返回文字不会触发登记。T11b 在此入口校验前接钩子，T12 替换校验后的执行器。
- [ ] 运行 `python -m pytest tests/test_dispatch.py -q` 及 `python -m pytest -q`，全部通过后提交 `feat: dispatch built-in tools behind host authorization`。

### T05p 组装项目提示与单次模型请求

- [ ] 交付 T05p · 实现提交 ________ · 依赖 T01、T02

**文件**　`src/rsg/requests.py`。测试 `tests/test_requests.py`。

**接口**　`load_instructions(workspace: Path) -> tuple[str, list[str]]` 提供本次会话的系统提示及来源。`send_attempt(provider, body, trace, *, turn_id, attempt, prompt_sources, effort) -> tuple[str, Reply]` 异步发送 provider 已序列化的请求体，返回请求事件 ID 与回复。`effort` 保留用户显式配置，发送值见 `body`。

- [ ] 编写 `test_project_instructions_in_first_request`，在父目录、工作区根和子目录放不同标记，从工作区启动。检查解析后的目标位于工作区内，只加载 `<workspace>/AGENTS.md` 的完整 UTF-8 正文一次，来源单列；每次组装直接复用会话启动时的文本，工具参数仅在工具定义中提供。文件缺失只用宿主提示。测试空根、多个目录和连续两次请求，校验极简宿主提示全文及传入工具定义原样保留。
- [ ] 运行 `python -m pytest tests/test_requests.py -q` 确认缺失行为报错，再实现加载和一次发送。每次只调用一次 `Provider.send(body)`，成功和失败都写配对的 `model.start/end`，落盘快照与 Mock 实收仅存在约定的脱敏差异。
- [ ] 复跑上述测试及 `python -m pytest -q`，通过后提交 `feat: assemble project instructions and trace a model attempt`。

### T05a 模型与工具的往返回合

- [ ] 交付 T05a · 实现提交 ________ · 依赖 T04b、T05p

**文件**　`src/rsg/core.py`。测试 `tests/test_core.py`。

**接口**　`Session(provider, tools, execute, trace, *, workspace: Path, model, effort=None)` 的最终回合接口为异步 `turn(text: str, *, ask=None, limits=None, verify=None) -> Outcome`；`Outcome` 含 `reason: str`、`answer: str`、`changed_files: list[str]`、`verification: str`。T05a 验收普通调用 `turn(text)`，无指定检查时 `verification='not_requested'`。T05b 实现 `ask`，T06 实现 `limits` 和 `verify` 的非默认行为。`tools` 来自分派器的定义。会话从 T05p 取得系统提示，调用 `Provider.prepare` 和 `send_attempt`，再以 T04b 的 `execute(call, ctx)` 分派。所有结束路径从本回合的 `writes.paths()` 取得 `Outcome.changed_files`，覆盖经内置 `create/edit` 确认的写入；命令或插件直接写盘的路径不在此清单。

- [ ] 先写 `test_read_result_reaches_next_model_request`。复用 T01 的 `read_roundtrip.json`，临时文件 `note.txt` 写入样例标记，用户只给路径。Mock 先返回文字及 `read` 调用，再作答。断言文字可见、实际读取一次，第二次请求才出现标记，且携带原 `call_id`。从同一轨迹取出两份快照与 Mock 实收请求逐项比对（允许约定的脱敏差异），读调用的父 ID 指向第一次请求。
- [ ] 运行 `python -m pytest tests/test_core.py::test_read_result_reaches_next_model_request -q`，确认缺少往返处理时失败。
- [ ] 先使纯问答一发一答、零工具执行，再实现同回复多调用顺序执行。`Provider.prepare` 完成序列化后，把同一份请求体交给 `send_attempt`。每次尝试记一组 `model.start/end`，只调用一次 `Provider.send(body)`。分派器在授权与执行的外层记录工具起止；会话按原 ID 将结果或可恢复错误写入历史，并记录成功修改的文件。
- [ ] 增加 `test_failed_tool_can_recover`，让未知工具失败后改用 `read` 并作答。先解析整批调用。`finish_reason == 'length'` 或任一工具参数 JSON 不完整/不可解析，则整批零执行并反馈可恢复错误；原始残缺调用不写入下一请求的工具协议历史。合法 JSON 中未知工具或参数不合 schema 则按该调用 ID 回填错误。用“首项写文件、末项残缺”验证首项零副作用，再验证有效多调用各执行一次。另测两次成功编辑同一路径、创建失败与仅靠命令改写，`changed_files` 只含成功编辑的路径一次；同一 Session 下一回合应从空记录器开始。
- [ ] 运行 `python -m pytest tests/test_core.py -q` 和 `python -m pytest -q`，全部通过后提交 `feat: drive agent turns from model and tool results`。

### T05b 澄清问题挂起与回填

- [ ] 交付 T05b · 实现提交 ________ · 依赖 T05a

**文件**　`src/rsg/core.py`。测试 `tests/test_clarification.py`、`tests/test_core.py`。

**接口**　把 `ask_user(question: str)` 加入模型工具清单，由宿主处理。T05a 已约定的 `ask` 参数接受异步 `ask(question: str) -> str`。没有应答通道时返回 `Outcome(reason='needs_input', answer=原问题, …)`。

- [ ] 编写 `test_answer_resumes_original_tool_call`，用可控回调停在提问处，确认此时未发下一次模型请求；回答后恰好一条 tool 消息引用原 ID，并保留先前历史。另测一次性调用返回原问题，多调用中等待回答再顺序处理余项。
- [ ] 运行 `python -m pytest tests/test_clarification.py::test_answer_resumes_original_tool_call -q`，确认澄清路径缺失时失败。
- [ ] 接入澄清工具及其配对事件；普通文本回复直接展示。在本项首次锁定最终默认工具清单（五个文件工具、`run_command`、`ask_user`）。用普通会话分别讨论方案、创建文件，验证零插件、单 agent、无计划或 Goal 工具。T05p 的提示和请求组装断言继续原样运行。
- [ ] 运行 `python -m pytest tests/test_clarification.py tests/test_core.py -q` 和 `python -m pytest -q`，全部通过后提交 `feat: resume a turn after clarification`。

### T06 预算、验收与终态

- [ ] 交付 T06 · 实现提交 ________ · 依赖 T05b

**文件**　`src/rsg/core.py`。测试 `tests/test_completion.py`。

**接口**　实现 T05a 约定的 `limits`、`verify` 和 `verification` 语义。`Limits(max_steps: int, timeout_s: float)` 未传入时采用 48 步 / 900 秒。verify 是宿主提供的异步零参检查，返回 ToolResult。Outcome.verification 为 not_requested / not_run / passed / failed；reason 独立保存。

- [ ] 在 `test_failed_check_returns_to_model` 及相邻用例写下可观察行为。用临时实现和只读检查，模型第一次报完成时断言检查退出码为 1；第二次修改后通过。断言 `out.verification == 'passed'`、`len(check_attempts) == 2`。预算缩短重跑应得到 `('budget', 'failed')`；纯问答 `('answered', 'not_requested')`。
- [ ] 运行 `python -m pytest tests/test_completion.py::test_failed_check_returns_to_model -q`，确认目标用例因本项行为缺失而失败。
- [ ] 分切片实现可注入时钟的整轮预算、提交前宿主复验、单一 run/turn 结束事件。步数按模型决策计，传输重试单列且受总时限约束；超时覆盖正在等待的模型、工具和检查。新修改使过期检查失效。用可控屏障分别卡住模型、命令和验收检查，断言超时只产生一个回合终态，命令子进程得到清理。
- [ ] 将模型故意提前声称完成的用例跑绿，再调低预算验证同一场景保留失败证据。
- [ ] 运行 `python -m pytest tests/test_completion.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: separate verification evidence from stop reasons`。

### T07b 一次性 CLI、参数与进程退出码

- [ ] 交付 T07b · 实现提交 ________ · 依赖 T06、T04b

**文件**　`src/rsg/cli.py`、`pyproject.toml`。测试 `tests/test_cli.py`。

**接口**　注册 `rsg = rsg.cli:main`，`main(argv: list[str] | None = None) -> int` 用 `argparse` 子命令选择处理函数。`run` 处理函数可注入会话工厂和输出流，运行根目录使用 T02 的 `paths.data_dir()`，默认会话工厂由 T09 接真实 provider。

- [ ] 编写 `test_one_shot_run_maps_outcome_to_exit_code`，注入 Mock 走 `rsg run "任务"`。表驱动核对正常回答或检查通过为 0、需输入为 2、中断为 130、其他未完成或失败为 1。stdout 含回答或澄清原问题，进度与 run ID 仅在 stderr。
- [ ] 运行 `python -m pytest tests/test_cli.py::test_one_shot_run_maps_outcome_to_exit_code -q`，确认缺少入口时失败。
- [ ] 传递 `--model`、`--effort`、`--max-steps`、`--timeout`、`--allow-argv` 和 `--executor`。默认 48 步 / 900 秒。`--allow-argv` 可重复，每个值须为非空的完整 JSON 字符串数组；预授权绑定本次工作区根目录与完整数组。逐项验证参数覆盖、两个合法数组分别匹配、非法输入在启动前报错、未匹配时零执行。`--executor` 在 T12 交付前接受省略或 `builtin`；其他名称以可读的配置错误退出 1，断言模型发送次数和工具启动次数均为零。一次性模式无需读取 stdin。
- [ ] 运行 `python -m pytest tests/test_cli.py -q` 和 `python -m pytest -q`，全部通过后提交 `feat: expose one-shot run and CLI options`。

### T15 离线端到端演示

- [ ] 交付 T15 · 实现提交 ________ · 依赖 T06、T07b

**文件**　`src/rsg/demo.py`、`src/rsg/cli.py`。测试 `tests/test_demo.py`。

**接口**　产出 run_demo(data_dir: Path) -> Outcome，通过 rsg demo 建立临时工作区、运费实现、原始公开测试和确定性 ScriptedProvider；调用与真实 run 相同的 Session。

- [ ] 在 `test_shipping_demo_uses_normal_runtime` 及相邻用例写下可观察行为。脚本先复现 100 元运费错误，再读取、编辑、复验。断言 `out.verification == 'passed'`、源码包含有效修复，公开测试内容一致。用 T02 的 `read_events` 核对修复前的失败和修复后的验证；无 API key 也能通过。
- [ ] 运行 `python -m pytest tests/test_demo.py::test_shipping_demo_uses_normal_runtime -q`，确认目标用例因本项行为缺失而失败。
- [ ] 把脚本和小工作区接进公共模型、工具及检查路径，输出运行 ID。通过 `paths.data_dir()` 写出 JSONL，连续运行两次各自创建工作区和记录。
- [ ] 在临时目录核对输出的 run ID，核对模型快照、工具与公开检查事件的关联。此处验收只读 JSONL，T13b 再用相同 demo 检查浏览器。
- [ ] 运行 `python -m pytest tests/test_demo.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: demonstrate a verified repair offline`。

### T07a 会话中途入队与取消传播

- [ ] 交付 T07a · 实现提交 ________ · 依赖 T06

**文件**　`src/rsg/core.py`。测试 `tests/test_session_control.py`。

**接口**　`Session.enqueue(text: str)` 接收补充；`Session.cancel()` 取消在途模型请求、澄清等待或检查，并触发与本轮分派器共用的取消信号，使运行中的命令得到清理。交互宿主用异步 `Session.next_input() -> str` 领取空闲时的下一轮输入，再调用 `turn`。

- [ ] 编写 `test_steering_arrives_at_next_request`。用内存屏障分别暂停模型和工具，期间入队两条不同输入。释放后下一请求按先后各收到一次，每条轨迹的 `queued`、`sent` 对应同一个 `input_id`。
- [ ] 运行 `python -m pytest tests/test_session_control.py::test_steering_arrives_at_next_request -q`，确认会话入队缺失时失败。
- [ ] 把在途补充留到组装下一请求前消费；若本轮已结束，由 `next_input()` 领取作下一轮首条输入。测试结束边界两侧入队，无重复或漏读。取消时停止当前操作，记录唯一的回合终态并保留已写文件。
- [ ] 运行 `python -m pytest tests/test_session_control.py -q` 和 `python -m pytest -q`，全部通过后提交 `feat: queue steering and propagate session cancellation`。

### T07c 交互终端、输入分流与 Windows 中断

- [ ] 交付 T07c · 实现提交 ________ · 依赖 T07a、T07b

**文件**　`src/rsg/cli_io.py`、`src/rsg/cli.py`。测试 `tests/test_cli_io.py`。

**接口**　无任务文本的 `rsg run` 开启 REPL。单一输入读取者负责行输入和 EOF；事件循环将输入分配给会话、当前澄清回调或当前授权请求。CLI 可注入终端输入源以重现交错时序。

- [ ] **纯异步路由。** 使用可注入的行事件、EOF 和中断事件，不读取系统 stdin。编写 `test_input_routes_steering_clarification_and_approval`。在慢工具、待授权和待澄清三种状态连续送入文本。验证普通补充只入队、授权待答时仅独立的 `y/n` 可确认或拒绝、澄清回答仅回填原调用。授权待答时其他文本仍作补充；没有授权提示时输入 `y` 也不能授权。
- [ ] 运行 `python -m pytest tests/test_cli_io.py::test_input_routes_steering_clarification_and_approval -q`，确认路由缺失时失败。实现分流并跑绿此用例后，再接终端读取者。
- [ ] **Windows 控制台适配。** 在 `test_console_interrupt_releases_reader` 用可控读取者验证中断只传递一次，未完成的授权与读取可结束。接入单一 Windows 终端读取者（例如读取线程向事件循环投递输入），终端分别显示“已排队”和“已送入模型”。Ctrl-C 触发 `Session.cancel()` 并等待清理后以 130 退出；EOF 结束输入并释放待答，未应答的授权保持拒绝。
- [ ] 运行 `python -m pytest tests/test_cli_io.py -q` 和 `python -m pytest -q`。另在真实 Windows 终端验证慢命令中途补充和空闲时 EOF，再分别在一次性、交互入口按 Ctrl-C，确认退出码为 130、已有修改保留、子进程和终端读取均可退出。通过后提交 `feat: route interactive terminal input on Windows`。

## 阶段二 · 凭据与真实模型

### T08 凭据存储与 auth 子命令

- [ ] 交付 T08 · 实现提交 ________ · 依赖 T07b

**文件**　`src/rsg/auth.py`、`src/rsg/cli.py`、`pyproject.toml`。测试 `tests/test_auth.py`。

**接口**　`CredentialStore(backend, environ)` 提供 `resolve() -> tuple[str, str]`、`set(value: str)`、`status() -> tuple[str, bool]`、`clear()`。环境变量 `DEEPSEEK_API_KEY` 优先，其次使用系统钥匙串 `keyring`。`rsg auth set/status/clear` 使用同一 store。

- [ ] 编写 `test_store_distinguishes_environment_and_keyring`，给两种来源不同的合成值，验证优先级、清除仅影响钥匙串、无凭据状态以及后端故障可诊断。
- [ ] 运行 `python -m pytest tests/test_auth.py::test_store_distinguishes_environment_and_keyring -q`，确认存储缺失时失败。
- [ ] 使用内存后端实现并验证来源优先级，再以 `test_auth_never_echoes_key` 驱动 `getpass` 与子命令接线。合成密钥不出现在 stdout、stderr 或故障消息中；无凭据时仍可查询状态和启动离线 demo。
- [ ] 运行 `python -m pytest tests/test_auth.py -q` 和 `python -m pytest -q`，通过后提交 `feat: manage credentials through store and CLI`。

### T09r 可取消的单次重试

- [ ] 交付 T09r · 实现提交 ________ · 依赖 T05p、T06、T07a

**文件**　`src/rsg/requests.py`、`src/rsg/core.py`。测试 `tests/test_request_retry.py`。

**接口**　`requests.py` 定义 `RetryableProviderError`。宿主以异步 `send_with_retry(provider, body, trace, *, turn_id, prompt_sources, effort, cancel, deadline) -> tuple[str, Reply]` 包裹 T05p 的 `send_attempt`，沿用同一回合的准备结果、取消事件与单调钟截止时间。每次物理发送各有 ID，一次模型决策只计一步。

- [ ] `test_cancel_before_retry_sends_nothing_more` 用测试文件内可返回回复或抛出异常的 provider 替身和可控等待，覆盖临时错误后成功、再次临时失败、永久错误、重试前取消、总预算耗尽，以及第二次发送中断。逐项断言实际发送数为 2、2、1、1、1、2，开始和结束事件配对，已执行的工具不会重放。

- [ ] 运行 `python -m pytest tests/test_request_retry.py -q` 确认红测。仅捕获 `RetryableProviderError`，最多补发一次；重试等待和在途发送均受 T07a 取消与 T06 总时限约束。用屏障驱动测试，无需真实网络。

- [ ] 重跑该文件和 `python -m pytest -q`，通过后提交 `feat: retry model decisions within cancellation and time limits`。

### T09 接入 DeepSeek，逐次核对发送快照

- [ ] 交付 T09 · 实现提交 ________ · 依赖 T08、T09r

**文件**　`src/rsg/deepseek.py`、`src/rsg/runtime.py`、`src/rsg/cli.py`、`pyproject.toml`、`.env.example`。测试 `tests/test_deepseek.py`。

**接口**　DeepSeekProvider(client, key, base_url) 实现 Provider；通过 httpx.AsyncClient 注入本地假 transport。配置入口沿用 RSG_LLM_BASE_URL 和 RSG_LLM_MODEL。`Provider.send(body)` 只做一次传输尝试。HTTP 适配器把 429、500/502/503/504、连接或读超时翻译成 T09r 的 `RetryableProviderError`；认证、参数、协议错误直接报告。底层客户端关闭隐式重试。

**共享生产入口**　`rsg.runtime.open_session(*, workspace, authorize, model=None, effort=None, executor=None)` 返回异步上下文管理器；`async with open_session(...) as session` 获得已组装的 `Session`，退出时关闭该运行和 HTTP 客户端。工厂统一解析模型（显式值 → `RSG_LLM_MODEL` → `deepseek-flash`）、端点和 T08 凭据，创建含已知密钥的 Trace 并组装工具。`rsg run` 与 T18a 的评测入口均调用此工厂；测试可注入提供同一上下文管理器协议的工厂。预算和宿主验收回调在 `session.turn` 传入。

**DeepSeek Chat Completions 强度**　`--effort` 未给出时省略 `reasoning_effort` 和 `thinking`。显式输入映射到 `body.reasoning_effort`：`none→none`（关闭思考），`minimal/low→low`，`medium/high/xhigh→high`，`max/ultra→max`。其他值在发请求前报错；服务拒绝某模型配置时报告原错误。轨迹分别显示用户原值和最终请求字段。此表仅用于 DeepSeek。[强度映射](https://api-docs.deepseek.com/zh-cn/guides/thinking_mode/) · [请求字段](https://api-docs.deepseek.com/zh-cn/api/create-chat-completion/)

- [ ] 在 `test_transport_retry_has_distinct_request_ids` 及相邻用例写下可观察行为。假 transport 顺序返回 429 和成功的 tool_calls 回包。比较每次收到的 JSON 与对应脱敏快照；断言 `len(start_ids) == len(set(start_ids)) == 2`，Authorization 仅在传输层出现。返回模型名与请求名不同时两者均可辨认。401、无效模型和不支持的显式推理强度有可读错误。
- [ ] 运行 `python -m pytest tests/test_deepseek.py::test_transport_retry_has_distinct_request_ids -q`，确认目标用例因本项行为缺失而失败。
- [ ] 实现非流式协议适配与工具回复往返，保留协议要求回传的 assistant 字段。用假 transport 验证每个强度映射、未设置时字段缺省、无效值零发送，以及 401 不重试；通过 T09r 验证一次 429 后成功的两份快照。将默认配置和 `.env.example` 的 `RSG_LLM_MODEL` 统一为 `deepseek-flash` 并测试二者一致，显式指定优先。[官方接口说明](https://api-docs.deepseek.com/zh-cn/)
- [ ] 用注入的 HTTP transport 复播 T01 的同一份 `read_roundtrip.json`，对照两次请求核对工具定义、原 assistant 消息、`tool_call_id` 回填及服务回报模型，再模拟超时与取消。
- [ ] 运行 `python -m pytest tests/test_deepseek.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: send observable requests through the DeepSeek provider`。

## 阶段三 · 插件与轨迹

### T10 发现、启停与冻结插件配置

- [ ] 交付 T10 · 实现提交 ________ · 依赖 T07b

**文件**　`src/rsg/plugins.py`、`src/rsg/cli.py`。测试 `tests/test_plugins.py`。

**接口**　产出 discover() -> dict[str, EntryPoint]、PluginConfig(data_dir: Path).set_enabled(name: str, enabled: bool) 和 snapshot() -> tuple[str, ...]。已启用包按用户配置顺序加载。

- [ ] 在 `test_discovery_does_not_import_disabled_plugins` 及相邻用例写下可观察行为。为 entry_points 注入会计数的替身。调用 list 后断言 `imports == []`，展示名称和分发包来源。已有会话冻结 A，启用 B 并停用 A 后断言 `old == ('A',)`、`new == ('B',)`。重名与注册失败含包名和阶段。
- [ ] 运行 `python -m pytest tests/test_plugins.py::test_discovery_does_not_import_disabled_plugins -q`，确认目标用例因本项行为缺失而失败。
- [ ] 按 rsg.plugins 读取入口元数据。实现 plugin list/enable/disable 及对失效配置的可理解诊断。配置放用户数据目录，顺序稳定；原子更新且并发启停不覆盖彼此。插件配置与其他子命令共用 T02 的 `paths.data_dir()`。 同名入口明确报告冲突；不可用的 entry point 不应破坏其他运行的已有快照。
- [ ] 对两个配置调用者交错启用插件做测试，最终启用列表应保留两次变更。
- [ ] 运行 `python -m pytest tests/test_plugins.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: discover and configure installed plugins`。

### T11a 插件工具注册、上下文与提示词变换

- [ ] 交付 T11a · 实现提交 ________ · 依赖 T05b、T10

**文件**　`src/rsg/plugins.py`、`src/rsg/hooks.py`、`src/rsg/core.py`、`src/rsg/dispatch.py`。测试 `tests/test_request_hooks.py`。

**接口**　入口点 `register(registry)` 可调用 `Registry.add_tool(definition, handler)`、`on_context(fn)`、`on_prompt(fn)`。工具处理器是异步 `handler(call: ToolCall, ctx: ToolContext) -> ToolResult`，上下文变换 `list[dict] -> list[dict]`，提示变换 `str -> str`。`ToolContext` 是宿主为本次工具调用绑定的插件接口，公开取消信号 `ctx.cancel` 与异步 `ctx.call_tool(name: str, args: dict) -> ToolResult`。宿主生成子 `call_id`、继承原 `request_id`，以当前 `tool.start` 为父 ID 调用 T04b 的 `execute(child, child_ctx)`。子上下文与父调用共用本回合的 `writes`，由内置实现登记真实写入。插件无需构造轨迹 ID。拒绝重复工具名（含内置及 `ask_user`）。

- [ ] 编写 `test_request_hooks_match_actual_send`，启用两个插件按配置顺序给系统提示追加 A、B，并压缩旧工具结果。核对 Mock 实收、T05a 的最终快照和消息次序。独特工具名只在启用时出现并能被调度，停用后新会话恢复默认请求基线。
- [ ] 运行 `python -m pytest tests/test_request_hooks.py::test_request_hooks_match_actual_send -q`，确认扩展缺失时失败。
- [ ] 按配置顺序处理历史、组装并变换系统提示，再调用 provider 序列化。保留工具调用与回应的配对，注册的工具进入同一分派器；插件来源留在宿主轨迹中。注册 `inspect_file`，由其 handler 通过 `await ctx.call_tool('read', {'path': 'sample.txt'})` 读取标记，断言返回值、子事件父 ID 与同一请求 ID。子结果只返回给 handler。另测 handler 经 `ctx.call_tool('edit', …)` 成功改写后抛错；文件改动仍在，父调用标记错误，`Outcome.changed_files` 恰含该路径一次，子调用未重放。
- [ ] 运行 `python -m pytest tests/test_request_hooks.py -q` 和 `python -m pytest -q`，全部通过后提交 `feat: register tools and transform model requests`。

### T11b 工具前后钩子、最终授权与双结果轨迹

- [ ] 交付 T11b · 实现提交 ________ · 依赖 T11a、T04b

**文件**　`src/rsg/hooks.py`、`src/rsg/dispatch.py`、`src/rsg/core.py`。测试 `tests/test_tool_hooks.py`。

**接口**　`Registry.before_tool(fn)` 接收 `ToolCall` 并返回改写的 `ToolCall` 或拒绝的 `ToolResult`。`Registry.after_tool(fn)` 接收最终调用与 `ToolResult`，返回送回模型的 `ToolResult`。保留原协议调用 ID。前后钩子负责修改或拒绝当前调用；需要发起受宿主管理的子调用时，由 T11a 注册的 handler 使用 `ctx.call_tool`。

- [ ] 编写 `test_authorization_uses_rewritten_arguments`。对预授权的命令分别改写 `argv` 和 `cwd`，让最终授权拒绝，两种情况的执行器调用次数都为零；参数未变且已授权时无需再次询问。断言轨迹保留原参数、最终参数、插件来源与拒绝原因。
- [ ] 运行 `python -m pytest tests/test_tool_hooks.py::test_authorization_uses_rewritten_arguments -q`，确认最终授权尚未接到钩子时失败。
- [ ] 前置钩子依次完成后，调用 T04b 对最终工具名和参数做校验、授权。执行后先保留原始结果，再应用后置钩子并回填。用 T05a 的 `read` 场景验证 `raw_result` 为全文，`sent_result` 为摘要，第二次请求只收到摘要且 ID 不变。
- [ ] 复用 T11a 的 `ctx.call_tool`，用插件 handler 发起命令子调用。前置钩子改写其参数后被拒绝，断言子进程零启动、子事件指向插件调用、返回错误仍可供父 handler 处理。未注册工具同样返回可读错误。运行 `python -m pytest tests/test_tool_hooks.py -q` 和 `python -m pytest -q`，通过后提交 `feat: authorize transformed calls and trace both results`。

### T12 可逆切换核心执行器

- [ ] 交付 T12 · 实现提交 ________ · 依赖 T11b、T09

**文件**　`src/rsg/plugins.py`、`src/rsg/hooks.py`、`src/rsg/dispatch.py`、`src/rsg/runtime.py`、`src/rsg/cli.py`。测试 `tests/test_executor.py`。

**接口**　Registry.add_executor(name: str, execute) 注册实现；resolve_executor(registry, selected: str | None) 返回唯一标识及执行入口，签名为异步 `execute(call: ToolCall, ctx: ToolContext, run_default) -> ToolResult`。所有已注册的工作区工具（内置与插件，包括宿主分派的子调用）在最终授权后交给选定执行器。它可以自行处理，也可以 `await run_default()` 委派给最终工具名对应的内置实现或插件 handler。该零参回调绑定已经校验的调用，最多执行一次，直接运行对应实现。宿主控制工具 `ask_user` 始终由会话处理。T09 的共享工厂在每次创建会话时接入 T10 的配置快照、钩子与执行器选择，使 CLI 和评测使用同样的分派路径。显式 `builtin` 使用内置执行器，显式插件名须匹配已启用实现；省略时按下述规则自动选择。未知名称沿用 T07b 的启动前错误。

- [ ] 在 `test_executor_reverts_on_next_run` 及相邻用例写下可观察行为。同一工作区、同一脚本，新开三次运行，断言 `executor_ids == ['builtin', 'example', 'builtin']` 并核对三个实际输出。替换执行器自行返回成功时不登记内置写入；经 `run_default()` 实际委派给内置 `edit` 时按 T04b 登记一次。启用两个替换实现且未选择时首个请求前失败；指定其中一个即生效。后置钩子在写入后抛错，断言 `write_count == 1`、文件仍在、错误能定位插件和阶段。
- [ ] 运行 `python -m pytest tests/test_executor.py::test_executor_reverts_on_next_run -q`，确认目标用例因本项行为缺失而失败。
- [ ] 实现内置回退、单一替换、显式选择与冲突诊断。沿用已有工具事件，在同一记录标明实际执行器，避免重复记起止。用替换执行器复跑 T11b 的拒绝用例并断言调用次数为零；有可能已产生副作用的调用异常不得自动重放。
- [ ] 在同一次运行中分别测试替换执行器接管内置工具、委派自定义工具给注册 handler（仅执行一次）、拒绝后两者均零执行，以及 `ask_user` 不进入执行器。另测委派后再次调用 `run_default()` 得到明确错误且 handler 仍只执行一次。在旧会话执行时停用插件并启动新会话；断言旧会话保持原执行器，新会话回退。
- [ ] 运行 `python -m pytest tests/test_executor.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: switch tool executors per run`。

### T13s 从事件聚合时间轴状态

- [ ] 交付 T13s · 实现提交 ________ · 依赖 T02

**文件**　`src/rsg/web/timeline.mjs`、`tests/timeline.test.mjs`、`.github/workflows/ci.yml`。

**接口**　`reduceTimeline(state, {events, writer_alive}) -> state` 是纯函数。初始状态含空事件索引与游标 0。按 `seq` 去重并推进游标，用事件 ID 配对开始与结束，用 `parent` 关联父项，输出输入、模型、工具三类行供 T13b 渲染。

- [ ] 从 T02 事件表构造分批输入。运行 `node --test tests/timeline.test.mjs`，先确认缺少聚合时失败，再实现函数。覆盖跨批次配对、重复批次、嵌套工具、结束后继续轮询。
- [ ] 空批次若只把 `writer_alive` 从真改为假，仅缺结束事件的行转为“未记录结束”；验证正常结束行、父子关联及原始/送回字段完整。
- [ ] 用 Node 22 跑绿上述命令并在 Ubuntu CI 独立执行。默认 `python -m pytest` 与安装 wheel 均无需 Node。提交 `feat: reduce trace events into timeline rows`。

### T13a 写入端存活与本机只读增量 API

- [ ] 交付 T13a · 实现提交 ________ · 依赖 T02、T07b

**文件**　`src/rsg/trace.py`、`src/rsg/trace_view.py`、`src/rsg/cli.py`。测试 `tests/test_trace_view.py`。

**接口**　`rsg trace <运行ID>` 调用 `serve_trace(data_dir: Path, run_id: str) -> None`，用 T02 的 `paths.data_dir()` 定位 `runs/`，监听 `127.0.0.1` 随机端口。`GET /events?after=N` 返回 `{events: [...], writer_alive: bool}`，只含该运行中 `seq > N` 的完整行；无新行也返回当前存活状态。

- [ ] 编写 `test_viewer_serves_only_requested_run`。同时写两次运行，验证其他运行不可读、同一游标重取结果稳定、推进游标增量不漏、写请求被拒。写入子进程留下一条开始事件，在 Windows 上验证锁仍被持有时可以读取 JSONL，再在它阻塞时和强制退出后读同一游标，分别得到 `writer_alive` 真和假。
- [ ] 运行 `python -m pytest tests/test_trace_view.py::test_viewer_serves_only_requested_run -q`，确认增量服务缺失时失败。
- [ ] 写入端在写首条事件前持有 `<data_dir>/runs/<run_id>.lock` 的操作系统锁，写完末条并 flush 后释放，异常退出由系统释放。`.jsonl` 单独追加，查看端可以同时打开它读取完整行。读端非阻塞探测独立锁的持有状态，文件存在本身不足以判活。服务读取 T02 格式，保留异常退出前的完整前缀。验证残留标记文件、末尾半行都不会让已死写入端显示为存活。
- [ ] 启动命令打开本机 URL，浏览器不可用时打印 URL。运行 `python -m pytest tests/test_trace_view.py -q` 和 `python -m pytest -q`，通过后提交 `feat: serve read-only live trace events locally`。

### T13b 可点选的输入、模型和工具时间轴

- [ ] 交付 T13b · 实现提交 ________ · 依赖 T13s、T13a、T11b、T12、T15

**文件**　`src/rsg/web/index.html`、`src/rsg/web/trace.js`、`src/rsg/web/trace.css`、`src/rsg/trace_view.py`。测试 `tests/test_trace_web.py`。

**接口**　页面从 T13a 的 HTTP 增量接口读数据，把每批事件和写入端存活状态交给 T13s 的 `reduceTimeline`，渲染其返回的行。浏览器和 Node 测试导入同一文件。

- [ ] 编写 `test_trace_page_serves_assets_and_events`，用 T05a 的读文件脚本及 T11b 的摘要钩子生成真实格式的轨迹，验证入口页可载入所引用的 JS、CSS、`.mjs` 及同源增量数据。
- [ ] 运行 `python -m pytest tests/test_trace_web.py::test_trace_page_serves_assets_and_events -q`，确认页面缺失时失败。
- [ ] `trace.js` 只负责拉取、选择与渲染，把增量响应交给已测的聚合函数。静态服务按 JavaScript MIME 类型提供 `.mjs`。实现三行时间轴和可展开详情。模型项显示提示来源、脱敏请求、配置与回报模型；工具项显示耗时、父子调用、执行器、原始与最终参数、两份结果。用 `textContent` 显示外部数据。未结束的项在写入端退出后显示“未记录结束”，保留空的结束时间。
- [ ] 浏览器验收：在页面打开时释放工具屏障，依次点击第一次请求、读取工具、第二次请求，对照原文、摘要与实际送回内容，再结束运行并重开。追加带 `<b>文本</b>` 的结果，确认能逐字看到标签，重复轮询不新增重复行；另打开异常退出的运行核对状态，并用 `rsg demo` 的运行 ID 回看 T15 的运费修复轨迹。
- [ ] 运行 `python -m pytest tests/test_trace_web.py -q` 和 `python -m pytest -q`，记录浏览器验收结果后提交 `feat: inspect model and tool calls on the timeline`。

### T14 打包一个独立插件并验证真实发现

- [ ] 交付 T14 · 实现提交 ________ · 依赖 T12

**文件**　`examples/workspace_plugin/pyproject.toml`、`examples/workspace_plugin/src/workspace_plugin/__init__.py`、`docs/plugins.md`。测试 `tests/test_plugin_example.py`。

**接口**　样例包以 rsg.plugins 入口点 workspace-example 暴露 register(registry)。文档使用 T11a、T11b、T12 的公开接口，从安装、启用、回看轨迹一直写到停用。

- [ ] 在 `test_example_registers_public_extensions` 及相邻用例写下可观察行为。用样例插件注册工具、修改提示、压缩很长的工具历史、调整工具参数并注册执行器。断言 `plugin_name in event_sources`，Mock 收到的上下文与详情一致。在开发环境将样例包安装为 editable，经 `importlib.metadata.entry_points` 真实发现该包，验证启用及停用后的新会话；干净 venv 的双 wheel 安装由 T19 验收。
- [ ] 运行 `python -m pytest tests/test_plugin_example.py::test_example_registers_public_extensions -q`，确认缺少样例入口时失败。
- [ ] 制作可单独 build/install 的样例。默认执行器与样例执行器对同一无害探针给出可辨识结果。文档给出 handler 的 `ctx.call_tool` 及执行器的 `run_default()` 用例。文档说明插件按进程用户权限运行、切换生效时机和失败处理。测试在临时开发环境执行 `python -m pip install --no-deps -e examples/workspace_plugin` 并读取实际入口元数据。
- [ ] 运行 `python -m pytest tests/test_plugin_example.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: publish a shareable example extension`。

## 阶段四 · 评测、发布与实测

### T16 电路题起始工程与独立评分

- [ ] 交付 T16 · 实现提交 ________ · 依赖 无

**文件**　`benchmarks/circuit/starter/simulator.py`、`benchmarks/circuit/starter/test_public.py`、`benchmarks/circuit/grader.py`、`benchmarks/circuit/calibrate.py`、`benchmarks/circuit/README.md`。测试 `tests/test_circuit_grader.py`。

**接口**　实现题目入口 simulate(circuit: dict, traces: list) -> list。circuit 约定 inputs 为输入名列表，gates 为 (输出名, 类型, 输入名列表) 列表，registers 为 (名称, 初值, 下一值信号名) 列表，outputs 为信号名列表。每组 trace 为逐周期输入位列表。评分入口 `grade(submission: Path, seed: int, *, workload_size: int, target_speedup: float) -> dict` 接受冻结的规模与门槛。`python -m benchmarks.circuit.calibrate --seed N --workload-size N --target-speedup R --out <文件>` 对同一夹具上的正确朴素基线和正确参考提交计时，生成 T18a 约定的 `calibration.json`。`workload_size` 固定本批输入 trace 数量。

- [ ] 在 `test_circuit_oracle_and_timing` 及相邻用例写下可观察行为。给互接寄存器初值 (1,0)，断言 `outputs == [[(1,0),(0,1),(1,0)]]`（输出每周期为元组）。初始错误实现公开用例失败，参考实现通过。留出用例含乱序门、扇出和多组重置；任一错位时不计加速比。
- [ ] 运行 `python -m pytest tests/test_circuit_grader.py::test_circuit_oracle_and_timing -q`，确认目标用例因本项行为缺失而失败。
- [ ] 先做逐周期 oracle 与公开错误夹具，再做固定种子留出组、正确的朴素基线与计时器。每方预热一次、同机交替五次取中位数；报告两个时间和比值。提速 2 倍只作待校准目标，正式测前固定规模和门槛。只把 starter 拷给 agent。
- [ ] **确定性验收。** 用假时钟验证交替顺序、预热次数和中位数；自动测试只断言评分规则与正确性，用假样本验证校准文件的字段、五对样本和中位数比值；参考结果须先通过正确性检查。T20 在正式作答前到交付机运行校准，T16 的实现提交以确定性测试验收。
- [ ] 运行 `python -m pytest tests/test_circuit_grader.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: prepare and score the circuit challenge`。

### T17 动效时间轴题起始工程与独立评分

- [ ] 交付 T17 · 实现提交 ________ · 依赖 无

**文件**　`benchmarks/timeline/starter/timeline.py`、`benchmarks/timeline/starter/test_public.py`、`benchmarks/timeline/grader.py`、`benchmarks/timeline/README.md`。测试 `tests/test_timeline_grader.py`。

**接口**　题包接口 Timeline.add_layer(name, parent=None)、set_key(name, frame, xy, mode)、sample(name, frame)、undo()、redo()、to_json()、Timeline.from_json(text)；默认 mode=linear，跨帧模式取左端，支持 hold。grade(submission: Path, seed: int) -> dict。

- [ ] 在 `test_timeline_sample_and_roundtrip` 及相邻用例写下可观察行为。父层末帧从 20 改 40，子层偏移 3，断言 `xs == [13,23,13,23]` 对应编辑前、后、撤销、重做。留出评分比对多级父层、定格切换帧、区间端点、乱序取样、撤销后另作编辑、工程往返，绝对误差 `<= 1e-6`。
- [ ] 运行 `python -m pytest tests/test_timeline_grader.py::test_timeline_sample_and_roundtrip -q`，确认目标用例因本项行为缺失而失败。
- [ ] 先给出骨架、合法操作格式、初始工程和公开序列，再制作只读参考与留出用例。报告各组通过数、失败类别及全过标志；用正确参考和已知错误样例分别测评分器的正反路径。
- [ ] 构造只有保存重开会出错的提交，检查评分器能报告该组失败。
- [ ] 运行 `python -m pytest tests/test_timeline_grader.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: prepare and score the timeline challenge`。

### T18a 评测编排、工作区隔离与独立评分

- [ ] 交付 T18a · 实现提交 ________ · 依赖 T06、T09、T16、T17

**文件**　`benchmarks/run.py`、`benchmarks/README.md`。测试 `tests/test_bench_runner.py`。

**接口**　`python -m benchmarks.run <prepare|run|grade> <circuit|timeline> --out <运行目录>`。`prepare` 接收 `--seed`、`--max-steps`、`--timeout`；电路题另传 `--calibration <文件>`。`run` 接收 `--model`、`--effort` 并将原值交给 T09 的 `rsg.runtime.open_session`；T08 的凭据来源与 `rsg run` 相同。以本题的全新答题目录和宿主公开命令授权创建会话，调用 `session.turn(题面, limits=冻结预算, verify=公开检查)`。`grade` 根据 manifest 重建评分环境。

**阶段间文件契约**　以下路径均相对命令的 `--out`，授权与评分材料留在答题工作区之外。JSON 字段名供 T16、T18b、T20 直接复用。

| 文件 | 写入与读取 | 字段及校验 |
|---|---|---|
| `calibration.json` | T20 先用 T16 的校准命令生成，电路题 `prepare` 将输入原样归档在此 | `seed`、`workload_size`、`fixture_sha256`、`environment`（`platform`、`cpu`、`python`）、`baseline_seconds` 和 `reference_seconds`（各五个正数）、`reference_speedup`（两组中位数之比）、`target_speedup`。先各预热一次再交替采样。种子、夹具或实测环境不符时报告差异，正式挑战前重新校准 |
| `manifest.json` | `prepare` 写，`run`、`grade` 和报告读 | `task`（`circuit` 或 `timeline`）、`seed`、`fixture_sha256`、`max_steps`、`timeout_s`、`environment`、`calibration_sha256`（时间轴题为 `null`）。夹具哈希覆盖题面、starter、参考实现及评分材料。电路题以归档校准文件的哈希冻结规模和门槛；重跑前复核哈希，新配置使用新目录 |
| `run.json`、`trace.jsonl` | `run` 写，`grade` 和报告读 | `run.json` 含 `task`、`status`（`completed/failed/not_run`）、`run_id`、`requested_model`、`requested_effort`、`reason`、`verification` 和 `trace_file`。有运行时在工厂的异步上下文退出后，从该会话归档 T02 的完整脱敏轨迹到 `trace.jsonl`；入口未就绪时保留原因，尚无运行 ID 或轨迹的字段取 `null` |
| `grade.json` | `grade` 写，报告读 | `task`、`run_id`、`public_exit_code`、`public_passed`、`hidden_passed`、`cases`（按组列 `name`、`passed`、`total`）、`failures`、`speedup`、`target_met`。公开与留出结果独立记录，未执行的检查及不适用的性能字段取 `null`；电路全部正确后方可计算性能 |

正式运行从安装了 T19 wheel 的解释器启动仓库中的 `benchmarks.run`，CLI 和评测导入同一个已安装的 `rsg`。离线用例向评测 `run` 处理函数注入 ScriptedProvider 的会话工厂和合成校准数据。

- [ ] 编写 `test_grade_uses_clean_original_fixtures`。让测试替身篡改答题目录的公开断言并交错误实现，原始公开检查和留出评分均应失败。另测公开通过、留出失败，以及两次作答目录不同。
- [ ] 运行 `python -m pytest tests/test_bench_runner.py::test_grade_uses_clean_original_fixtures -q`，确认缺少干净评分时失败。
- [ ] 按题名只将题面与 starter 放入答题工作区，使用 Session 及宿主指定的公开检查驱动作答。评分时重建原始夹具，仅导入 `simulator.py` 或 `timeline.py`，在独立子进程运行 grader；记录命令失败或超时的阶段。将预授权命令、参考实现和留出材料保存在答题目录外。
- [ ] 对生产入口加一项离线集成测试：保留真实工厂，注入合成凭据和本地假 HTTP transport，从评测命令传入模型与强度，比对发送体、归档轨迹和 `run_id`，检查凭据没有落盘。用确定性脚本离线演练三个子命令，覆盖缺失或哈希不匹配的校准输入；从同一 manifest 分别复测参考和错误提交。运行 `python -m pytest tests/test_bench_runner.py -q` 和 `python -m pytest -q`，通过后提交 `feat: run reproducible independent evaluations`。

### T18b 评测报告与模型角色归因

- [ ] 交付 T18b · 实现提交 ________ · 依赖 T18a、T02

**文件**　`benchmarks/report.py`、`benchmarks/README.md`。测试 `tests/test_bench_report.py`。

**接口**　`build_report(run_dir: Path, *, outer_model: dict | None = None) -> dict` 读取 T18a 的 `manifest.json`、`run.json`、该运行的 `trace.jsonl` 及 `grade.json`。核对题名和可用的 run ID，混用另一运行的评分文件应报错。未运行或未评分时保留缺项状态。内层模型从实际请求与服务回报读取，可选外层记录含 `model`、`effort`、`evidence`（证据路径）；外层信息独立于内层模型与成绩。`python -m benchmarks.report --out <运行目录> [--outer-model <JSON 文件>]` 将返回值写入同目录 `report.json`。

- [ ] 编写 `test_report_distinguishes_model_role`。构造 Astra 在 `rsg` 内、外层 Astra 驱动内层其他模型、指定入口缺失三例，分别核对内外层模型、来源与分数归属。缺入口时 `astra_score is None`，真实作答失败和未运行的状态不同。
- [ ] 运行 `python -m pytest tests/test_bench_report.py::test_report_distinguishes_model_role -q`，确认角色归因缺失时失败。
- [ ] 生成逐题报告，保留 run ID、请求模型与强度、回报模型、耗时、工具次数、公开检查退出码、停止原因、留出结果、失败类别及适用的加速比。未回报字段标为“未报告”。从 T18a 真正生成的一套离线文件构建 `report.json`，测试公开通过且留出失败、替换另一 run 的 `grade.json` 被拒绝，以及 `not_run` 缺少轨迹和评分时仍能出报告。用合成数据补齐内外层角色组合，全程无需模型密钥。
- [ ] 运行 `python -m pytest tests/test_bench_report.py -q` 和 `python -m pytest -q`，通过后提交 `feat: report evaluation evidence by model role`。

### T19 Windows wheel 与干净安装

- [ ] 交付 T19 · 实现提交 ________ · 依赖 T07c、T09、T13b、T14、T15

**文件**　`pyproject.toml`、`.github/workflows/ci.yml`、`README.md`、`docs/plugins.md`。测试 `tests/test_distribution.py`。

**接口**　发布物为 rosegold-harness 的 wheel 及样例插件 wheel，提供 rsg 命令。tests/test_distribution.py 在临时 venv 安装构建产物，在仓库外运行命令；构建工具加到 dev 依赖。

- [ ] 在 `test_installed_wheels_expose_cli_plugin_and_assets` 及相邻用例写下可观察行为。断言干净安装后 `help_code == demo_code == 0`、示例插件可列出、三个执行器事件与 T12 一致，并能读到 HTTP 视图的静态资源。验收从 wheel 读取 `timeline.mjs` 等全部页面资源。交互行为由 T13b 的浏览器验收覆盖。
- [ ] 运行 `python -m pytest tests/test_distribution.py::test_installed_wheels_expose_cli_plugin_and_assets -q`，确认目标用例因本项行为缺失而失败。
- [ ] 补 wheel 包数据、命令入口、第三方依赖及许可证说明。验证 python -m build --wheel 与 python -m build --wheel examples/workspace_plugin，保留现有 `ubuntu-latest` / Python 3.12 单测，保留 T13s 的 Node 聚合测试，新增 `windows-latest` / Python 3.11 作业，在仓库外的全新 venv 验证宿主与插件两个 wheel。本地可用当前 Python 3.11+ 演练并记录实际版本。README 提供建 venv、从 wheel 安装、auth、run、demo、trace 和插件启停的 PowerShell 示例。
- [ ] 在仓库以外的工作目录运行已安装的 rsg，用真实运行 ID 启动查看服务，检查响应与 wheel 中 CSS、JS、`.mjs` 的字节一致，并记录实测平台。
- [ ] 运行 `python -m pytest tests/test_distribution.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `build: verify distributable wheels on Windows`。

### T20 里程碑 · 真实模型挑战与证据归档

- [ ] 交付 T20 · 证据提交 ________ · 依赖 T18b、T19

**文件**　`AGENT_LOG.md` 记录每题的证据路径、脱敏摘要与限制。逐次运行的 manifest、轨迹及报告由 T18a、T18b 生成。

**验收**　使用 T19 安装版和冻结题包；实测前核实 Astra 6.2 极高的入口、推理设置和实际角色。模型在内层作答与外层驱动的记录分别归因。

- [ ] **先校准，再冻结。** 在交付机运行 T16 的 `benchmarks.circuit.calibrate`，保存 `calibration.json`，检查五对原始样本和参考提速，按实测确定正式规模与目标。先运行 `prepare circuit --calibration <文件>` 和 `prepare timeline`（均传独立 `--out`、固定种子和预算），保存并核对两份 `manifest.json`。校准文件或环境变化后在新目录重做准备。
- [ ] 对两个运行目录分别执行 `python -m benchmarks.run run <题名> --out <运行目录> --model <内层模型>`，有明确强度时加 `--effort`。记录可核验的入口和 run ID；如果 Astra 在外层驱动，则用 T18b 的 `--outer-model` 单独附上外层证据。公开或留出检查失败时仍保存真实作答和成绩。入口或网络不可用时，记下未运行项和原因，保留该项待验状态。
- [ ] 用 T18a 的 `grade` 对已作答题目写 `grade.json`，通过 T18b 的 `benchmarks.report` 从各自目录生成 `report.json`。核对实际请求配置、服务回报、停止原因、公开检查、留出结果及性能；只有经核实的 Astra 作答才归入相应 Astra 成绩。
- [ ] 将两题脱敏证据位置、工程验收结果和成绩写入 `AGENT_LOG.md`。从日志能追到具体运行与对应报告后提交 `docs: record first-version acceptance evidence`。

## 自检与交接

| 规约章节 | 对应证据 |
|---|---|
| §1–§3 产品、模型与模块 | T01、T03、T04b、T05a、T07b、T09 验证从命令到模型与工具的调用路径 |
| §4 对话、澄清、排队、停止 | T05a、T05b、T06、T07a、T07b、T07c 核对会话与终端行为 |
| §4.1 轨迹 | T02 定事件字段，T05p、T05a、T09r、T09 核对每次实发，T11b 核对工具结果，T13s 验证聚合，T13a、T13b 验证实时与回看 |
| §4.2 插件自由度 | T10、T11a、T11b、T12、T14 验证发现、改写与可逆替换，T19 验证双 wheel 分发 |
| §5 信任边界 | T02、T03、T04b、T08、T11b、T12、T13a、T13b 验证脱敏、授权、受信插件及本机展示 |
| §6 离线与真实测评 | T06、T15、T16、T17、T18a、T18b 与 T20 的真实记录，工程结论与模型成绩单列 |
| §7–§8 分发、范围 | T19 的干净 Windows 安装；第一版交付范围以已确认的规约为准 |

冷启动选点建议为 T03（文件工具契约）和 T05a（模型与工具往返）。按 `SPEC_PROCESS.md` 选 1–2 项时可分别使用已具备前置接口的仓库快照。若从当前空骨架开始，可选 T01 → T03；T05a 则适合在 T04b、T05p 已交付后检查。验证沿用全新会话，记录实际卡点。

进入实施前审阅本计划。正式交付时从干净安装验证规约 §4.1 的读取轨迹和 §4.2 的执行器切换，用真实运行报告核对两道挑战的结果。
