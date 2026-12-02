# Rosegold Harness v1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL for implementation · 正式实施可使用 `superpowers:subagent-driven-development`（建议）或 `superpowers:executing-plans`，按下列复选框逐项交付。
>
> **状态**　2026-12-02，第一版规约已由项目负责人确认。本计划待审阅，任务均未开始。

**Goal**　让用户用轻量的 Python coding agent 自主完成工作区任务，逐次检查真实模型请求与工具结果，并通过独立插件可逆地替换工具执行器。

**Architecture**　一个会话持有历史和待处理输入；每一轮可以直接回答、澄清或调用工具。宿主组装请求、授权最终操作、记录事件。真实 provider、Mock 和各执行器共用这条路径，轨迹查看器只读事件。

**Tech Stack**　Python 3.11+、pytest、Hatchling。实现选型为标准库 `asyncio`、`argparse`、`importlib.metadata`、JSONL 和本机 HTTP 服务，异步 HTTP 使用 `httpx`，系统钥匙串使用 `keyring`。首个交付平台为 Windows。

**Spec**　[SPEC.md](SPEC.md)（本次签字依据为提交 `a12832c` 中的第一版设计稿）。跨 harness 派单属于第二版。冷启动验证由项目负责人另行组织。

## Global Constraints

- 每次实际发送保存一份脱敏请求快照；原始消息顺序、工具定义、实际发送的上下文可核对。重试另记，请求配置和服务回报分开。轨迹不持久化认证头、凭据字段或已知密钥值。
- 插件来自 Python 入口点 `rsg.plugins`，显式启用、启动时固定配置；同一次运行只有一个执行器。启停不改安装源码。核心继续掌管轨迹与最终命令授权。
- 同一任务可零工具回答。结束原因与验证结果独立；Astra 6.2 极高的入口和模型角色由实测确认。工程验收、公开检查和留出成绩分别记录。
- 执行时在仓库根使用 `python -m pip install -e ".[dev]"`。每项从红测起，红测必须暴露该项缺失的行为，环境错误先修正。每个短步骤目标 2–5 分钟，大项按列出的行为切片重复红绿循环。每个任务完成后提交所列文件，用实际实现提交的 hash 回填该任务标题并打勾；在随后一次文档提交中保存记录，避免提交自引用。
- 起点只有 `src/rsg/__init__.py` 和 `tests/test_smoke.py`。2026-12-02 在 Windows、Python 3.14.6 上运行 `python -m pytest -q`，基线为 1 passed。下列其他命令和测试是实施时的验收条件。

## Review Focus

1. 模型已给出工具调用但响应遭截断，缺损调用应零执行。见 T05。
2. 插件将已授权命令换成别的参数，重新校验最终调用，拒绝时零副作用。见 T11。
3. 工具已经写入磁盘，后置钩子才失败，失败应可定位且写入只发生一次。见 T12。
4. 请求超时重试或进程写到半行崩溃，能分辨每次真实尝试并回看所有完整事件。见 T02、T09、T13。
5. 长命令期间用户先补充要求再取消，队列、终止原因、在途子进程和已产生的修改都能解释。见 T04、T07。

## 文件分工与交付顺序

| 任务 | 主要位置 | 交付 |
|---|---|---|
| T01–T07 | `src/rsg/contracts.py`、`llm.py`、`trace.py`、`tools.py`、`commands.py`、`core.py`、`cli.py` | 无密钥也能走通的单 agent、工具、运行记录与终端 |
| T08–T09 | `src/rsg/auth.py`、`deepseek.py` | 真实 provider 与凭据处理 |
| T10–T12 | `src/rsg/plugins.py`、`hooks.py`、`core.py` | 发现、启停、钩子与可逆替换 |
| T13–T15 | `src/rsg/trace_view.py`、`src/rsg/web/`、`examples/workspace_plugin/`、`src/rsg/demo.py` | 轨迹 UI、可分享的示例插件及离线演示 |
| T16–T20 | `benchmarks/`、`pyproject.toml`、`.github/workflows/ci.yml`、`README.md` | 两道改编题、独立评分、wheel 和真实模型记录 |

开发时按编号可串行执行；每项标题下的依赖可用于分工。路径相对仓库根，未存在的目标由其首个任务创建。测试中的简短断言列出必须成立的行为；大写样例和描述过的 fixture 由该任务在所列测试文件内构造，避免误用真实网络、用户钥匙串或个人工作目录。`dict` 在接口中指可 JSON 序列化的对象。I/O 使用异步调用，普通 pytest 用 `asyncio.run` 驱动即可。

## 阶段一 · 单 agent 与工作区

### T01 Mock 模型走真实的请求边界

- [ ] 交付 T01 · 实现提交 ________ · 依赖 无

**文件**　`src/rsg/contracts.py`、`src/rsg/llm.py`。测试 `tests/test_llm.py`。

**接口**　产出 Reply(message: dict, finish_reason: str, reported_model: str | None, usage: dict | None)；Provider.prepare(messages: list[dict], tools: list[dict], model: str, effort: str | None) -> dict 和异步 Provider.send(body: dict) -> Reply。ScriptedProvider(replies) 实现两者并公开 received。 Reply 和工具协议类型放 contracts.py；启动时缺少服务回报字段取 None。

- [ ] 在 `test_mock_receives_frozen_request` 及相邻用例写下可观察行为。给模型发“你好”，脚本返回 text-only assistant。随后修改调用者的历史。断言 `mock.received[0]['messages'][0]['content'] == '你好'`、`reply.message['content'] == '你好'`；脚本耗尽有明确异常。
- [ ] 运行 `python -m pytest tests/test_llm.py::test_mock_receives_frozen_request -q`，确认目标用例因本项行为缺失而失败。
- [ ] 实现序列化、深拷贝与脚本顺序；保留服务返回的 assistant 消息供下一轮使用。另测单个回复里同时包含正文和带 ID 的工具调用。
- [ ] 运行 `python -m pytest tests/test_llm.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: add provider contract and offline model` 并回填实现提交号。

### T02 先落盘、可配对的运行事件

- [ ] 交付 T02 · 实现提交 ________ · 依赖 T01

**文件**　`src/rsg/trace.py`。测试 `tests/test_trace.py`。

**接口**　产出 Trace(directory: Path, secrets: tuple[str, ...])、Trace.run_id、Trace.emit(kind: str, data: dict, *, parent: str | None = None) -> str 和 read_events(directory: Path, run_id: str) -> list[dict]。

- [ ] 在 `test_trace_survives_partial_line` 及相邻用例写下可观察行为。临时目录开一个 run，写父、子两条事件后模拟中断，在尾部追加不完整 JSON。断言 `len(events) == 2`、`events[1]['parent'] == events[0]['id']`、`events[1]['seq'] > events[0]['seq']`。另测递归敏感字段和字符串中已知假 key 被屏蔽，输入对象未被修改。
- [ ] 运行 `python -m pytest tests/test_trace.py::test_trace_survives_partial_line -q`，确认目标用例因本项行为缺失而失败。
- [ ] 每运行一个 UUID 文件，每行含 seq、id、parent、kind、时间、data；完整行立即 flush，耗时用单调钟。读端只忽略末尾半行，内部坏行报告位置。对路径只接受合法运行 ID，分离两次并行运行的数据。 data 记录 start/end 的 status 与关联 ID；查看端按关联 ID 折叠，耗时与系统墙钟时间分开。
- [ ] 将新写入的 JSONL 保存在临时目录，逐行解析并查找合成的敏感值；磁盘原文同样应通过脱敏断言。
- [ ] 运行 `python -m pytest tests/test_trace.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: persist redacted run events` 并回填实现提交号。

### T03 工作区文件工具

- [ ] 交付 T03 · 实现提交 ________ · 依赖 T01

**文件**　`src/rsg/contracts.py`、`src/rsg/tools.py`。测试 `tests/test_tools.py`。

**接口**　产出 ToolCall(id: str, name: str, args: dict)、ToolResult(content: str, is_error: bool, exit_code: int | None = None)；WorkspaceTools(root: Path).execute(call: ToolCall) -> ToolResult 和 definitions() -> list[dict]。

- [ ] 在 `test_workspace_edit_is_scoped` 及相邻用例写下可观察行为。在临时子目录创建 UTF-8 文件、读取、精确替换后搜索。断言 `result.is_error is False`、`path.read_text(encoding='utf-8') == '新内容'`。零处或多处匹配返回错误且原文不动。绝对外部路径、越界父路径、指向外部的链接均不能读写。
- [ ] 运行 `python -m pytest tests/test_tools.py::test_workspace_edit_is_scoped -q`，确认目标用例因本项行为缺失而失败。
- [ ] 分切片实现 list/search/read、create、edit。每个工具的 JSON 定义注明必填参数；create 用排他创建；edit 检查唯一旧文本并原子替换。对已存在项和新建目标的父目录解析真实位置。
- [ ] 运行 `python -m pytest tests/test_tools.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: add scoped workspace file tools` 并回填实现提交号。

### T04 命令授权、输出和取消

- [ ] 交付 T04 · 实现提交 ________ · 依赖 T03

**文件**　`src/rsg/commands.py`。测试 `tests/test_commands.py`。

**接口**　消费 ToolResult；产出异步 run_command(argv: list[str], cwd: Path, authorize, cancel: asyncio.Event) -> ToolResult，authorize 接收规范化后的 cwd 与完整 argv 并返回是否允许。

- [ ] 在 `test_cancel_command_keeps_prior_write` 及相邻用例写下可观察行为。用当前 Python 解释器启动受控 fixture，先写 marker 再等待。收到 marker 后 cancel。断言 `marker.exists()`、`result.is_error`，子进程在超时界限内退出。另测未授权 argv 零启动、输出非 ASCII、stderr 与非零退出码均保留。
- [ ] 运行 `python -m pytest tests/test_commands.py::test_cancel_command_keeps_prior_write -q`，确认目标用例因本项行为缺失而失败。
- [ ] 分切片实现授权与子进程启动、输出收集、取消与清理。用参数数组启动；持续排空输出并保留可读摘要。只清理此次启动的进程树，对 Windows 做真实子进程验证。向调用者区分命令失败、拒绝和取消。
- [ ] 在拒绝授权的用例里注入记录调用次数的启动器，并断言启动次数为 0。
- [ ] 另起一个受控的父子进程，用显式取消和超时分别验证清理路径。
- [ ] 运行 `python -m pytest tests/test_commands.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: run authorized cancellable commands` 并回填实现提交号。

### T05 从直接回答到工具循环

- [ ] 交付 T05 · 实现提交 ________ · 依赖 T01–T04

**文件**　`src/rsg/core.py`。测试 `tests/test_core.py`。

**接口**　产出 Session(provider, tools, execute, trace, *, model, effort=None)、异步 Session.turn(text: str, *, limits, verify=None) -> Outcome。Outcome 含 reason、answer、verification、changed_files；execute 是异步调用入口，接收 ToolCall，返回 ToolResult。此项定义 Limits(max_steps: int, timeout_s: float) 和无检查的默认值；T06 实现预算与复验语义。

- [ ] 在 `test_failed_tool_can_recover` 及相邻用例写下可观察行为。脚本依次返回带正文的未知工具调用 c1、读取调用 c2、最终回答。断言 `out.reason == 'answered'`、第三次请求中的 tool 结果引用 c2、c1 的错误曾送给模型一次。单次问答断言 `len(mock.received) == 1` 且执行记录为空。截断的工具参数产生零次执行。
- [ ] 运行 `python -m pytest tests/test_core.py::test_failed_tool_can_recover -q`，确认目标用例因本项行为缺失而失败。
- [ ] 先做零工具回合，再展开完整回复中的工具调用，每个调用配对回填并记录。增加内置控制工具 ask_user(question)，一次性调用以 needs_input 及原问题返回；交互回答回填原调用并保留会话历史。记录修改成功的路径；保留可读错误供模型纠正。 同一回复内多调用按返回顺序执行；ask_user 属于宿主控制工具，区别于普通文本回答。
- [ ] 先让 text-only 脚本跑绿；再加入带正文的工具请求，检查工具结果和 ID 同时进入下一次请求。
- [ ] 加入结构化 ask_user 路径；等待用户回答时保留会话，单次调用返回可读的问题。
- [ ] 运行 `python -m pytest tests/test_core.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: drive agent turns from model and tool results` 并回填实现提交号。

### T06 预算、验收与终态

- [ ] 交付 T06 · 实现提交 ________ · 依赖 T05

**文件**　`src/rsg/core.py`。测试 `tests/test_completion.py`。

**接口**　补齐 Limits(max_steps: int, timeout_s: float)；verify 是宿主提供的异步零参检查，返回 ToolResult。Outcome.verification 为 not_requested / not_run / passed / failed；reason 独立保存。

- [ ] 在 `test_failed_check_returns_to_model` 及相邻用例写下可观察行为。用临时实现和只读检查，模型第一次报完成时断言检查退出码为 1；第二次修改后通过。断言 `out.verification == 'passed'`、`len(check_attempts) == 2`。预算缩短重跑应得到 `('budget', 'failed')`；纯问答 `('answered', 'not_requested')`。
- [ ] 运行 `python -m pytest tests/test_completion.py::test_failed_check_returns_to_model -q`，确认目标用例因本项行为缺失而失败。
- [ ] 分切片实现可注入时钟的整轮预算、提交前宿主复验、单一 run/turn 结束事件。步数按模型决策计，传输重试单列且受总时限约束；超时覆盖正在等待的模型、工具和检查。新修改使过期检查失效。
- [ ] 将模型故意提前声称完成的用例跑绿，再调低预算验证同一场景保留失败证据。
- [ ] 运行 `python -m pytest tests/test_completion.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: separate verification evidence from stop reasons` 并回填实现提交号。

### T07 终端入口、追问和中途补充

- [ ] 交付 T07 · 实现提交 ________ · 依赖 T05–T06

**文件**　`src/rsg/cli.py`、`src/rsg/cli_io.py`、`src/rsg/core.py`、`pyproject.toml`。测试 `tests/test_cli.py`。

**接口**　产出 cli.main(argv: list[str] | None = None) -> int，注册 rsg = rsg.cli:main；Session.enqueue(text: str) 和 Session.cancel()。CLI 接收可注入的输入输出及会话工厂，真实默认工厂在 T09 接上。

- [ ] 在 `test_steering_arrives_at_next_request` 及相邻用例写下可观察行为。让工具等待屏障，在等待期间输入补充要求；断言第二个请求恰含该消息一次，终端先显示“已排队”再“已送入模型”。另测零工具问答、澄清后补答、回合刚结束时入队、Ctrl-C 保留文件并只有一个终态。
- [ ] 运行 `python -m pytest tests/test_cli.py::test_steering_arrives_at_next_request -q`，确认目标用例因本项行为缺失而失败。
- [ ] 分别接入 rsg run 的互动模式和带任务文本的一次性模式。在等待操作时也处理输入；授权答复与普通消息按提示路由。公开 --model、--effort、--max-steps、--timeout、--allow-argv（可重复的完整 JSON 参数数组）和 --executor；默认预算定为 48 步/900 秒，可覆盖。stdout 给回答，进度与 run ID 写 stderr。退出码 0 为正常回答/指定检查已过，2 需补输入，130 取消，1 为其余未完成或失败。 初期用测试注入 ScriptedProvider 验证 CLI；生产工厂在 T09 接 DeepSeek。
- [ ] 在 cli_io.py 单独验证普通输入入队与确认授权的回答分流，再接主循环。
- [ ] 用短命令与受控的慢命令分别检查 Ctrl-C、退出码和 stderr 的进度信息。
- [ ] 运行 `python -m pytest tests/test_cli.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: expose interactive and one-shot agent commands` 并回填实现提交号。

## 阶段二 · 凭据与真实模型

### T08 系统钥匙串与凭据来源

- [ ] 交付 T08 · 实现提交 ________ · 依赖 T07

**文件**　`src/rsg/auth.py`、`src/rsg/cli.py`、`pyproject.toml`。测试 `tests/test_auth.py`。

**接口**　产出 CredentialStore(backend, environ).resolve() -> tuple[str, str]、set(value: str)、status() -> tuple[str, bool]、clear()。真实后端使用 keyring；测试注入内存后端。

- [ ] 在 `test_auth_never_echoes_key` 及相邻用例写下可观察行为。给环境与钥匙串不同的合成值。断言显式 DEEPSEEK_API_KEY 优先、clear 后只移除已存值、无凭据时 auth status 能报告不可用。断言 `fake_key not in stdout + stderr`，后端不可用报告原因。
- [ ] 运行 `python -m pytest tests/test_auth.py::test_auth_never_echoes_key -q`，确认目标用例因本项行为缺失而失败。
- [ ] 接入 auth set/status/clear；set 用 getpass 输入，命令行和错误消息不带明文。真实 provider 可获取凭据值，显示和日志只获取来源。编写纯离线认证测试。 缺少在线凭据的用户仍可运行 demo 与 trace。
- [ ] 运行 `python -m pytest tests/test_auth.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: manage provider credentials with the OS keyring` 并回填实现提交号。

### T09 接入 DeepSeek，逐次核对发送快照

- [ ] 交付 T09 · 实现提交 ________ · 依赖 T01–T02、T05–T08

**文件**　`src/rsg/deepseek.py`、`src/rsg/cli.py`、`src/rsg/core.py`、`pyproject.toml`、`.env.example`。测试 `tests/test_deepseek.py`。

**接口**　DeepSeekProvider(client, key, base_url) 实现 Provider；通过 httpx.AsyncClient 注入本地假 transport。配置入口沿用 RSG_LLM_BASE_URL 和 RSG_LLM_MODEL。主机以同一条 send 路径发送 Mock 与真实请求。

- [ ] 在 `test_transport_retry_has_distinct_request_ids` 及相邻用例写下可观察行为。假 transport 顺序返回 429 和成功的 tool_calls 回包。比较每次收到的 JSON 与对应脱敏快照；断言 `len(start_ids) == len(set(start_ids)) == 2`，Authorization 仅在传输层出现。返回模型名与请求名不同时两者均可辨认。401、无效模型和不支持的显式推理强度有可读错误。
- [ ] 运行 `python -m pytest tests/test_deepseek.py::test_transport_retry_has_distinct_request_ids -q`，确认目标用例因本项行为缺失而失败。
- [ ] 分切片做非流式 HTTP 适配、工具回复往返、可取消的有限重试。保留协议要求回传的 assistant 字段。宿主在发送边界记录最终 JSON；禁用底层隐式重试，仅在选定的临时请求错误且预算允许时再尝试一次。示例初始模型采用 deepseek-flash，显式配置优先。[官方接口说明](https://api-docs.deepseek.com/zh-cn/)
- [ ] 用注入的 HTTP transport 验证请求体、服务回报模型及 tool_call_id 回传，再模拟超时与取消。
- [ ] 运行 `python -m pytest tests/test_deepseek.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: send observable requests through the DeepSeek provider` 并回填实现提交号。

## 阶段三 · 插件、轨迹与演示

### T10 发现、启停与冻结插件配置

- [ ] 交付 T10 · 实现提交 ________ · 依赖 T07

**文件**　`src/rsg/plugins.py`、`src/rsg/cli.py`。测试 `tests/test_plugins.py`。

**接口**　产出 discover() -> dict[str, EntryPoint]、PluginConfig(data_dir: Path).set_enabled(name: str, enabled: bool) 和 snapshot() -> tuple[str, ...]。已启用包按用户配置顺序加载。

- [ ] 在 `test_discovery_does_not_import_disabled_plugins` 及相邻用例写下可观察行为。为 entry_points 注入会计数的替身。调用 list 后断言 `imports == []`，展示名称和分发包来源。已有会话冻结 A，启用 B 并停用 A 后断言 `old == ('A',)`、`new == ('B',)`。重名与注册失败含包名和阶段。
- [ ] 运行 `python -m pytest tests/test_plugins.py::test_discovery_does_not_import_disabled_plugins -q`，确认目标用例因本项行为缺失而失败。
- [ ] 按 rsg.plugins 读取入口元数据。实现 plugin list/enable/disable 及对失效配置的可理解诊断。配置放用户数据目录，顺序稳定；原子更新且并发启停不覆盖彼此。Windows 默认使用本地应用数据目录，测试和演示通过 RSG_DATA_DIR 指定临时目录。 同名入口明确报告冲突；不可用的 entry point 不应破坏其他运行的已有快照。
- [ ] 对两个配置调用者交错启用插件做测试，最终启用列表应保留两次变更。
- [ ] 运行 `python -m pytest tests/test_plugins.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: discover and configure installed plugins` 并回填实现提交号。

### T11 钩子改变请求与工具行为

- [ ] 交付 T11 · 实现提交 ________ · 依赖 T03–T05、T09–T10

**文件**　`src/rsg/plugins.py`、`src/rsg/hooks.py`、`src/rsg/core.py`。测试 `tests/test_hooks.py`。

**接口**　产出 Registry，供入口点 register(registry: Registry) 调用。提供 add_tool(definition, handler)、on_context(fn)、on_prompt(fn)、before_tool(fn)、after_tool(fn)。上下文变换收发 list[dict]；prompt 变换收发 str；before 收发 ToolCall 或返回含错误原因的 ToolResult（拒绝）；after 接收 ToolCall 和 ToolResult，返回 ToolResult。

- [ ] 在 `test_authorization_uses_rewritten_arguments` 及相邻用例写下可观察行为。两个插件按配置顺序将系统提示增补为 AB、压缩历史。断言 Mock 实收与最终快照相等。插件修改预授权 argv 后，断言 `executor_calls == []` 且事件显示拒绝。后置处理时同时断言轨迹中的原始结果、送回模型的结果以及插件来源。
- [ ] 运行 `python -m pytest tests/test_hooks.py::test_authorization_uses_rewritten_arguments -q`，确认目标用例因本项行为缺失而失败。
- [ ] 分别接入新工具、消息/提示变换、工具前后钩子。阶段顺序为处理历史、组装/变换系统提示、provider 序列化与发送；工具按最终参数授权，再执行、记录原始结果、应用后置钩子并回填。拒绝和失败携带调用 ID；受信插件边界写入公开文档。 插件工具与内置工具有一致的调用、结果和父子 ID 约定；额外上下文不能打乱已配对的工具消息。
- [ ] 给调参后被拒绝的调用检查记录的原参数、最终参数与拒绝原因。
- [ ] 对产生子调用的插件用例验证父 ID，并检查插件未注册工具不能被模型调度。
- [ ] 运行 `python -m pytest tests/test_hooks.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: expose ordered context and tool hooks` 并回填实现提交号。

### T12 可逆切换核心执行器

- [ ] 交付 T12 · 实现提交 ________ · 依赖 T10–T11

**文件**　`src/rsg/plugins.py`、`src/rsg/hooks.py`、`src/rsg/core.py`、`src/rsg/cli.py`。测试 `tests/test_executor.py`。

**接口**　Registry.add_executor(name: str, execute) 注册实现；resolve_executor(registry, selected: str | None) 返回唯一标识及执行入口，签名与 T05 的 execute 一致。新会话读取 --executor 和 T10 的配置快照。

- [ ] 在 `test_executor_reverts_on_next_run` 及相邻用例写下可观察行为。同一工作区、同一脚本，新开三次运行，断言 `executor_ids == ['builtin', 'example', 'builtin']` 并核对三个实际输出。启用两个替换实现且未选择时首个请求前失败；指定其中一个即生效。后置钩子在写入后抛错，断言 `write_count == 1`、文件仍在、错误能定位插件和阶段。
- [ ] 运行 `python -m pytest tests/test_executor.py::test_executor_reverts_on_next_run -q`，确认目标用例因本项行为缺失而失败。
- [ ] 实现内置回退、单一替换、显式选择与冲突诊断。宿主包裹执行器记录起止、身份和实际结局；有可能已产生副作用的调用异常不得自动重放。
- [ ] 在旧会话执行时停用插件并启动新会话；断言旧会话保持原执行器，新会话回退。
- [ ] 运行 `python -m pytest tests/test_executor.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: switch tool executors per run` 并回填实现提交号。

### T13 本机轨迹时间轴与详情

- [ ] 交付 T13 · 实现提交 ________ · 依赖 T02、T09、T12

**文件**　`src/rsg/trace_view.py`、`src/rsg/web/index.html`、`src/rsg/web/trace.js`、`src/rsg/web/trace.css`、`src/rsg/cli.py`。测试 `tests/test_trace_view.py`。

**接口**　产出 serve_trace(data_dir: Path, run_id: str) -> None，供 rsg trace <运行ID> 使用。GET /events?after=N 只返回该运行中 seq>N 的完整事件；静态资源随 wheel 分发。

- [ ] 在 `test_viewer_serves_only_requested_run` 及相邻用例写下可观察行为。用两次运行和一个含标签文本的工具结果，断言仅返回所选 run、增量不重不漏、写请求被拒绝。人工再检：保持页打开，追加调用后可点选并见详情；意外中断后重开，完整前缀可见且无伪造的结束时间。
- [ ] 运行 `python -m pytest tests/test_trace_view.py::test_viewer_serves_only_requested_run -q`，确认目标用例因本项行为缺失而失败。
- [ ] 先完成绑定 127.0.0.1 随机端口的只读服务，再做输入/模型/工具三行时间轴和选中详情。显示时间、父子调用、工具原始与生效参数、原始及送回结果、脱敏请求、模型来源。使用 textContent 呈现数据；打开浏览器失败时打印本机 URL。用写入端的存活标记区分仍在执行与缺失结束事件。 暂存已开始且未结束的调用；写入端异常停止后，显示“未记录结束”。
- [ ] 完成三行时间轴与详情的点选，分别用正在运行和已经结束的 run 核对渲染。
- [ ] 运行 `python -m pytest tests/test_trace_view.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: inspect live and saved traces locally` 并回填实现提交号。

### T14 打包一个独立插件并验证真实发现

- [ ] 交付 T14 · 实现提交 ________ · 依赖 T10–T13

**文件**　`examples/workspace_plugin/pyproject.toml`、`examples/workspace_plugin/src/workspace_plugin/__init__.py`、`docs/plugins.md`。测试 `tests/test_plugin_example.py`。

**接口**　样例包以 rsg.plugins 入口点 workspace-example 暴露 register(registry)。文档使用 T11–T12 的公开接口，从安装、启用、回看轨迹一直写到停用。

- [ ] 在 `test_example_registers_public_extensions` 及相邻用例写下可观察行为。用样例插件注册工具、修改提示、压缩很长的工具历史、调整工具参数并注册执行器。断言 `plugin_name in event_sources`，Mock 收到的上下文与详情一致。发布验收时在同一虚拟环境安装两个实际包，再按 T12 验证三次执行。
- [ ] 运行 `python -m pytest tests/test_plugin_example.py::test_example_registers_public_extensions -q`，确认目标用例因本项行为缺失而失败。
- [ ] 制作可单独 build/install 的样例。默认执行器与样例执行器对同一无害探针给出可辨识结果。文档说明插件按进程用户权限运行、切换生效时机和失败处理。
- [ ] 运行 `python -m pytest tests/test_plugin_example.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: publish a shareable example extension` 并回填实现提交号。

### T15 离线端到端演示

- [ ] 交付 T15 · 实现提交 ________ · 依赖 T05–T07、T13

**文件**　`src/rsg/demo.py`、`src/rsg/cli.py`。测试 `tests/test_demo.py`。

**接口**　产出 run_demo(data_dir: Path) -> Outcome，通过 rsg demo 建立临时工作区、运费实现、原始公开测试和确定性 ScriptedProvider；调用与真实 run 相同的 Session。

- [ ] 在 `test_shipping_demo_uses_normal_runtime` 及相邻用例写下可观察行为。脚本先复现 100 元运费错误，再读取、编辑、复验。断言 `out.verification == 'passed'`、源码包含有效修复，公开测试内容一致。从轨迹选中修复前的失败和修复后的验证；无 API key 也能通过。
- [ ] 运行 `python -m pytest tests/test_demo.py::test_shipping_demo_uses_normal_runtime -q`，确认目标用例因本项行为缺失而失败。
- [ ] 把脚本和小工作区接进公共模型、工具及检查路径，输出运行 ID。连续运行两次各自创建工作区和记录，可从 rsg trace 回看。
- [ ] 在临时目录核对输出的 run ID，回放两次发送快照及工具调用详情。
- [ ] 运行 `python -m pytest tests/test_demo.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: demonstrate a verified repair offline` 并回填实现提交号。

## 阶段四 · 评测、发布与实测

### T16 电路题起始工程与独立评分

- [ ] 交付 T16 · 实现提交 ________ · 依赖 独立题包

**文件**　`benchmarks/circuit/starter/simulator.py`、`benchmarks/circuit/starter/test_public.py`、`benchmarks/circuit/grader.py`、`benchmarks/circuit/README.md`。测试 `tests/test_circuit_grader.py`。

**接口**　实现题目入口 simulate(circuit: dict, traces: list) -> list。circuit 约定 inputs 为输入名列表，gates 为 (输出名, 类型, 输入名列表) 列表，registers 为 (名称, 初值, 下一值信号名) 列表，outputs 为信号名列表。每组 trace 为逐周期输入位列表。评分入口 grade(submission: Path, seed: int) -> dict。

- [ ] 在 `test_circuit_oracle_and_timing` 及相邻用例写下可观察行为。给互接寄存器初值 (1,0)，断言 `outputs == [[(1,0),(0,1),(1,0)]]`（输出每周期为元组）。初始错误实现公开用例失败，参考实现通过。留出用例含乱序门、扇出和多组重置；任一错位时不计加速比。
- [ ] 运行 `python -m pytest tests/test_circuit_grader.py::test_circuit_oracle_and_timing -q`，确认目标用例因本项行为缺失而失败。
- [ ] 先做逐周期 oracle 与公开错误夹具，再做固定种子留出组、正确的朴素基线与计时器。每方预热一次、同机交替五次取中位数；报告两个时间和比值。提速 2 倍只作待校准目标，正式测前固定规模和门槛。只把 starter 拷给 agent。
- [ ] 用假计时钟验证交替顺序、预热次数和中位数；再单独在交付机上做一次校准。
- [ ] 运行 `python -m pytest tests/test_circuit_grader.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: prepare and score the circuit challenge` 并回填实现提交号。

### T17 动效时间轴题起始工程与独立评分

- [ ] 交付 T17 · 实现提交 ________ · 依赖 独立题包，可与 T16 分开开发

**文件**　`benchmarks/timeline/starter/timeline.py`、`benchmarks/timeline/starter/test_public.py`、`benchmarks/timeline/grader.py`、`benchmarks/timeline/README.md`。测试 `tests/test_timeline_grader.py`。

**接口**　题包接口 Timeline.add_layer(name, parent=None)、set_key(name, frame, xy, mode)、sample(name, frame)、undo()、redo()、to_json()、Timeline.from_json(text)；默认 mode=linear，跨帧模式取左端，支持 hold。grade(submission: Path, seed: int) -> dict。

- [ ] 在 `test_timeline_sample_and_roundtrip` 及相邻用例写下可观察行为。父层末帧从 20 改 40，子层偏移 3，断言 `xs == [13,23,13,23]` 对应编辑前、后、撤销、重做。留出评分比对多级父层、定格切换帧、区间端点、乱序取样、撤销后另作编辑、工程往返，绝对误差 `<= 1e-6`。
- [ ] 运行 `python -m pytest tests/test_timeline_grader.py::test_timeline_sample_and_roundtrip -q`，确认目标用例因本项行为缺失而失败。
- [ ] 先给出骨架、合法操作格式、初始工程和公开序列，再制作只读参考与留出用例。报告各组通过数、失败类别及全过标志；用正确参考和已知错误样例分别测评分器的正反路径。
- [ ] 构造只有保存重开会出错的提交，检查评分器能报告该组失败。
- [ ] 运行 `python -m pytest tests/test_timeline_grader.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: prepare and score the timeline challenge` 并回填实现提交号。

### T18 在干净副本中统一评测

- [ ] 交付 T18 · 实现提交 ________ · 依赖 T06、T07、T16、T17

**文件**　`benchmarks/run.py`、`benchmarks/report.py`、`benchmarks/README.md`。测试 `tests/test_bench_runner.py`。

**接口**　产出 python -m benchmarks.run prepare / run / grade 子命令，均接收题名与 --out 目录。prepare 固定种子、夹具版本和预算；run 只将题面与 starter 放入全新答题目录，并用 Session 和宿主公开检查驱动；grade 在独立干净目录只导入题目约定的交付文件。report 收集真实事件和评分结果。

- [ ] 在 `test_grade_uses_clean_original_fixtures` 及相邻用例写下可观察行为。让测试替身修改答题副本中的公开断言，交一份错误实现，断言 `public_passed is False`、`hidden_passed is False`；另测公开通过但留出失败。不同题/重跑使用不同运行目录。报告保留配置、请求与回报模型、工具调用数、时间、退出码、停止原因、用例和性能结果。
- [ ] 运行 `python -m pytest tests/test_bench_runner.py::test_grade_uses_clean_original_fixtures -q`，确认目标用例因本项行为缺失而失败。
- [ ] 先做固定 manifest 和重新组装原始测试，再接离线脚本演练以及独立 grader 子进程。将宿主预先授权的公开检查命令与最终评分材料放在答题工作区外；cmd/超时异常记为相应阶段错误。保存参考成绩、夹具哈希与环境信息，冻结后从 manifest 复测。 prepare/run/grade 的最小调用形式为 python -m benchmarks.run <动作> <circuit|timeline> --out <运行目录>。
- [ ] 在干净目录对参考实现和已知错误实现各执行一次 grade，确认报告和评分输入可复现。
- [ ] 运行 `python -m pytest tests/test_bench_runner.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `feat: run reproducible independent evaluations` 并回填实现提交号。

### T19 Windows wheel 与干净安装

- [ ] 交付 T19 · 实现提交 ________ · 依赖 T08–T15、T18

**文件**　`pyproject.toml`、`.github/workflows/ci.yml`、`README.md`、`docs/plugins.md`。测试 `tests/test_distribution.py`。

**接口**　发布物为 rosegold-harness 的 wheel 及样例插件 wheel，提供 rsg 命令。tests/test_distribution.py 在临时 venv 安装构建产物，在仓库外运行命令；构建工具加到 dev 依赖。

- [ ] 在 `test_installed_wheels_expose_cli_plugin_and_assets` 及相邻用例写下可观察行为。断言干净安装后 `help_code == demo_code == 0`、示例插件可列出、三个执行器事件与 T12 一致，并能读到 HTTP 视图的静态资源。手动 Windows 查看 app 页，点开实时项和已结束的运行。记录实测平台和已知限制。
- [ ] 运行 `python -m pytest tests/test_distribution.py::test_installed_wheels_expose_cli_plugin_and_assets -q`，确认目标用例因本项行为缺失而失败。
- [ ] 补 wheel 包数据、命令入口、第三方依赖及许可证说明。验证 python -m build --wheel 与 python -m build --wheel examples/workspace_plugin，保留现有 unit-test，在 Windows Python 3.11 做安装演练。README 提供建 venv、从 wheel 安装、auth、run、demo、trace 和插件启停的 PowerShell 示例。
- [ ] 在仓库以外的工作目录运行已安装的 rsg，再打开脱敏轨迹，确认 CSS 与 JS 来自 wheel。
- [ ] 运行 `python -m pytest tests/test_distribution.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `build: verify distributable wheels on Windows` 并回填实现提交号。

### T20 记录真实挑战与工程验收

- [ ] 交付 T20 · 实现提交 ________ · 依赖 T09、T18–T19

**文件**　`benchmarks/report.py`、`benchmarks/README.md`、`AGENT_LOG.md`。测试 `tests/test_bench_runner.py`。

**接口**　消费 T18 manifest、报告和日志。报告包含模型角色（rsg 内 / 外层驱动）、请求配置、回报信息、实际运行 ID、公开和留出结果。机器未报告的字段标为“未报告”。

- [ ] 在 `test_report_distinguishes_model_role` 及相邻用例写下可观察行为。构造 rsg 内模型、外层 Astra 驱动内层其他模型、缺少指定入口三种记录。断言 `inner_model != outer_model` 的样例在报告分别列出二者，缺入口时 `astra_score is None`；失败与未运行状态可区分。
- [ ] 运行 `python -m pytest tests/test_bench_runner.py::test_report_distinguishes_model_role -q`，确认目标用例因本项行为缺失而失败。
- [ ] 先测试归因规则，再用安装版在两个独立工作区各跑真实挑战，按事先冻结的预算和材料生成成绩。Astra 使用 6.2、极高前核对入口并记录角色；无法验证时保存实际可核验的运行和缺项。AGENT_LOG 记录证据路径，发布摘要只含脱敏数据。
- [ ] 填写两题逐题运行记录，核对公开检查、留出成绩及未运行原因可逐项追溯。
- [ ] 运行 `python -m pytest tests/test_bench_runner.py -q`，本文件全部通过；再运行 `python -m pytest -q` 检查既有行为。
- [ ] 仅暂存本项文件，提交 `docs: record first-version acceptance evidence` 并回填实现提交号。

## 自检与交接

| 规约章节 | 对应证据 |
|---|---|
| §1–§3 产品、模型与模块 | T01、T03–T09 的真实命令入口和可注入边界 |
| §4 对话、排队、失败、停止 | T05–T07；同一操作可追到 T02 的运行记录 |
| §4.1 轨迹 | T02、T09、T11、T13；最终请求、原始工具结果与送回结果分别核对 |
| §4.2 插件自由度 | T10–T12、T14；独立包安装及执行器启停由 T19 重做 |
| §5 信任边界 | T02–T04、T08–T13 的失败用例与本机只读视图 |
| §6 离线与真实测评 | T06、T15–T18、T20；隐藏成绩与工程验收单列 |
| §7–§8 分发、范围 | T19 的干净 Windows 安装；第一版交付范围以已确认的规约为准 |

进入实施前审阅本计划。正式实施完成时从干净安装验证第 4 节两个核心场景，再汇总真实检查结果；阅读源码和书写计划不能替代这些执行证据。
