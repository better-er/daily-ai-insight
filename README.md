# AI 舆情分析日报系统 (Daily AI Insight Engine)

> 从每日新闻信息中提取结构化洞察，并生成可读的分析报告与可视化结果

## 项目概述

本系统是一个**最小可用版本（MVP）** 的 AI 舆情分析日报系统，能够自动完成：

1. **多源数据采集** — 从 7 个数据源获取 AI 相关新闻
2. **结构化信息抽取** — 使用 AI 对新闻进行类别、情感、实体等维度抽取
3. **智能分析报告** — 生成热点事件、深度分析、趋势判断、风险/机会提示
4. **可视化展示** — 生成 6 种可视化图表

---

## 目录结构

```
daily_insight/
├── __init__.py          # 包初始化
├── schema.py            # 数据模型（Schema）定义
├── collector.py         # 多源数据采集器
├── processor.py         # 数据清洗与结构化抽取
├── ai_client.py         # DeepSeek API 客户端
├── visualizer.py        # 可视化图表生成
├── reporter.py          # 日报报告生成（Markdown）
├── pipeline.py          # 完整流水线编排
├── cli.py               # 命令行入口（Click）
├── data/                # 缓存数据目录
│   ├── raw_news.json         # 原始新闻数据
│   └── structured_news.json  # 结构化新闻数据
└── output/              # 输出目录
    ├── daily_report_YYYY-MM-DD.md  # 日报文件
    ├── category_distribution.png   # 类别分布饼图
    ├── sentiment_analysis.png      # 情感分析柱状图
    ├── impact_top10.png            # 影响力Top10
    ├── source_distribution.png     # 来源分布饼图
    ├── top_companies.png           # 公司/组织Top10
    └── top_technologies.png        # 技术关键词Top10
run.py                   # 入口脚本
pyproject.toml           # 项目配置
README.md                # 本文件
```

---

## 快速开始

### 前置条件

- Python >= 3.14
- [uv](https://docs.astral.sh/uv/) 包管理器
- DeepSeek API Key（可选，不配置则使用规则引擎降级模式）

### 安装依赖

```bash
uv sync
```

### 设置 API Key（可选）

```bash
# 方式1：环境变量（推荐）
export DEEPSEEK_API_KEY="sk-your-key"

# 方式2：配置文件
cp daily_insight/config.example.json daily_insight/config.json
# 编辑 config.json 填入你的 Key
```

### 运行

```bash
# 运行完整流水线（使用缓存）
uv run run.py run

# 强制重新采集和处理（不使用缓存）
uv run run.py run --no-cache

# 仅采集数据
uv run run.py collect-only

# 查看已生成的输出
uv run run.py show-outputs
```

---

## 数据源说明

### 数据源选择理由

| 数据源 | 类型 | 选择理由 |
|--------|------|----------|
| **Hacker News** | 聚合平台 | 高质量技术社区，AI 相关讨论活跃，更新频率高。使用 Algolia API 按日期检索 AI 相关文章。 |
| **Hacker News Top** | 聚合平台 | 补充 HN 中高分 AI 文章（跨时间维度），避免遗漏重要讨论。 |
| **TechCrunch RSS** | 科技媒体 | 权威科技媒体，覆盖 AI 行业动态、产品发布和投融资新闻。 |
| **Google News RSS** | 聚合平台 | 综合信息源，覆盖全球主流媒体的 AI 报道，中英文混合。 |
| **arXiv (cs.AI)** | 官方渠道 | 最新 AI 学术论文预印本，追踪前沿研究动态。 |
| **arXiv (cs.LG)** | 官方渠道 | 机器学习方向最新论文，与 AI 研究互补。 |
| **GitHub Trending** | 官方渠道 | 开源 AI 项目趋势，反映开发者社区的热点和创新方向。 |

### 数据特点

- **覆盖面**：7 个数据源，涵盖科技媒体、学术论文、开源社区、综合新闻
- **时效性**：以近 3 天数据为主，兼顾近期高分内容
- **语言**：中英文混合，以英文为主
- **数量**：每次采集约 80-100 条新闻，去重后约 95 条

---

## 系统设计思路

### 整体架构

```
┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐
│ 数据采集  │──▶│ 数据清洗  │──▶│ AI结构化  │──▶│ AI分析   │──▶│ 可视化   │
│ 7个数据源 │   │ HTML去除  │   │ 分批抽取  │   │ 报告生成  │   │ 6种图表  │
│          │   │ 时间解析  │   │ 类别/情感 │   │ 热点/趋势 │   │ Markdown │
└──────────┘   └──────────┘   └──────────┘   └──────────┘   └──────────┘
                                              │
                                              ▼
                                        ┌──────────┐
                                        │ 日报输出  │
                                        │ .md + .png│
                                        └──────────┘
```

### 关键设计决策

1. **分层处理**：原始数据 → 清洗 → 结构化 → 分析 → 可视化，每层独立可替换
2. **分批 AI 调用**：每次只处理 5 条新闻，避免超长上下文导致 AI 注意力分散
3. **规则 + AI 混合**：先用规则做初步分类，再用 AI 精细抽取，提高效率
4. **缓存机制**：缓存原始数据和结构化数据，日报可多次重生成
5. **降级策略**：AI 不可用时自动降级为规则引擎，保证系统可用

### Schema 设计思路

数据模型设计遵循以下原则：

- **分层明确**：`NewsItem`（单条新闻）→ `AnalysisReport`（分析报告）→ `DailyInsight`（完整日报）
- **字段有业务含义**：`impact_score`、`sentiment_score` 等量化字段为分析提供数据支撑
- **实体抽取字段**：`companies`、`key_persons`、`key_technologies` 便于趋势追踪
- **类别枚举**：`Category` 枚举涵盖技术、商业、政策、研究、社会五大维度

---

## AI 使用方式

### 使用场景

| 场景 | 模型 | 说明 |
|------|------|------|
| 结构化信息抽取 | DeepSeek Chat | 对每批 5 条新闻提取类别、情感、实体等 |
| 分析报告生成 | DeepSeek Chat | 基于结构化数据生成热点、趋势、风险分析 |

### Prompt 设计

**结构化抽取 Prompt**：
- 明确指定每条新闻需要抽取的字段（category, sentiment, companies 等）
- 限制输出为纯 JSON 数组，便于程序化处理
- 给出分类选项和评分范围，减少自由度

**分析报告 Prompt**：
- 只传结构化后的字段（类别、评分、标签等），不传原始文本
- 附带统计摘要（类别分布、情感分布、词频等）
- 要求 JSON 格式输出，包含热点事件、深度分析、趋势判断、风险/机会

### 错误处理

- API 调用失败时自动重试（由 httpx 处理）
- JSON 解析失败时记录错误并返回 None
- 整个 AI 环节失败时触发降级模式（规则引擎生成简化报告）
- 分批处理保证单批失败不影响其他批次

---

## 核心流程说明

```
Step 1: 数据采集
  ├── Hacker News API → 20条
  ├── HN Top → 15条
  ├── TechCrunch RSS → 15条
  ├── Google News RSS → 15条
  ├── arXiv cs.AI → 10条
  ├── arXiv cs.LG → 10条
  └── GitHub Trending → 15条
  └── 去重 → ~95条

Step 2: 数据清洗
  ├── 去除 HTML 标签
  ├── 截断过长文本
  ├── 规范化时间格式
  └── 过滤空标题

Step 3: AI 结构化抽取（分批，每批5条）
  ├── 规则引擎初步分类
  ├── DeepSeek API 精细抽取
  │   ├── 类别判断
  │   ├── 情感分析（含分数）
  │   ├── 影响力评分
  │   ├── 实体提取（公司、人物、技术）
  │   └── 标签生成
  └── 结果合并

Step 4: 统计汇总
  ├── 类别分布统计
  ├── 情感倾向统计
  ├── 公司/机构提及频次
  └── 技术关键词频次

Step 5: AI 分析报告生成
  ├── 热点事件 Top 3-5
  ├── 深度分析 2-3 篇
  ├── 趋势判断 3-5 条
  └── 风险/机会提示 2-4 个

Step 6: 可视化与日报输出
  ├── 类别分布饼图
  ├── 情感分析柱状图
  ├── 影响力 Top10 条形图
  ├── 来源分布饼图
  ├── 公司 Top10 条形图
  ├── 技术关键词 Top10 条形图
  └── Markdown 日报生成
```

---

## 输出示例

详见 `daily_insight/output/daily_report_2026-07-01.md`，包含：

- **数据概览**：95 条新闻，7 个数据源
- **5 大热点事件**：AI Agent 生态爆发、AI 安全与伦理、大模型竞赛、AI 投资、研究前沿
- **3 篇深度分析**：Agent 生态、安全治理、模型竞争
- **4 条趋势判断**：技术、应用、政策、资本
- **4 个风险/机会提示**：安全漏洞、监管不确定性、Agent 创业窗口、垂直行业蓝海
- **6 张可视化图表**
- **完整新闻列表**

---

## 技术栈

- **语言**：Python 3.14
- **HTTP 客户端**：httpx
- **AI 模型**：DeepSeek Chat API
- **CLI**：Click
- **日志**：Loguru
- **数据模型**：dataclasses + dacite
- **可视化**：Matplotlib + NumPy
- **配置**：环境变量 / JSON
