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
