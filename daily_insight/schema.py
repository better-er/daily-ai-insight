"""
数据模型（Schema）设计

设计思路：
1. NewsItem: 单条新闻的核心结构化字段
   - 标题、来源、时间等元数据
   - 结构化分类信息（类别、情感倾向、影响力）
   - 关键实体抽取（公司、人物、技术关键词）
2. AnalysisReport: 日报分析报告的结构
   - 热点事件排名
   - 深度分析
   - 趋势判断
   - 风险/机会提示
3. DailyInsight: 完整日报的顶层结构

为什么这样设计？
- 分层设计：原始数据 → 结构化信息 → 分析报告 → 可视化
- 字段有明确的业务含义，便于后续分析和查询
- 情感倾向、影响力评分等为分析报告提供量化支撑
- 实体抽取字段便于趋势追踪和关联分析
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class Sentiment(str, Enum):
    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"


class Category(str, Enum):
    TECHNOLOGY = "technology"       # 技术突破/产品发布
    BUSINESS = "business"           # 商业/融资/并购
    POLICY = "policy"               # 政策/监管
    RESEARCH = "research"           # 学术研究/论文
    SOCIAL = "social"               # 社会影响/舆论
    OTHER = "other"                 # 其他


@dataclass
class NewsItem:
    """单条新闻的结构化数据模型"""
    id: str                          # 唯一标识
    title: str                       # 标题
    summary: str                     # 内容摘要（非简单摘要，是结构化提取的关键信息）
    source: str                      # 来源（如 TechCrunch, 机器之心）
    source_type: str                 # 来源类型（media/official/social/aggregator）
    url: str                         # 原文链接
    published_at: datetime           # 发布时间
    collected_at: datetime           # 采集时间
    category: Category               # 类别
    sentiment: Sentiment             # 情感倾向
    sentiment_score: float           # 情感分数 -1~1
    impact_score: float              # 影响力评分 0~10
    companies: list[str] = field(default_factory=list)      # 涉及的公司/组织
    key_persons: list[str] = field(default_factory=list)    # 涉及的关键人物
    key_technologies: list[str] = field(default_factory=list)  # 涉及的技术关键词
    tags: list[str] = field(default_factory=list)           # 标签


@dataclass
class HotEvent:
    """热点事件"""
    rank: int                        # 排名
    title: str                       # 事件标题
    related_news_ids: list[str]      # 关联新闻ID
    summary: str                     # 事件概述
    significance: str                # 重要性说明


@dataclass
class DeepAnalysis:
    """深度分析"""
    event_title: str                 # 事件标题
    background: str                  # 背景
    impact_analysis: str             # 影响分析
    key_insight: str                 # 关键洞察


@dataclass
class TrendJudgment:
    """趋势判断"""
    direction: str                   # 趋势方向（技术/应用/政策/资本）
    description: str                 # 趋势描述
    evidence: list[str]              # 支撑证据（关联新闻标题或摘要）


@dataclass
class RiskOpportunity:
    """风险或机会提示"""
    type: str                        # risk 或 opportunity
    title: str                       # 标题
    description: str                 # 描述
    related_news_ids: list[str]      # 关联新闻


@dataclass
class AnalysisReport:
    """分析报告"""
    date: str                        # 报告日期（YYYY-MM-DD）
    hot_events: list[HotEvent]       # Top 热点事件
    deep_analyses: list[DeepAnalysis]  # 深度分析
    trends: list[TrendJudgment]      # 趋势判断
    risks_opportunities: list[RiskOpportunity]  # 风险/机会


@dataclass
class DailyInsight:
    """完整日报"""
    date: str
    news_count: int
    news_items: list[NewsItem]
    report: AnalysisReport
    generated_at: datetime = field(default_factory=datetime.now)
