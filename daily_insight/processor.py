"""
数据处理与结构化抽取模块

处理流程（体现逐步处理逻辑）：
1. Step 1: 原始数据清洗（去除HTML标签、截断过长文本、规范化时间）
2. Step 2: 使用AI分批进行结构化抽取（每批5条，避免一次性丢给AI）
3. Step 3: 结果校验与合并
"""

import json
import re
from datetime import datetime, timezone
from typing import Optional

from loguru import logger

from .schema import (
    Category,
    NewsItem,
    Sentiment,
)


def clean_html(text: str) -> str:
    """去除HTML标签"""
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def truncate(text: str, max_len: int = 1500) -> str:
    """截断过长文本"""
    return text[:max_len] if len(text) > max_len else text


def _parse_rfc2822(dt_str: str) -> datetime | None:
    """尝试解析 RFC 2822 格式 (如 'Tue, 30 Jun 2026 17:00:00 +0000')"""
    import email.utils
    try:
        parsed = email.utils.parsedate_to_datetime(dt_str)
        if parsed:
            return parsed
    except Exception as e:
        logger.debug(f"RFC 2822 解析失败 \"{dt_str}\": {e}")
    return None


def parse_datetime(dt_str: str) -> datetime:
    """解析各种格式的时间字符串"""
    if not dt_str:
        return datetime.now(timezone.utc)
    try:
        # ISO格式
        return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    except (ValueError, TypeError) as e:
        logger.debug(f"ISO格式解析失败 \"{dt_str}\": {e}")
    try:
        # arXiv 格式: 2026-06-30T18:00:00Z
        return datetime.strptime(dt_str, "%Y-%m-%dT%H:%M:%S%z")
    except (ValueError, TypeError) as e:
        logger.debug(f"arXiv格式解析失败 \"{dt_str}\": {e}")
    try:
        # 无时区 ISO
        return datetime.strptime(dt_str[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except (ValueError, TypeError) as e:
        logger.debug(f"无时区格式解析失败 \"{dt_str}\": {e}")
    # RFC 2822 (RSS常用格式: "Tue, 30 Jun 2026 17:00:00 +0000")
    rfc_result = _parse_rfc2822(dt_str)
    if rfc_result is not None:
        return rfc_result
    logger.warning(f"无法解析时间字符串 \"{dt_str}\"，使用当前时间")
    return datetime.now(timezone.utc)


class DataProcessor:
    """数据处理与结构化抽取"""

    def __init__(self):
        self._batch_size = 5  # 每批处理的新闻数量

    def process(self, raw_items: list[dict]) -> list[dict]:
        """
        Step 1: 数据清洗
        对每一条原始数据做基础清洗，不涉及AI
        """
        cleaned = []
        for i, item in enumerate(raw_items):
            cleaned_item = {
                "id": f"news_{i:04d}",
                "title": clean_html(item.get("title", "")).strip(),
                "summary": truncate(clean_html(item.get("summary", "")), 1200),
                "source": item.get("source", "Unknown"),
                "source_type": item.get("source_type", "unknown"),
                "url": item.get("url", ""),
                "published_at": parse_datetime(item.get("published_at", "")).isoformat(),
                "collected_at": datetime.now(timezone.utc).isoformat(),
            }
            if cleaned_item["title"]:
                cleaned.append(cleaned_item)
        
        logger.info(f"Step 1 数据清洗完成: {len(raw_items)} → {len(cleaned)} 条有效数据")
        return cleaned

    def extract_structured(self, cleaned_items: list[dict]) -> list[NewsItem]:
        """
        Step 2: 结构化信息抽取
        批量调用AI进行结构化抽取

        设计决策：分批次处理而非一次性提交，原因：
        - 避免超长上下文导致AI注意力分散
        - 每批可以给出更精准的抽取指令
        - 便于错误处理和重试
        """
        news_items: list[NewsItem] = []
        
        # 先做基于规则的基础分类（作为AI抽取的前置过滤）
        for item in cleaned_items:
            base = self._rule_based_classify(item)
            news_items.append(base)
        
        # 分批使用AI进行结构化增强
        batches = [
            news_items[i:i + self._batch_size]
            for i in range(0, len(news_items), self._batch_size)
        ]
        
        logger.info(f"Step 2 开始AI结构化抽取，共 {len(batches)} 批，每批 {self._batch_size} 条")
        
        for batch_idx, batch in enumerate(batches):
            logger.info(f"  处理第 {batch_idx + 1}/{len(batches)} 批...")
            enhanced = self._ai_enhance_batch(batch)
            # 合并结果
            for i, enhanced_item in enumerate(enhanced):
                if enhanced_item:
                    news_items[news_items.index(batch[i])] = enhanced_item
        
        logger.success(f"Step 2 结构化抽取完成，共 {len(news_items)} 条")
        return news_items

    def _rule_based_classify(self, item: dict) -> NewsItem:
        """基于规则的初步分类（不依赖AI）"""
        title = item.get("title", "").lower()
        summary = item.get("summary", "").lower()
        text = title + " " + summary

        # 关键词分类
        if any(kw in text for kw in ["融资", "收购", "投资", "funding", "acqui", "ipo", "上市",
                                      "million", "billion", "revenue", "财报"]):
            category = Category.BUSINESS
        elif any(kw in text for kw in ["监管", "政策", "法规", "ban", "regulation", "law",
                                       "立法", "合规", "ethical", "safety"]):
            category = Category.POLICY
        elif any(kw in text for kw in ["论文", "research", "arxiv", "study", "实验",
                                       "propose", "method", "benchmark", "数据集"]):
            category = Category.RESEARCH
        elif any(kw in text for kw in ["发布", "推出", "launch", "release", "新品", "产品",
                                       "模型", "algorithm", "framework", "开源"]):
            category = Category.TECHNOLOGY
        elif any(kw in text for kw in ["社会", "舆论", "争议", "讨论", "热榜", "观点"]):
            category = Category.SOCIAL
        else:
            category = Category.TECHNOLOGY

        return NewsItem(
            id=item.get("id", ""),
            title=item.get("title", ""),
            summary=item.get("summary", ""),
            source=item.get("source", ""),
            source_type=item.get("source_type", ""),
            url=item.get("url", ""),
            published_at=parse_datetime(item.get("published_at", "")),
            collected_at=parse_datetime(item.get("collected_at", "")),
            category=category,
            sentiment=Sentiment.NEUTRAL,
            sentiment_score=0.0,
            impact_score=5.0,
            companies=[],
            key_persons=[],
            key_technologies=[],
            tags=[],
        )

    def _ai_enhance_batch(self, batch: list[NewsItem]) -> list[Optional[NewsItem]]:
        """
        对一批新闻进行AI结构化增强
        使用DeepSeek API进行结构化抽取
        """
        from .ai_client import ai_structured_extract
        return ai_structured_extract(batch)

    def save_structured(self, news_items: list[NewsItem], filename: str = "structured_news.json"):
        """保存结构化数据"""
        path = __import__("pathlib").Path(__file__).parent / "data" / filename
        with open(path, "w", encoding="utf-8") as f:
            data = [item.__dict__ for item in news_items]
            # 处理枚举和datetime序列化
            json.dump(data, f, ensure_ascii=False, indent=2, default=str)
        logger.info(f"结构化数据已保存到 {path}")

    def load_structured(self, filename: str = "structured_news.json") -> list[NewsItem]:
        """加载结构化数据"""
        path = __import__("pathlib").Path(__file__).parent / "data" / filename
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [NewsItem(**item) for item in data]
