# Rosegold Harness (`rsg`)

> *Spec-Driven, Subagent-Built, Human-Owned.*

## 1. 项目简介

**Rosegold Harness**（Python 包与 CLI 命令：`rsg`）是一个面向 AI4SE 课程期末项目的轻量级、可扩展 Python **Coding Agent Harness**。

命名灵感来自 Minecraft 模组《匠魂（Tinkers' Construct）》中的经典材料 **玫瑰金（Rose Gold）**——本体精炼、可塑性极高，以丰富的**额外强化槽（Upgrade Slots）**著称。本项目遵循同样哲学：保持核心调度循环最小且可确定性测试，通过可插拔的扩展槽位承载上下文治理、工具护栏、断点恢复或验证闭环等核心机制。

> 当前状态：**Phase 0 — 仓库初始化完成**（严格遵守课程规范，在 `SPEC.md`、`PLAN.md` 与冷启动验证完成前不编写任何实现代码）。

## 2. 安装

前提条件：Python 3.11+。

```bash
# 克隆仓库
git clone https://github.com/<your-username>/rosegold-harness.git
cd rosegold-harness

# 推荐使用 uv 创建虚拟环境并安装开发依赖
uv venv
# Windows (PowerShell): .venv\Scripts\Activate.ps1
# macOS / Linux:        source .venv/bin/activate
uv pip install -e ".[dev]"
```

或使用标准 `pip`：

```bash
python -m venv .venv
pip install -e ".[dev]"
```

## 3. 运行

### 运行测试（一键命令）

```bash
make test
# 或在未安装 make 的 Windows 环境直接执行：
python -m pytest
```

### 运行程序（Phase 3 实现完成后补全）

- `rsg auth set` / `rsg auth status` / `rsg auth clear`：安全录入、查看（脱敏）与清除 API Key
- `rsg run ...`：启动编码智能体任务
- `rsg demo ...`：使用 Mock LLM 运行离线确定性机制演示

## 4. 分发命令与已知限制

> 本节将在 Phase 4 完成打包分发后补全具体命令（容器镜像 / 二进制 / 包管理器三选一或多种）。

- **获取方式**：TBD
- **运行命令**：TBD
- **目标机器 Key 安全配置方式**：优先通过 `rsg auth set` 写入操作系统钥匙串（Windows Credential Manager / macOS Keychain / Linux Secret Service）；详情见下方安全边界说明。
- **已知限制（平台 / 架构 / 依赖前提）**：TBD

## 5. 目录结构

```text
rosegold-harness/
├── .github/workflows/ci.yml   # GitHub Actions 持续集成（含 unit-test job）
├── .env.example               # 环境变量模板（仅作降级说明，严禁提交真实 .env）
├── .gitignore                 # 屏蔽虚拟环境、缓存与一切凭据文件
├── LICENSE                    # MIT 许可证
├── Makefile                   # 统一测试与代码检查命令
├── pyproject.toml             # Python 项目与依赖配置（分布名 rosegold-harness，包名 rsg）
├── README.md                  # 项目说明文档
├── SPEC.md                    # 设计规约（由 Superpowers brainstorming 产出）
├── PLAN.md                    # 实施计划（由 writing-plans 产出并持续附 commit hash）
├── SPEC_PROCESS.md            # 跨智能体冷启动验证与修订 diff 记录
├── AGENT_LOG.md               # 智能体协作与人工干预时间线日志
├── REFLECTION.md              # 期末个人反思报告（1500–2500 字，手写）
├── src/
│   └── rsg/                   # 核心源码包（按 SPEC 拆分模块，冷启动前为空骨架）
└── tests/                     # 确定性单元测试（含 Mock LLM 测试）
```

## 6. 安全边界与凭据说明

- **绝不硬编码 / 绝不入库**：任何真实 API Key 不得写入源码、测试夹具、日志、终端 history 或 Git 提交历史。
- **主存储方案（规划）**：使用操作系统原生钥匙串（Windows Credential Manager / macOS Keychain / Linux Secret Service），查看状态时仅显示脱敏摘要，绝不回显明文。
- **降级方案风险说明**：若使用本地 `.env` 文件作为备选来源，须注意 `.env` 本身为明文文件且加载后对进程环境可见，仅适合受控本地开发，且已由 `.gitignore` 强制排除。
- **详细威胁模型与沙箱边界**：见 [SPEC.md](./SPEC.md) 安全章节（Phase 1 补全）。

## 7. 第三方代码与许可证

- 本项目基于 [MIT License](./LICENSE) 开源。
- 后续引入的第三方依赖及其许可证将在引入时于此处逐项列出。
