"""
AI 客户端模块

使用 OpenAI 兼容 API 进行结构化抽取和分析报告生成。
默认使用 DeepSeek API，可通过 config.toml 或环境变量配置。

配置优先级：环境变量 > config.toml

使用场景：
1. 结构化抽取：对每批新闻提取类别、情感、实体等
2. 分析报告生成：基于结构化数据生成日报分析

Prompt 设计原则：
- 分步设计：每个任务有独立的 prompt，避免混在一起
- 输出格式明确：要求 JSON 输出，便于程序化处理
- 分批处理：每次只处理 5 条，避免信息过载
"""

import json
import os
from pathlib import Path
from typing import Optional

import httpx
import tomli
from loguru import logger

from .schema import (
    Category,
    NewsItem,
    Sentiment,
    HotEvent,
    DeepAnalysis,
    TrendJudgment,
    RiskOpportunity,
    AnalysisReport,
)


def _resolve_env(value: str) -> str:
    """解析 ${VAR} 语法为环境变量值"""
    import re
    def _replace(match):
        var_name = match.group(1)
        return os.environ.get(var_name, "")
    return re.sub(r"\$\{(\w+)\}", _replace, value)


def _load_config() -> dict:
    """加载 config.toml，返回 {} 如果文件不存在"""
    config_path = Path(__file__).parent / "config.toml"
    if config_path.exists():
        try:
            with open(config_path, "rb") as f:
                return tomli.load(f)
        except Exception as e:
            logger.warning(f"config.toml 加载失败: {e}")
    return {}


def _get_llm_config() -> tuple[str, str, str]:
    """
    获取 LLM 配置，优先级：config.toml（支持 ${VAR} 语法引用环境变量）

    返回 (api_url, api_key, model)
    """
    cfg = _load_config().get("llm", {})

    # 默认值
    default_url = "https://api.deepseek.com/v1"
    default_key = ""
    default_model = "deepseek-chat"

    # 从 config.toml 读取，并解析 ${VAR} 环境变量引用
    api_key = _resolve_env(cfg.get("api_key", default_key))
    api_url = _resolve_env(cfg.get("base_url", default_url))
    model = cfg.get("model", default_model)

    # 保证 URL 指向 /chat/completions 端点
    from urllib.parse import urljoin
    if not api_url.endswith("/chat/completions"):
        api_url = urljoin(api_url.rstrip("/") + "/", "chat/completions")

    return api_url, api_key, model


def _call_llm(messages: list[dict], temperature: float = 0.1, max_tokens: int = 4096) -> str:
    """调用 LLM API（OpenAI 兼容格式）"""
    api_url, api_key, model = _get_llm_config()
    if not api_key:
        logger.warning("未配置 API Key（支持 DEEPSEEK_API_KEY / OPENAI_API_KEY / config.toml），使用规则引擎降级处理")
        return ""

    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        with httpx.Client(timeout=120) as client:
            resp = client.post(api_url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
    except Exception as e:
        logger.error(f"LLM API 调用失败: {e}")
        return ""


def ai_structured_extract(batch: list[NewsItem]) -> list[Optional[NewsItem]]:
    """
    对一批新闻进行结构化信息增强

    Prompt 设计说明：
    - 指定每一条的抽取要求，避免遗漏
    - 明确输出格式为 JSON 数组
    - 给出分类选项和评分范围，减少自由度
    """
    if not batch:
        return []

    news_text = []
    for item in batch:
        news_text.append(
            f"新闻ID: {item.id}\n"
            f"标题: {item.title}\n"
            f"摘要: {item.summary[:600]}\n"
            f"来源: {item.source}\n"
        )

    batch_text = "\n---\n".join(news_text)

    prompt = f"""你是一个AI新闻分析助手。请对以下新闻进行结构化信息抽取。

对于每条新闻，请提取：
1. category: 类别（technology=技术突破/产品发布, business=商业/融资, policy=政策/监管, research=学术研究, social=社会影响, other=其他）
2. sentiment: 情感倾向（positive=正面, negative=负面, neutral=中性）
3. sentiment_score: 情感分数（-1.0 到 1.0）
4. impact_score: 影响力评分（0-10）
5. companies: 涉及的公司/组织列表
6. key_persons: 涉及的关键人物列表
7. key_technologies: 涉及的技术关键词列表
8. tags: 标签列表（3-5个）

请以 JSON 格式输出，格式为数组，每个元素包含 id 和上述字段。

新闻列表：
{batch_text}

请直接输出 JSON 数组，不要包含其他内容。"""

    messages = [
        {"role": "system", "content": "你是一个专业的AI新闻结构化抽取助手。只输出JSON，不要多余内容。"},
        {"role": "user", "content": prompt},
    ]

    result = _call_llm(messages)
    if not result:
        return [None] * len(batch)

    try:
        # 提取 JSON 部分
        json_str = result.strip()
        if json_str.startswith("```json"):
            json_str = json_str.split("```json")[1].split("```")[0].strip()
        elif json_str.startswith("```"):
            json_str = json_str.split("```")[1].split("```")[0].strip()

        parsed = json.loads(json_str)
        enhanced_items = []
        for item_data in parsed:
            item_id = item_data.get("id", "")
            original = next((n for n in batch if n.id == item_id), None)
            if original:
                original.category = Category(item_data.get("category", "technology"))
                original.sentiment = Sentiment(item_data.get("sentiment", "neutral"))
                original.sentiment_score = float(item_data.get("sentiment_score", 0.0))
                original.impact_score = float(item_data.get("impact_score", 5.0))
                original.companies = item_data.get("companies", [])
                original.key_persons = item_data.get("key_persons", [])
                original.key_technologies = item_data.get("key_technologies", [])
                original.tags = item_data.get("tags", [])
                enhanced_items.append(original)
            else:
                enhanced_items.append(original)

        return enhanced_items
    except (json.JSONDecodeError, KeyError, ValueError) as e:
        logger.error(f"解析AI返回结果失败: {e}")
        return [None] * len(batch)


def ai_generate_report(news_items: list[NewsItem]) -> Optional[AnalysisReport]:
    """
    基于结构化数据，生成分析报告

    设计说明：
    - 不传原始文本，只传结构化后的字段
    - 让AI基于已有分类和评分做分析，而不是重新阅读全文
    - 这样更高效，也体现了结构化处理的价值
    """
    if not news_items:
        return None

    # 构建结构化数据摘要
    news_summaries = []
    for item in news_items:
        news_summaries.append(
            f"[{item.id}] 标题: {item.title}\n"
            f"  类别: {item.category.value} | 情感: {item.sentiment.value}({item.sentiment_score:.1f}) | "
            f"影响力: {item.impact_score}/10\n"
            f"  公司: {', '.join(item.companies) or '无'}\n"
            f"  技术: {', '.join(item.key_technologies) or '无'}\n"
            f"  标签: {', '.join(item.tags) or '无'}\n"
            f"  来源: {item.source}"
        )

    # 按类别统计
    from collections import Counter
    cat_counter = Counter(item.category.value for item in news_items)
    sentiment_counter = Counter(item.sentiment.value for item in news_items)
    all_companies = [c for item in news_items for c in item.companies]
    all_techs = [t for item in news_items for t in item.key_technologies]
    top_companies = Counter(all_companies).most_common(10)
    top_techs = Counter(all_techs).most_common(10)

    stats_text = (
        f"总新闻数: {len(news_items)}\n"
        f"类别分布: {dict(cat_counter)}\n"
        f"情感分布: {dict(sentiment_counter)}\n"
        f"最常提及公司: {', '.join(f'{c}({n})' for c, n in top_companies)}\n"
        f"最常提及技术: {', '.join(f'{t}({n})' for t, n in top_techs)}\n"
    )

    prompt = f"""你是一个AI行业分析专家。基于以下结构化新闻数据，生成一份今日AI分析日报。

数据结构：
{stats_text}

详细新闻列表：
{chr(10).join(news_summaries)}

请分析并输出以下内容（JSON格式）：

1. hot_events: Top 3-5 热点事件，每个包含：
   - rank: 排名
   - title: 事件标题
   - related_news_ids: 关联新闻ID列表
   - summary: 事件概述
   - significance: 重要性说明

2. deep_analyses: 2-3 个重要事件的深度分析，每个包含：
   - event_title: 事件标题
   - background: 背景
   - impact_analysis: 影响分析
   - key_insight: 关键洞察

3. trends: 3-5 个趋势判断，每个包含：
   - direction: 趋势方向（技术/应用/政策/资本）
   - description: 趋势描述
   - evidence: 支撑证据列表（引用新闻标题）

4. risks_opportunities: 2-4 个风险或机会提示，每个包含：
   - type: risk 或 opportunity
   - title: 标题
   - description: 描述
   - related_news_ids: 关联新闻ID列表

请直接输出 JSON，不要包含其他内容。"""

    messages = [
        {"role": "system", "content": "你是一个专业的AI行业分析专家。基于结构化数据生成分析报告。只输出JSON。"},
        {"role": "user", "content": prompt},
    ]

    result = _call_llm(messages, temperature=0.3, max_tokens=8192)
    if not result:
        return None

    try:
        json_str = result.strip()
        if json_str.startswith("```json"):
            json_str = json_str.split("```json")[1].split("```")[0].strip()
        elif json_str.startswith("```"):
            json_str = json_str.split("```")[1].split("```")[0].strip()

        data = json.loads(json_str)

        hot_events = [HotEvent(**e) for e in data.get("hot_events", [])]
        deep_analyses = [DeepAnalysis(**d) for d in data.get("deep_analyses", [])]
        trends = [TrendJudgment(**t) for t in data.get("trends", [])]
        risks_opps = [RiskOpportunity(**r) for r in data.get("risks_opportunities", [])]

        from datetime import date
        report = AnalysisReport(
            date=date.today().isoformat(),
            hot_events=hot_events,
            deep_analyses=deep_analyses,
            trends=trends,
            risks_opportunities=risks_opps,
        )
        return report
    except (json.JSONDecodeError, KeyError, ValueError) as e:
        logger.error(f"解析分析报告失败: {e}")
        return None
