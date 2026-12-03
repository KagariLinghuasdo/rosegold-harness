# 规约冷启动验证记录（`SPEC_PROCESS.md`）

> **目的**：使用与主开发智能体**不同类型**的第二个智能体，在**全新空会话（无历史上下文、无 memory、无口头补充）**下仅凭 `SPEC.md` + `PLAN.md` 自主推进 1–2 个 task，暴露隐性假设与规约缺陷。

## 1. 验证环境信息

- **主智能体（编写 SPEC / PLAN）**：OpenAI Codex（+ Superpowers `brainstorming` / `writing-plans`）
- **冷启动验证智能体（不同类型）**：Antigravity（Gemini 4 Neon），全新空白会话，未导入任何先前会话历史或 memory，仅提供 `SPEC.md`、`PLAN.md` 与空骨架目录结构，无额外口头解释
- **验证日期**：2026-12-03
- **选取的测试 Task**：`T01`（Mock 模型与请求边界）、`T02`（运行事件落盘与脱敏）、`T03`（工作区文件工具）

## 2. 二号智能体停滞与提问记录

二号智能体严格遵循“遇不确定之处立即暂停、严禁猜测”纪律，在通读 `SPEC.md` 与 `PLAN.md` 后于编写实现代码前暂停，共提出 **7 项阻塞点**（高阻塞 4 项、中阻塞 2 项、低阻塞 1 项），全部已逐项修订落盘：

| 序号 | 阻塞级别与 Task | 停滞位置 / 提问核心内容 | 暴露的 SPEC / PLAN 缺陷 | 修订落点 |
| :--- | :--- | :--- | :--- | :--- |
| 1 | 高阻塞 · T01 | `ScriptedProvider.prepare` 返回 dict 的确切键名、`effort=None` 是否省略键、空 `tools` 是否保留 `"tools": []`、`effort` 是否有默认值 | T01 仅描述将工具定义放入 `tools`，T09 的映射表又声明仅用于 DeepSeek，通用/Mock 请求体序列化契约未锁死 | `SPEC.md` §2、`PLAN.md` T01：固定包含 `model`/`messages`/`tools`（空列表保留 `"tools": []`），`effort` 默认 `None` 且为 `None` 时省略该键 |
| 2 | 高阻塞 · T01 | 脚本耗尽异常类型（自定义 vs 标准异常）、`replies` 入参契约（仅 `Reply` 还是含异常/可调用）、`Reply` 字段默认值与 `frozen=True`、`read_roundtrip.json` 顶层键 | “明确异常”未指定类型，T09r 提到脚本异常重试与 T01 的职责边界未划清，`read_roundtrip.json` 是否含 `finish_reason` 存在歧义 | `PLAN.md` T01：耗尽抛标准 `RuntimeError`；T01 的 `replies` 仅接收 `Reply`（T09r 另用测试替身）；`reported_model`/`usage` 默认 `None`，`frozen=True` 可选；夹具严格保留 3 个顶层键 |
| 3 | 高阻塞 · T03 | `list` / `search` 精确输出文本格式与空结果、`list` 是否含点开头项与越界链接、`search` 大小写/排序/非文本判定（含 NUL）、Windows 路径分隔符（`/` vs `\`）与换行符保留（`newline=""`） | T03 仅用自然语言描述返回可读文本，未锁死精确格式和 Windows 交付平台下的路径/换行规范，容易导致不同实现测试互不兼容 | `SPEC.md` §4、`PLAN.md` T03：`list` 含点开头项、目录加 `/`、按名称排序；`search` 区分大小写、输出 `相对路径:行号:原行文本`、跳过非 UTF-8 与含 NUL 文件；空目录/零匹配返回空串；全平台统一 `/` 且保留原始换行 |
| 4 | 高阻塞 · T02 | `time` 格式（ISO-8601 UTC vs Unix 时间戳）、`seq` 起始值与事件 `id`/`run_id` UUID 格式、非法 `run_id` 与缺失文件异常类型、末尾半行与已换行坏行的判定边界及异常行号 | T02 未写明时间与 ID 序列化标准，对“末尾半行 vs 内部坏行”的界定缺少字节级判定规则，也未约定异常类型 | `SPEC.md` §4.1、`PLAN.md` T02：`seq` 从 1 起始（配合 `after=0`），`time` 为 6 位小数 UTC ISO-8601（`Z` 结尾），`run_id`/事件 `id` 用标准带连字符 `uuid4()`；非法 ID 抛 `ValueError`，缺文件抛 `FileNotFoundError`；以字节 `\n` 判提交边界，已结束坏行抛含 1-based 物理行号的 `ValueError` |
| 5 | 中阻塞 · T03 | `create` 缺失父目录是否自动补建、`edit` 遇到区内符号链接与新旧文本相同时的写入/回调行为、`list` 传入普通文件、错误一律转 `ToolResult(is_error=True)`、`definitions()` 归属及 Schema 细节 | 边界行为与 `definitions()` 入口位置（实例方法 vs 模块函数）及 JSON Schema 细节（`required`/`default`/`minLength`）未明确 | `SPEC.md` §4、`PLAN.md` T03：`create` 校核工作区内祖先与链接后补建父目录；`edit` 跟随区内链接保留链接，同文本替换成功且零写入零回调；错误统一转 `ToolResult`；明确 `WorkspaceTools(root).definitions()` 与各项 Schema 约束 |
| 6 | 中阻塞 · T02 | `paths.data_dir()` 相对路径的“按启动目录解析一次”语义（动态读环境变量 vs 缓存）及全空白值处理、`Trace` 的 `secrets` 默认值、自动建目录与文件句柄生命周期 | “解析一次”存在缓存歧义（会影响测试动态切换环境变量），未写明句柄持续持有还是逐次开关以及与 T13a `.lock` 的生命周期关系 | `PLAN.md` T02：启动前捕获初始 cwd，每次动态读取环境变量（缺失/空/全空白回退平台默认）；`secrets` 默认 `()`、自动建目录、持有写句柄并支持 `with Trace(...)` 与幂等 `close()`（不生成 `run.end`，与 T13a 锁共享生命周期） |
| 7 | 低阻塞 · T03 | Windows 非管理员进程是否允许 `os.symlink`；若无权限应失败还是改用目录联接（Junction） | 文档选定 Windows 为首交付平台，但未预设普通权限下 `os.symlink` 失败的测试方案 | `PLAN.md` T03 + 本机实测探测（确认普通进程 `os.symlink` 返回 `WinError 1314`、Junction 可用）：Windows 用 Junction 测目录越界，文件符号链接仅在缺权限时跳过并在支持链接的环境运行 |

## 3. 理解偏差分析

- **是否出现与原意不一致的解读**：**无错误实现偏差**。二号智能体完全遵守了冷启动指令，在遇到上述 7 处未明文写死的契约与边界时全部主动暂停并列举候选解读向负责人确认，没有擅自按猜测写代码。暴露出的 7 项问题均属于 `SPEC.md` / `PLAN.md` 初稿中的**隐性假设与精确格式遗漏**（特别是精确文本输出格式、异常类型、字节级崩溃边界和 Windows 平台权限前提），而非二号智能体误读文档。
- **产出与预期的差距评估**：**无差距（达到预期目标）**。本轮冷启动的核心目标是在动笔写代码前检验 `T01`–`T03` 底层契约的无歧义性；二号智能体一次性精准定位了 7 类高价值阻塞点，负责人与主智能体 Codex 据此完成全面修订并做了 Windows 环境实测验证，使三项基础任务达到无歧义可直接按 TDD 实施的标准。

## 4. SPEC / PLAN 修订记录（修订前后关键 diff）

### 2026-12-03 · T01、T02、T03 反馈修订

本次反馈集中在三个可观察结果：Mock 实际收到什么，崩溃后能读回哪些事件，以及文件工具返回了什么、是否真的写过盘。T09r 的异常重试用例另用测试替身。

以下节选自 `git diff SPEC.md PLAN.md`。为隔离此前未提交的评审改动，比较基线取本轮修改前两份文件的工作区快照（临时 Git 索引），按零行上下文保留选中差异块的原始行号。仓库暂存区未参与变更。

**规约中的用户可见行为**

```diff
diff --git a/SPEC.md b/SPEC.md
index e811bf5..e2d4282 100644
--- a/SPEC.md
+++ b/SPEC.md
@@ -17 +17 @@
-- 确定性测试替身：Mock / Stub LLM
+- 离线 Mock 按脚本顺序返回回复。每次发送时它保存一份独立的实收请求快照，空工具集也可核对；脚本耗尽时报告明确错误。真实 provider 按各自协议序列化，轨迹以该次实际发送的请求体为准。
@@ -52,0 +53,4 @@
+**工作区文件工具。** `list` 逐行列出直接子项（含点开头的名称），目录名带 `/`。`search` 按区分大小写的字面文本返回 `相对路径:行号:原行文本`，先按路径、再按行号排序。空目录和零匹配均成功返回空串。工具输出和改动清单中的路径在各平台统一使用 `/`。
+
+`read/create/edit` 使用 UTF-8 并保留换行。`create` 可以在工作区内补建父目录。`edit` 跟随区内链接修改真实目标并保留链接；唯一匹配且替换内容相同时返回成功，文件和改动清单均保持原状。直接请求越界路径返回可读错误，遍历时跳过越界链接。
+
@@ -62,0 +67,2 @@
+每个运行的事件序号从 1 开始，游标 `after=0` 可读到首条记录。事件时间为 UTC，`run_id` 和事件 `id` 各自使用带连字符的 UUID。写入端逐行刷新，以换行符提交一条 JSONL 事件。回看时忽略末尾尚无换行符的片段；已结束的行损坏时报告行号。关闭轨迹释放资源，运行结局由会话记录。
+
```

**计划中的接口和验收用例**

```diff
diff --git a/PLAN.md b/PLAN.md
index e1bb184..8f0bc5a 100644
--- a/PLAN.md
+++ b/PLAN.md
@@ -52 +52 @@
-**接口**　产出 Reply(message: dict, finish_reason: str, reported_model: str | None, usage: dict | None)；Provider.prepare(messages: list[dict], tools: list[dict], model: str, effort: str | None) -> dict 和异步 Provider.send(body: dict) -> Reply。ScriptedProvider(replies) 实现两者并公开 received。 `contracts.py` 在本项一次定义 `Reply`、`ToolCall(id: str, name: str, args: dict)`、`ToolResult(content: str, is_error: bool, exit_code: int | None = None)`。T03 起直接导入。服务未报告的字段取 `None`。
+**接口**　`Provider.prepare(messages: list[dict], tools: list[dict], model: str, effort: str | None = None) -> dict` 组装请求，异步 `Provider.send(body: dict) -> Reply` 发送一次。`contracts.py` 定义 `Reply(message: dict, finish_reason: str, reported_model: str | None = None, usage: dict | None = None)`、`ToolCall(id: str, name: str, args: dict)`、`ToolResult(content: str, is_error: bool, exit_code: int | None = None)`。普通 dataclass 即可，验收关注字段和快照行为，`frozen=True` 可选。
@@ -94 +98,3 @@
-**接口**　产出 Trace(directory: Path, secrets: tuple[str, ...])、Trace.run_id、Trace.emit(kind: str, data: dict, *, parent: str | None = None) -> str 和 read_events(directory: Path, run_id: str) -> list[dict]。
+**接口**　`Trace(directory: Path, secrets: tuple[str, ...] = ())` 自动创建所需目录并持有本次运行的写句柄。`emit(kind: str, data: dict, *, parent: str | None = None) -> str` 追加一行并立即 `flush`，返回事件 ID。支持 `with Trace(...)` 和幂等 `close()`；关闭只释放资源，不生成 `run.end`。T13a 的独立 `.lock` 与写句柄共享运行生命周期。
+
+`Trace.run_id` 和每条事件的 `id` 各自取 `str(uuid4())`。`read_events(directory: Path, run_id: str) -> list[dict]` 先验证带连字符的标准 UUID，再构造路径。含路径片段、非 UUID 或无连字符的 32 位串抛 `ValueError`；合法 ID 对应文件缺失抛 `FileNotFoundError`，已有空文件返回 `[]`。
@@ -117,2 +123,2 @@
-- [ ] 每运行一个 UUID 命名的 JSONL 文件，完整行立即 flush。读端只忽略末尾半行，内部坏行报告位置。对路径只接受合法运行 ID，分离两次并行运行的数据。 按上表写入两次尝试和一个嵌套工具调用的样例，从叶节点能追到所属请求和回合。
-- [ ] 用临时环境分别验证显式覆盖和平台默认目录，从另一工作区可按同一运行 ID 回读。将新写入的 JSONL 保存在临时目录，逐行解析并查找合成的敏感值；磁盘原文同样应通过脱敏断言。
+- [ ] 以字节 `\n` 判定提交边界。末尾无 `\n` 的片段无条件忽略（即使可解析为 JSON，或停在多字节字符中间）。每条已结束的行必须是 UTF-8 JSON 事件对象，含表中公共字段。空行、非法 UTF-8、坏 JSON、非对象或缺公共字段均抛 `ValueError`，消息含从 1 起算的物理行号。用同一坏行分别放在中间和已换行的末尾，验证两者都报错；再用事件表核对嵌套调用与两次模型尝试的关联。
+- [ ] 用临时环境验证显式、全空白和平台默认值；启动后更换 cwd，相对覆盖仍以启动目录为基准，再切换环境变量应立即生效。两个不同启动目录的进程用同一绝对覆盖值回读同一运行。检查句柄关闭前可读到刚刷新的首行（`seq=1`），重复关闭不多写事件。将新写入的 JSONL 保存在临时目录，逐行解析并查找合成的敏感值；磁盘原文同样应通过脱敏断言。
@@ -137,2 +143,6 @@
-| `create` | `path`、`content` | 无 | 排他创建，成功返回工作区相对路径；已存在则保留原文 |
-| `edit` | `path`、`old_text`、`new_text` | 无 | `old_text` 非空且恰好出现一次时原子替换，成功返回工作区相对路径 |
+| `create` | `path`、`content` | 无 | 确认已有祖先和链接目标在工作区内后补建缺失的父目录，再排他创建。目标已存在时返回错误并保留原文 |
+| `edit` | `path`、`old_text`、`new_text` | 无 | `old_text` 非空且唯一匹配时，跟随区内文件链接并原子替换真实目标，链接保留。新旧文本相同则成功返回目标相对路径，零写入、零回调 |
+
+`list/search` 以 `\n` 拼接各项，无末尾换行；空目录、零匹配均返回 `ToolResult(content="", is_error=False)`。`read/create/edit` 使用严格 UTF-8 并保留原始或传入的换行（文本 I/O 可使用 `newline=""`）。例如 CRLF 文件以 CRLF 的 `old_text` 精确匹配。成功的 `create/edit` 返回真实目标的工作区相对路径；所有工具输出的路径、`on_write` 和 `changed_files` 均用 `/`，如 `sub/file.txt`。
+
+`execute` 将未知工具、非字典参数、缺字段、额外字段、类型或取值错误、直接请求越界、文件系统与编解码错误转成 `ToolResult(content=可读原因, is_error=True, exit_code=None)`。错误测试断言原因和关键上下文。`search` 对非文本候选采用上表的跳过语义。
@@ -143 +153,2 @@
-- [ ] 分切片实现 list/search/read、create、edit。每个工具的 JSON 定义注明必填参数；create 用排他创建；edit 检查唯一旧文本并原子替换。对已存在项和新建目标的父目录解析真实位置。内置 `create/edit` 成功落盘后、返回前同步调用 `on_write(relative_path: str)`（若提供）；读、拒绝、冲突或失败时回调次数为零。用临时文件和收集列表验证。
+- [ ] 分切片实现 list/search/read、create、edit。每个工具的 JSON 定义注明必填参数；create 用排他创建；edit 检查唯一旧文本并原子替换。对已存在项和新建目标的父目录解析真实位置。内置 `create/edit` 实际成功写入后、返回前同步调用 `on_write(relative_path: str)`（若提供）；读、拒绝、冲突或失败时回调次数为零。用临时文件和收集列表验证。
+- [ ] 用混合 LF/CRLF、点开头项、含 NUL 文件及空搜索结果核对精确输出。用缺失的父目录和无变化替换验证回调路径及次数。Windows 上以临时目录联接（Junction）覆盖越界读写；文件符号链接可用时，另测编辑保留链接且只登记真实目标。仅在创建符号链接确实缺少权限时跳过该特定用例，并在支持链接的环境运行它。
```

Windows 环境探测（2026-12-03）：在本机非管理员进程中，文件、目录两类 `os.symlink` 均返回 `WinError 1314`，目录联接（Junction）创建和访问成功。T03 因此分别规定目录越界与文件符号链接验收。这项探测只记录环境能力；T01–T03 的产品行为仍待实施验证。
