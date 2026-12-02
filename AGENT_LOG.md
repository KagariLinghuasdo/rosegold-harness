# Agent 协作与工程日志（`AGENT_LOG.md`）

> 按时间顺序记录关键节点。每条包含：时间戳与阶段/Task 编号、使用的工具或 Superpowers 技能、关键 prompt / context 配置、关键输出或 commit hash、人工干预（改了什么、为什么）、学到的教训。

---

## 2026-12-01 — Phase 0：仓库初始化（无实现代码）

- **Task / 阶段**：Phase 0 — 初始化正规 Python 仓库骨架（`rosegold-harness` / `rsg`）
- **使用的智能体与技能**：Antigravity（前期概念梳理与仓库脚手架搭建，尚未启动 Superpowers 编码流程）
- **关键配置与约束**：
  - 严格遵守“在 `SPEC.md`、`PLAN.md` 与冷启动验证完成前禁止编写实现代码”的红线，仅初始化工程基础设施、安全 `.gitignore`、CI 配置与文档模板。
  - 确定命名：GitHub 仓库 `rosegold-harness`，Python 包与 CLI 命令 `rsg`（灵感来自匠魂《Tinkers' Construct》玫瑰金的“额外强化槽”特性）。
- **产出与 Commit Hash**：初始骨架文件（待本地完成首个 commit 后填入 commit hash：`TBD`）
- **人工决策**：自主选定 A 类 Coding Agent Harness、Python 技术栈、DeepSeek API 后端与 `rosegold-harness` / `rsg` 命名方案。
- **阶段教训 / 备忘**：先把 `.gitignore`（排除 `.env` 与密钥）和 `unit-test` CI 跑通，再进入 Phase 1 `brainstorming`，可避免后期补流程与密钥误提交风险。

## 2026-12-02 — Phase 1 选定执行方式与挑战题草案

- 用户将第一版范围定为单 agent 独立完成编码任务，跨 harness 分派放到第二版。用户选择由模型按工具结果决定下一步的方案 B，并指定用 6.2 Astra、极高推理强度做挑战测试。
- Codex 使用 Superpowers 的 `brainstorming` 流程，查阅 AI 十项全能官网与官方题面，提出同步电路仿真器、动效时间轴两道课设改编题，在 `SPEC.md` 记录交付物、公开样例和留出验收规则。运费边界示例留作离线冒烟演示。
- 当前产出为选题与规约草案。电路性能目标仍待校准，正式模型入口和挑战成绩待验证。
- 用户结合 DeepSeek Harness 的截图明确了“自由度”的含义：能沿时间轴查看每次工具调用、检查每次 LLM 调用的实际提示，并能自由编写和分享插件。`SPEC.md` 第 4.1、4.2 节记录了这两项目标及拟议的验收示例。
- 用户确认插件可在启用时替换核心工具执行器，停用后新运行恢复默认执行器。Codex 整理首版设计稿，由无会话历史的审阅者单读规约。根据反馈，补充了测评材料由谁制作、Astra 接入范围、工程验收和模型成绩的区别，以及用户在工具运行期间补充指令的处理提案。当前待项目负责人审阅；课程要求的跨智能体冷启动验证在规约和计划确认后另行记录。

## 2026-12-02 — Phase 1 规约确认与实施计划

- 项目负责人确认第一版规约（`a12832c`），要求进入 Superpowers `writing-plans`。冷启动由项目负责人交给 Antigravity。
- 以已确认的规约、现有 Python 骨架和 CI 为输入，在根目录 `PLAN.md` 拆分 T01–T20，列明文件、接口、TDD 步骤、依赖和验收证据。Windows 上的仓库基线为 `python -m pytest -q`，结果 1 passed。
- 对计划逐项核对工具调用与请求配对、参数改写后的授权、插件失败后的副作用、轨迹中断、用户排队与取消，以及工程验收和挑战成绩的区分。当前交付为计划，正式实施任务尚待执行。
