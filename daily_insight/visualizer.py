"""
可视化展示模块

使用 matplotlib 生成多种图表，展示分析结果。
包括：
1. 类别分布饼图
2. 情感分析柱状图
3. 影响力评分Top新闻
4. 热点事件词云图
5. 综合Dashboard
"""

from collections import Counter
from datetime import date
from pathlib import Path
from typing import Optional

import matplotlib
matplotlib.use("Agg")  # 非交互模式
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import numpy as np
from loguru import logger

from .schema import DailyInsight, NewsItem

OUTPUT_DIR = Path(__file__).parent / "output"


def _setup_chinese_font():
    """设置中文字体"""
    # 先尝试直接通过字体路径注册
    font_paths = [
        ("C:/Windows/Fonts/msyh.ttc", "Microsoft YaHei"),           # 微软雅黑
        ("C:/Windows/Fonts/simhei.ttf", "SimHei"),                  # 黑体
        ("C:/Windows/Fonts/NotoSansSC-VF.ttf", "Noto Sans SC"),    # Noto Sans
    ]
    for fp, name in font_paths:
        try:
            if __import__("os").path.exists(fp):
                fm.fontManager.addfont(fp)
                plt.rcParams["font.sans-serif"] = [name]
                plt.rcParams["axes.unicode_minus"] = False
                logger.info(f"已加载字体: {name} ({fp})")
                return
        except Exception as e:
            logger.debug(f"字体 {name} 加载失败: {e}")

    # 后备：用 findfont 搜索名称
    chinese_fonts = [
        "Microsoft YaHei",
        "SimHei",
        "Noto Sans SC",
        "Noto Sans CJK SC",
        "WenQuanYi Micro Hei",
        "PingFang SC",
        "STHeiti",
    ]
    for font_name in chinese_fonts:
        try:
            font = fm.findfont(font_name, fallback_to_default=False)
            if font:
                plt.rcParams["font.sans-serif"] = [font_name]
                plt.rcParams["axes.unicode_minus"] = False
                logger.info(f"已找到字体: {font_name} ({font})")
                return
        except Exception as e:
            logger.debug(f"字体 {font_name} 查找失败: {e}")
            continue
    plt.rcParams["axes.unicode_minus"] = False
    logger.warning("未找到中文字体，图表中文可能显示异常")


class Visualizer:
    """可视化生成器"""

    def __init__(self):
        _setup_chinese_font()
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    def generate_all(self, insight: DailyInsight) -> dict[str, str]:
        """生成所有图表，返回文件路径字典"""
        paths = {}

        paths["category_pie"] = self._plot_category_distribution(insight.news_items)
        paths["sentiment_bar"] = self._plot_sentiment_analysis(insight.news_items)
        paths["impact_bar"] = self._plot_impact_scores(insight.news_items)
        paths["source_pie"] = self._plot_source_distribution(insight.news_items)
        paths["company_bar"] = self._plot_top_companies(insight.news_items)
        paths["tech_bar"] = self._plot_top_technologies(insight.news_items)

        logger.success(f"可视化图表已生成到 {OUTPUT_DIR}")
        return paths

    def _plot_category_distribution(self, items: list[NewsItem]) -> str:
        """类别分布饼图"""
        counter = Counter(item.category.value for item in items)
        labels = {
            "technology": "技术突破",
            "business": "商业融资",
            "policy": "政策监管",
            "research": "学术研究",
            "social": "社会影响",
            "other": "其他",
        }
        cats = list(counter.keys())
        values = list(counter.values())
        cat_labels = [labels.get(c, c) for c in cats]

        fig, ax = plt.subplots(figsize=(8, 6))
        colors = plt.cm.Set3(np.linspace(0, 1, len(cats)))
        wedges, texts, autotexts = ax.pie(
            values, labels=cat_labels, autopct="%1.1f%%",
            colors=colors, startangle=90,
            textprops={"fontsize": 12},
        )
        ax.set_title("AI新闻类别分布", fontsize=16, pad=20)
        plt.tight_layout()

        path = OUTPUT_DIR / "category_distribution.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)

    def _plot_sentiment_analysis(self, items: list[NewsItem]) -> str:
        """情感分析柱状图"""
        sentiments = {"positive": "正面", "negative": "负面", "neutral": "中性"}
        counter = Counter(item.sentiment.value for item in items)
        labels = [sentiments.get(s, s) for s in ["positive", "negative", "neutral"]]
        values = [counter.get(s, 0) for s in ["positive", "negative", "neutral"]]
        colors = ["#2ecc71", "#e74c3c", "#95a5a6"]

        fig, ax = plt.subplots(figsize=(8, 5))
        bars = ax.bar(labels, values, color=colors, width=0.5)
        for bar, val in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.3,
                    str(val), ha="center", fontsize=14)

        ax.set_title("新闻情感倾向分析", fontsize=16, pad=15)
        ax.set_ylabel("新闻数量", fontsize=12)
        ax.set_ylim(0, max(values) * 1.2 + 1)
        plt.tight_layout()

        path = OUTPUT_DIR / "sentiment_analysis.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)

    def _plot_impact_scores(self, items: list[NewsItem]) -> str:
        """影响力评分Top新闻"""
        sorted_items = sorted(items, key=lambda x: x.impact_score, reverse=True)[:10]

        titles = [item.title[:25] + "..." if len(item.title) > 25 else item.title
                  for item in sorted_items]
        scores = [item.impact_score for item in sorted_items]
        colors = plt.cm.Reds(np.linspace(0.4, 0.9, len(sorted_items)))

        fig, ax = plt.subplots(figsize=(10, 6))
        bars = ax.barh(range(len(titles)), scores, color=colors, height=0.6)
        ax.set_yticks(range(len(titles)))
        ax.set_yticklabels(titles, fontsize=10)
        ax.set_xlabel("影响力评分", fontsize=12)
        ax.set_title("今日AI新闻影响力 Top 10", fontsize=16, pad=15)
        ax.set_xlim(0, 10.5)
        ax.invert_yaxis()

        for bar, score in zip(bars, scores):
            ax.text(bar.get_width() + 0.1, bar.get_y() + bar.get_height() / 2,
                    f"{score:.1f}", va="center", fontsize=10)

        plt.tight_layout()
        path = OUTPUT_DIR / "impact_top10.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)

    def _plot_source_distribution(self, items: list[NewsItem]) -> str:
        """来源分布饼图"""
        counter = Counter(item.source for item in items)
        sources = list(counter.keys())
        values = list(counter.values())

        fig, ax = plt.subplots(figsize=(8, 6))
        colors = plt.cm.Pastel1(np.linspace(0, 1, len(sources)))
        wedges, texts, autotexts = ax.pie(
            values, labels=sources, autopct="%1.1f%%",
            colors=colors, startangle=90,
            textprops={"fontsize": 10},
        )
        ax.set_title("新闻来源分布", fontsize=16, pad=20)
        plt.tight_layout()

        path = OUTPUT_DIR / "source_distribution.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)

    def _plot_top_companies(self, items: list[NewsItem]) -> str:
        """最常提及公司Top 10"""
        all_companies = [c for item in items for c in item.companies if c]
        if not all_companies:
            return ""
        counter = Counter(all_companies).most_common(10)
        names = [c[0] for c in counter]
        counts = [c[1] for c in counter]
        colors = plt.cm.Blues(np.linspace(0.4, 0.9, len(names)))

        fig, ax = plt.subplots(figsize=(10, 5))
        bars = ax.bar(range(len(names)), counts, color=colors, width=0.6)
        ax.set_xticks(range(len(names)))
        ax.set_xticklabels(names, fontsize=10, rotation=30, ha="right")
        ax.set_ylabel("提及次数", fontsize=12)
        ax.set_title("最受关注的公司/组织 Top 10", fontsize=16, pad=15)

        for bar, val in zip(bars, counts):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.3,
                    str(val), ha="center", fontsize=10)

        plt.tight_layout()
        path = OUTPUT_DIR / "top_companies.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)

    def _plot_top_technologies(self, items: list[NewsItem]) -> str:
        """最常提及技术关键词Top 10"""
        all_techs = [t for item in items for t in item.key_technologies if t]
        if not all_techs:
            return ""
        counter = Counter(all_techs).most_common(10)
        names = [t[0] for t in counter]
        counts = [t[1] for t in counter]
        colors = plt.cm.Greens(np.linspace(0.4, 0.9, len(names)))

        fig, ax = plt.subplots(figsize=(10, 5))
        bars = ax.bar(range(len(names)), counts, color=colors, width=0.6)
        ax.set_xticks(range(len(names)))
        ax.set_xticklabels(names, fontsize=10, rotation=30, ha="right")
        ax.set_ylabel("提及次数", fontsize=12)
        ax.set_title("最热门技术关键词 Top 10", fontsize=16, pad=15)

        for bar, val in zip(bars, counts):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.3,
                    str(val), ha="center", fontsize=10)

        plt.tight_layout()
        path = OUTPUT_DIR / "top_technologies.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)
