# Rosegold Harness (`rsg`) — 设计规约（SPEC）

> **状态**：待编写（Phase 1：由主编码智能体通过 Superpowers `brainstorming` 技能共同设计并逐块签字确认；完成冷启动验证前禁止编写实现代码）。

## 1. 问题定义与目标（为什么有人使用）

- TBD

## 2. 技术栈与 LLM 供应商选型理由

- 语言：Python 3.11+（理由：TBD）
- 默认 LLM 供应商：DeepSeek（OpenAI 兼容接口）（理由：TBD）
- 确定性测试替身：Mock / Stub LLM

## 3. 系统架构与核心模块划分（≥ 3 个职责清晰模块）

- `rsg.auth`：凭据安全管理
- `rsg.llm`：LLM Provider 抽象与 Mock LLM
- `rsg.tools`：工具注册表与工作区护栏
- `rsg.core`：Harness 最小闭环内核与 Rosegold 强化槽（Upgrade Slots / Hooks）
- `rsg.cli`：命令行入口与机制演示

## 4. 主角维度深入设计（按 A 类项目文档要求细化）

- TBD

## 5. 凭据安全与威胁模型（必写）

- **资产**：LLM API Key、用户工作区文件
- **威胁面与对策**：硬编码、Git 历史泄露、终端 history、日志回显、路径逃逸、危险命令执行
- **安全边界**：本系统明确不防范哪些场景

## 6. 测试策略与验证标准

- TDD（红–绿–重构）执行纪律
- Mock / Stub LLM 确定性单元测试覆盖范围
- 离线机制演示方案

## 7. 分发方案

- 目标形态（容器镜像 / 原生二进制 / 包管理器）与目标平台限制

## 8. 非目标（Non-Goals）

- 明确本项目**不做**的内容，防止范围蔓延
