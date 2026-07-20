# maas — 明星舆情多角色研判系统

基于 CrewAI（声明式 JSONC）的多 agent 舆情研判系统：**6 个角色 agent** 从不同立场分析同一桩明星舆情事件，最后由**首席研判官**汇总成结构化研判报告。

## 角色设计

| Agent | 阵营 | 职责 |
|-------|------|------|
| `fan_analyst` | 情绪放大 · 粉丝 | 模拟铁粉/粉头反应、控评话术、忠诚度边界 |
| `defector_analyst` | 情绪放大 · 脱粉回踩 | 挖掘致命点、时间线矛盾、潜在实锤 |
| `public_opinion_analyst` | 摇摆基本盘 · 路人 | 大众情绪大盘、是否出圈、风向拐点 |
| `smear_analyst` | 意见塑造 · 推手 | 识别谣言、黑通稿、买热搜、人为干预痕迹 |
| `business_risk_analyst` | 利益博弈 · 商业 | 解约连锁、道德条款、经济损失量级 |
| `legal_compliance_judge` | 红线裁判 | 风险定级（A-E）、处置策略 |
| `chief_judge` | 研判中枢 | 汇总以上 6 份分析，输出最终研判报告 |

执行流程（sequential）：前 6 个视角分析 → 法务定级 → 研判官汇总。研判官自动拿到前 6 份全部输出。

## 运行前配置（必做）

所有 agent **不单独配置 llm**，统一走 `.env` 里的 `MODEL` 兜底。打开 `.env`：

1. 设置 `MODEL`（provider/model 格式，例如 `zhipu/glm-4.5`、`deepseek/deepseek-chat`、`openai/gpt-4o`、`anthropic/claude-sonnet-4-5`）。
2. 把对应 provider 的 API key 取消注释并填值（如 `ZHIPUAI_API_KEY=...`）。

fallback 顺序：`MODEL` → `MODEL_NAME` → `OPENAI_MODEL_NAME` → 内置默认 `gpt-4.1-mini`。

## 运行

> ⚠️ 新版 CrewAI（1.15+）的 `crewai run` **默认启动交互式 TUI**（需要键盘操作）。
> 想直接跑出报告（脚本 / 后台 / CI 场景），加 `CREWAI_DMN=1` 走非交互模式：

```bash
# 非交互模式，直接跑完输出研判报告（推荐）
CREWAI_DMN=1 uv run crewai run

# 交互式 TUI（可浏览每个 agent 的执行过程）
uv run crewai run
```

> 依赖提示：用 `openai/` 兼容端点（阿里云 MaaS / DeepSeek / 本地等）需要 litellm 做模型路由，
> 项目已通过 `crewai[litellm]` extra 装好。换新环境若报 "LiteLLM fallback package is not installed"，跑 `uv add 'crewai[litellm]'`。

运行时读取 `crew.jsonc` 的 `inputs` 作为 `{star_name}` / `{event}` 的默认值（当前是一份示例案例，可直接跑通）。

### 换一个事件研判

- **改默认值**：编辑 `crew.jsonc` 的 `inputs`，改 `star_name` 和 `event`。
- **每次交互输入**：把 `inputs` 改成 `{}`，`crewai run` 时会交互式提示输入明星名和事件。

## 项目结构

- `agents/` — Agent 定义（JSONC），每个文件一个角色
- `crew.jsonc` — Crew 定义（agents 清单 + tasks 编排 + 全局配置）
- `tools/` — 自定义工具（Python）
- `knowledge/` — Agent 知识文件
- `skills/` — Skills

> **Note:** `custom:<name>` tool references execute `tools/<name>.py` as local Python code when the crew loads. Only run crew projects from sources you trust.
