# 一次 `rsg run` 如何开始、工作和结束

2026-12-02 · 第一阶段设计调研 · 以一次非交互式编码任务为范围

第一版要回答三个用户能观察到的问题：谁接了任务，现在在做什么，最后凭什么说完成。以下前四节追踪上游实现，第五节是给 Rosegold 的设计建议。源码链接固定到本次阅读的提交。本文依据静态源码与官方协议，文末终端记录为示意。

## 1. Codex 如何给一次任务划定边界

`codex exec` 用解析后的模型、provider、工作区和权限配置创建线程，再向该线程提交 `turn/start`。一次用户任务可以包含多次模型请求。核心 `run_turn` 收到工具请求时调度执行，工具输出携带原调用 ID 进入历史，供下一次模型请求使用。模型只给最终文本时，这个 turn 通常可以结束；已排队的输入或停止钩子仍可让它继续。[线程参数](https://github.com/openai/codex/blob/fcff6f6317b59220fa4a928b10c8f75cc706960d/codex-rs/exec/src/lib.rs#L1637-L1662) · [提交任务](https://github.com/openai/codex/blob/fcff6f6317b59220fa4a928b10c8f75cc706960d/codex-rs/exec/src/lib.rs#L1362-L1399) · [主循环](https://github.com/openai/codex/blob/fcff6f6317b59220fa4a928b10c8f75cc706960d/codex-rs/core/src/session/turn.rs#L213-L230) · [调用与结果配对](https://github.com/openai/codex/blob/fcff6f6317b59220fa4a928b10c8f75cc706960d/codex-rs/core/src/tools/registry.rs#L325-L346) · [停止钩子](https://github.com/openai/codex/blob/fcff6f6317b59220fa4a928b10c8f75cc706960d/codex-rs/core/src/session/turn.rs#L872-L914)

CLI 对完成、失败和中断分别处理。Ctrl-C 会请求中断；主任务的不可重试错误、失败或中断会影响 CLI 退出码。一次命令返回非零时，模型可以读到错误、修正文件、再运行命令。因此 `rsg` 应保存每次工具调用的退出码，同时单独保存整次任务的结束原因。[终止事件](https://github.com/openai/codex/blob/fcff6f6317b59220fa4a928b10c8f75cc706960d/codex-rs/exec/src/event_processor_with_jsonl_output.rs#L517-L569) · [中断与进程退出](https://github.com/openai/codex/blob/fcff6f6317b59220fa4a928b10c8f75cc706960d/codex-rs/exec/src/lib.rs#L1491-L1605)

## 2. Claude Code 如何让外部程序看见工作状态

Anthropic 的 Python Agent SDK 启动 Claude Code 子进程，先开始读取并初始化协议，再将用户消息通过标准输入发出，同时持续解析事件。若工具权限需由宿主决定，SDK 会处理允许或拒绝的控制请求。官方文档描述了 CLI 内部行为：模型可以同时返回文字和工具调用，工具结果回来后再次推理，结束时给出结果消息。该版本完整的 CLI 主循环没有出现在核查的官方仓库树中；这里对进程边界的说明来自 SDK 源码，对内部执行顺序的说明来自官方文档。[CLI 仓库树](https://github.com/anthropics/claude-code/tree/cd0d917542f2e5047352fc0bd7a1a488605d039a) · [子进程管道](https://github.com/anthropics/claude-agent-sdk-python/blob/c34ea6b06cd1bf820371297b8e82836fca0faa60/src/claude_agent_sdk/_internal/transport/subprocess_cli.py#L826-L842) · [初始化与发送](https://github.com/anthropics/claude-agent-sdk-python/blob/c34ea6b06cd1bf820371297b8e82836fca0faa60/src/claude_agent_sdk/_internal/client.py#L174-L211) · [权限回调](https://github.com/anthropics/claude-agent-sdk-python/blob/c34ea6b06cd1bf820371297b8e82836fca0faa60/src/claude_agent_sdk/_internal/query.py#L640-L689) · [官方循环说明](https://code.claude.com/docs/en/agent-sdk/agent-loop#the-loop-at-a-glance)

SDK 从助手消息解析该条消息报告的 `model`。最终的 `ResultMessage` 有会话 ID、是否出错、轮数及可选的模型用量和停止原因。一次模型响应可能以一次工具请求结束，整轮执行仍会继续。若将来接入外部 harness，可以先显示请求参数，再用实际收到的事件更新模型及进度；连接中断却没收到终态时，保留最后一个已知事件。[助手消息解析](https://github.com/anthropics/claude-agent-sdk-python/blob/c34ea6b06cd1bf820371297b8e82836fca0faa60/src/claude_agent_sdk/_internal/message_parser.py#L208-L221) · [最终结果解析](https://github.com/anthropics/claude-agent-sdk-python/blob/c34ea6b06cd1bf820371297b8e82836fca0faa60/src/claude_agent_sdk/_internal/message_parser.py#L310-L340) · [直接终止子进程](https://code.claude.com/docs/en/headless#stop-a-run-with-sigterm)

## 3. Pi 如何用一个小循环处理可恢复的失败

Pi 的 CLI 把所选模型、推理强度和工具配置传给会话工厂。核心 `runLoop` 读取模型输出里的工具调用，执行后把结果写回当前上下文，再决定是否继续。工具不存在、参数校验失败或工具抛异常，都可以转成结构化的错误结果。另一个值得借用的细节：如果模型输出因长度上限被截断，该次响应中可能不完整的调用不会执行。[会话构造](https://github.com/earendil-works/pi/blob/cf8c2dc0fd0e23303cdd435ab603a97f6edf2daf/packages/coding-agent/src/main.ts#L924-L961) · [执行与回填](https://github.com/earendil-works/pi/blob/cf8c2dc0fd0e23303cdd435ab603a97f6edf2daf/packages/agent/src/agent-loop.ts#L250-L329) · [工具错误处理](https://github.com/earendil-works/pi/blob/cf8c2dc0fd0e23303cdd435ab603a97f6edf2daf/packages/agent/src/agent-loop.ts#L810-L856)

Pi 的单次输出模式与长连接 RPC 有不同的结束语义。在所读版本中，单次 JSON 模式可能在助手报告错误时仍返回进程码 0。RPC 模式接受 prompt 后可以先发确认；对已启动的任务，应等 `agent_settled`，因为底层 `agent_end` 之后还可能有重试、上下文压缩或待处理输入。未来做枢纽时，外部适配器要解释对应协议的终态。[单次输出与退出码](https://github.com/earendil-works/pi/blob/cf8c2dc0fd0e23303cdd435ab603a97f6edf2daf/packages/coding-agent/src/modes/print-mode.ts#L127-L179) · [RPC 协议](https://github.com/earendil-works/pi/blob/cf8c2dc0fd0e23303cdd435ab603a97f6edf2daf/packages/coding-agent/docs/rpc.md#L50-L95)

## 4. DeepSeek Harness 如何收尾，以及模型字段从哪里来

这里研究的是 DeepSeek 的开源 harness `dsh`。`dsh --profile headless` 接受任务参数或标准输入，支持逐行 JSON 输出。runner 等组件就绪、读取模型配置并创建或接续会话，先订阅事件，再投递任务。核心循环逐步选择模型与工具；工具批次执行后可继续，取消和错误会生成带原因的 `turn/end`。[命令入口](https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/bundle/headless/src/startup.ts#L53-L71) · [创建会话](https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/bundle/headless/src/index.ts#L294-L368) · [循环与异常收尾](https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/agent-loop/src/agent.ts#L314-L409) · [工具分支](https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/agent-loop/src/agent.ts#L563-L584)

runner 等 agent 空闲，并确认可能唤醒它的子任务已结算、会话序号稳定，才刷新日志、输出最终结果；仅 `completed` 对应退出码 0。JSON 输出用 `callId` 将工具调用和结果配对。特别值得注意的是，这一版写入助手消息的 `source.model` 取自 `request.model`。因此，对接 harness 时，单凭字段名 `model` 无法判断它是请求值，还是服务响应回报的值。[等待、刷新与退出](https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/bundle/headless/src/index.ts#L379-L434) · [工具事件与终态](https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/bundle/headless/src/json-stream.ts#L290-L329) · [模型字段赋值](https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/agent-loop/src/agent.ts#L547-L563)

## 5. 给第一版 rsg 的建议

拟采用一个可观测的对话循环。每当收到用户输入或工具结果，模型都可以给出答复、提出澄清问题或请求工具。宿主提供上下文、执行获准的操作、记录结果和处理取消。用户可以先讨论，等想法明确后在同一会话里要求动手。终端和未来的外部调用方读取同一组运行事件。

| 用户的请求 | 一条可行路径 | 此时可以交付什么 |
|---|---|---|
| “什么是同步电路？” | 直接解释；若追问某个项目中的实现，再按需读文件。 | 一个带例子的解释。 |
| “从零写一个电路仿真器。” | 根据约定的接口创建实现，构造小电路运行样例。 | 代码、运行方式、实测的样例结果。 |
| “修复已有仿真器的寄存器交换错误。” | 查找实现、复现错误、修改并复验；已有报错足以定位时也可先读实现。 | 改动与复验结果。 |
| “给我建一个排队模型。” | 若建模目的会影响选择，可以先问用户想估算等待时间还是安排人员。围绕目的确定输入、假设和关系，再决定是否需要数据或程序。 | 用户可能只需要假设与推导，也可能需要可运行模型及拟合误差。 |

这四行是同一内核产生的行为示例。工具和回复可以交替任意次，执行受权限、取消信号和预算约束。交互模式允许等待用户；一次性非交互调用遇到必需输入时返回问题及“需要输入”。模型说了什么、工具实际做了什么、产物满足哪些验收条件分别记录。公开验证命令由带有该要求的任务提供。

以电路仿真题为例，下面是一条可能的终端记录。模型可以自行决定读哪些文件、先跑哪项测试。

```text
接单   请求模型 6.2 Astra · 极高    服务回报模型 未报告
检查   寄存器交换测试失败    期望 (0, 1)，实际 (0, 0)
读取   simulator.py
修改   simulator.py
验证   宿主运行题目指定的公开测试    退出码 0
结束   公开验证通过    修改 1 个文件    留出成绩待评
```

Mock 模型可以覆盖三条不同路径：普通提问直接回答，断言工具调用数为零；建模目标有歧义，先提出问题，收到回答后沿用原上下文；带强制公开检查的挑战题在错误修改后尝试交卷，检查失败则继续或报告预算耗尽。这样能同时检验任务自由度与验收可信度。
