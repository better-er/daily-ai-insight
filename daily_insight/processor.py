"""
数据处理与结构化抽取模块

处理流程（体现逐步处理逻辑）：
1. Step 1: 原始数据清洗（去除HTML标签、截断过长文本、规范化时间）
2. Step 2: 使用AI分批进行结构化抽取（每批5条，避免一次性丢给AI）
3. Step 3: 结果校验与合并
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from enum import Enum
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


def parse_datetime(dt_str: str) -> datetime:
    """解析各种格式的时间字符串，失败则抛出 ValueError"""
    if not dt_str:
        raise ValueError("时间字符串为空")
    # ISO格式
    try:
        return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        pass
    # arXiv 格式: 2026-06-30T18:00:00Z
    try:
        return datetime.strptime(dt_str, "%Y-%m-%dT%H:%M:%S%z")
    except (ValueError, TypeError):
        pass
    # 无时区 ISO
    try:
        return datetime.strptime(dt_str[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        pass
    # RFC 2822 (RSS常用格式: "Tue, 30 Jun 2026 17:00:00 +0000")
    import email.utils
    parsed = email.utils.parsedate_to_datetime(dt_str)
    if parsed is not None:
        return parsed
    raise ValueError(f"无法解析时间字符串 \"{dt_str}\"")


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
            try:
                published_at = parse_datetime(item.get("published_at", ""))
            except (ValueError, TypeError) as e:
                logger.warning(f"跳过新闻 {i}: 时间解析失败 - {e}")
                continue
            cleaned_item = {
                "id": f"news_{i:04d}",
                "title": clean_html(item.get("title", "")).strip(),
                "summary": truncate(clean_html(item.get("summary", "")), 1200),
                "source": item.get("source", "Unknown"),
                "source_type": item.get("source_type", "unknown"),
                "url": item.get("url", ""),
                "published_at": published_at.isoformat(),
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
            try:
                base = self._rule_based_classify(item)
                news_items.append(base)
            except (ValueError, TypeError) as e:
                logger.warning(f"跳过新闻 {item.get('id', '?')}: 规则分类失败 - {e}")
                continue
        
        # 分批使用AI进行结构化增强
        batches = [
            news_items[i:i + self._batch_size]
            for i in range(0, len(news_items), self._batch_size)
        ]
        
        max_workers = min(len(batches), 32)
        logger.info(f"Step 2 开始AI结构化抽取，共 {len(batches)} 批，每批 {self._batch_size} 条（并发 {max_workers} 路）")

        # 用 ThreadPoolExecutor 并发处理各批，共用 Client 由各线程独立创建
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {
                executor.submit(self._ai_enhance_batch, batch): (batch_idx, batch)
                for batch_idx, batch in enumerate(batches)
            }
            for future in as_completed(future_map):
                batch_idx, batch = future_map[future]
                try:
                    enhanced = future.result()
                    for i, enhanced_item in enumerate(enhanced):
                        if enhanced_item:
                            news_items[news_items.index(batch[i])] = enhanced_item
                    logger.info(f"  ✓ 第 {batch_idx + 1}/{len(batches)} 批完成")
                except Exception as e:
                    logger.error(f"  ✗ 第 {batch_idx + 1}/{len(batches)} 批失败: {e}")
        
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

    def _serialize_item(self, item: NewsItem) -> dict:
        """将 NewsItem 序列化为 JSON 兼容的 dict（枚举→value, datetime→isoformat）"""
        d = {}
        for field, value in item.__dict__.items():
            if isinstance(value, Enum):
                d[field] = value.value
            elif isinstance(value, datetime):
                d[field] = value.isoformat()
            elif isinstance(value, list):
                d[field] = list(value)
            else:
                d[field] = value
        return d

    def save_structured(self, news_items: list[NewsItem], filename: str = "structured_news.json"):
        """保存结构化数据（枚举转value, datetime转isoformat）"""
        path = __import__("pathlib").Path(__file__).parent / "data" / filename
        with open(path, "w", encoding="utf-8") as f:
            data = [self._serialize_item(item) for item in news_items]
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info(f"结构化数据已保存到 {path}")

    def load_structured(self, filename: str = "structured_news.json") -> list[NewsItem]:
        """加载结构化数据"""
        from datetime import datetime
        from dacite import from_dict, Config
        from .schema import NewsItem

        path = __import__("pathlib").Path(__file__).parent / "data" / filename
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        def _parse_dt(val: str) -> datetime:
            return datetime.fromisoformat(val.replace("Z", "+00:00"))

        items = []
        for item_data in data:
            try:
                item = from_dict(
                    data_class=NewsItem, data=item_data,
                    config=Config(
                        strict=True,
                        type_hooks={
                            datetime: _parse_dt,
                            Category: Category,
                            Sentiment: Sentiment,
                        },
                        cast=[Category, Sentiment],
                    ),
                )
                items.append(item)
            except Exception as e:
                logger.error(f"反序列化新闻项失败: {e}")
                continue
        return items
