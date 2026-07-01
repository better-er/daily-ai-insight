"""
完整流水线：从采集到生成日报

这是系统的核心编排逻辑，将各个模块串联起来。

处理流程：
1. 数据采集 → 2. 数据清洗 → 3. 分批AI结构化抽取 → 4. 统计汇总 → 5. AI分析报告生成 → 6. 可视化 → 7. 日报输出
"""

import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from loguru import logger

from .collector import NewsCollector
from .processor import DataProcessor
from .ai_client import ai_generate_report
from .visualizer import Visualizer
from .reporter import ReportGenerator
from .schema import DailyInsight, AnalysisReport


class Pipeline:
    """完整处理流水线"""

    def __init__(self, use_cache: bool = True):
        self.use_cache = use_cache
        self.collector = NewsCollector()
        self.processor = DataProcessor()
        self.visualizer = Visualizer()
        self.reporter = ReportGenerator()

    def run(self) -> DailyInsight:
        """执行完整流水线"""
        today = date.today().isoformat()
        logger.info(f"🚀 开始运行 AI 舆情分析日报流水线 | 日期: {today}")

        # Step 1: 数据采集
        logger.info("📡 Step 1/6: 数据采集")
        if self.use_cache and self._check_cache("raw_news.json"):
            raw_items = self.collector.load_raw("raw_news.json")
            logger.info(f"  使用缓存数据: {len(raw_items)} 条")
        else:
            raw_items = self.collector.collect_all()
            self.collector.save_raw("raw_news.json")

        # Step 2: 数据清洗
        logger.info("🧹 Step 2/6: 数据清洗")
        cleaned = self.processor.process(raw_items)

        # Step 3: 结构化抽取
        logger.info("🏗️ Step 3/6: AI结构化抽取（分批进行）")
        if self.use_cache and self._check_cache("structured_news.json"):
            news_items = self.processor.load_structured("structured_news.json")
            logger.info(f"  使用缓存结构化数据: {len(news_items)} 条")
        else:
            news_items = self.processor.extract_structured(cleaned)
            self.processor.save_structured(news_items)

        # Step 4: 统计汇总
        logger.info("📊 Step 4/6: 统计汇总")
        self._print_stats(news_items)

        # Step 5: AI分析报告生成
        logger.info("📝 Step 5/6: AI分析报告生成")
        report = ai_generate_report(news_items)
        if report is None:
            logger.warning("AI报告生成失败，使用备选方案")
            report = self._fallback_report(news_items)

        # Step 6: 可视化和日报输出
        logger.info("🎨 Step 6/6: 可视化与日报生成")
        insight = DailyInsight(
            date=today,
            news_count=len(news_items),
            news_items=news_items,
            report=report,
        )

        chart_paths = self.visualizer.generate_all(insight)
        report_content = self.reporter.generate_markdown(insight, chart_paths)
        report_path = self.reporter.save(report_content)

        logger.success(f"✅ 日报生成完成！")
        logger.success(f"   📄 日报: {report_path}")
        logger.success(f"   📊 图表: {len(chart_paths)} 张")

        return insight

    def _check_cache(self, filename: str) -> bool:
        """检查缓存文件是否存在且是今天生成的"""
        path = Path(__file__).parent / "data" / filename
        if not path.exists():
            return False
        # 检查文件是否是今天生成的
        mtime = datetime.fromtimestamp(path.stat().st_mtime)
        return mtime.date() == date.today()

    def _print_stats(self, items):
        """打印统计信息"""
        from collections import Counter
        cat_counter = Counter(item.category.value for item in items)
        sent_counter = Counter(item.sentiment.value for item in items)
        
        logger.info("  类别分布:")
        for cat, count in cat_counter.most_common():
            logger.info(f"    {cat}: {count}")
        logger.info(f"  情感分布: 正面={sent_counter.get('positive', 0)}, "
                     f"中性={sent_counter.get('neutral', 0)}, "
                     f"负面={sent_counter.get('negative', 0)}")

    def _fallback_report(self, news_items) -> AnalysisReport:
        """AI不可用时的备选方案：基于规则生成简单报告"""
        from collections import Counter
        from .schema import HotEvent, DeepAnalysis, TrendJudgment, RiskOpportunity

        # 按影响力排序取Top 5
        sorted_items = sorted(news_items, key=lambda x: x.impact_score, reverse=True)[:5]

        hot_events = []
        for i, item in enumerate(sorted_items[:5], 1):
            hot_events.append(HotEvent(
                rank=i,
                title=item.title,
                related_news_ids=[item.id],
                summary=item.summary[:200],
                significance=f"影响力评分 {item.impact_score}/10",
            ))

        # 聚合趋势
        all_techs = [t for item in news_items for t in item.key_technologies]
        top_techs = Counter(all_techs).most_common(5)

        trends = [
            TrendJudgment(
                direction="技术",
                description=f"核心技术热点：{', '.join(t[0] for t in top_techs)}",
                evidence=[f"{t[0]} (提及{t[1]}次)" for t in top_techs],
            )
        ]

        report = AnalysisReport(
            date=date.today().isoformat(),
            hot_events=hot_events,
            deep_analyses=[],
            trends=trends,
            risks_opportunities=[],
        )
        return report
