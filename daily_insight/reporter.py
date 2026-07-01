"""
日报报告生成器

将分析结果渲染为美观的 Markdown 日报
"""

from datetime import date
from pathlib import Path
from typing import Optional

from loguru import logger

from .schema import DailyInsight, NewsItem

OUTPUT_DIR = Path(__file__).parent / "output"


class ReportGenerator:
    """日报报告生成器"""

    def generate_markdown(self, insight: DailyInsight, chart_paths: dict[str, str]) -> str:
        """生成 Markdown 格式的日报"""
        report = insight.report
        today = date.today().isoformat()

        lines = []
        lines.append(f"# 🤖 AI 舆情分析日报 — {today}")
        lines.append("")
        lines.append(f"> 数据来源：{len(insight.news_items)} 条新闻 | 生成时间：{insight.generated_at.strftime('%Y-%m-%d %H:%M')}")
        lines.append("")
        lines.append("---")
        lines.append("")

        # 1. 数据概览
        lines.append("## 📊 数据概览")
        lines.append("")
        lines.append(f"- **采集新闻数**：{insight.news_count} 条")
        lines.append(f"- **热点事件数**：{len(report.hot_events)} 个")
        lines.append(f"- **趋势判断数**：{len(report.trends)} 条")
        lines.append(f"- **风险/机会提示**：{len(report.risks_opportunities)} 个")

        # 类别分布总结
        from collections import Counter
        cat_counter = Counter(item.category.value for item in insight.news_items)
        cat_labels = {
            "technology": "技术突破", "business": "商业融资",
            "policy": "政策监管", "research": "学术研究",
            "social": "社会影响", "other": "其他",
        }
        cat_summary = "、".join(
            f"{cat_labels.get(c, c)} {n}条" for c, n in cat_counter.most_common()
        )
        lines.append(f"- **类别分布**：{cat_summary}")

        sentiment_counter = Counter(item.sentiment.value for item in insight.news_items)
        lines.append(f"- **情感倾向**：正面 {sentiment_counter.get('positive', 0)} 条 | "
                      f"中性 {sentiment_counter.get('neutral', 0)} 条 | "
                      f"负面 {sentiment_counter.get('negative', 0)} 条")
        lines.append("")

        # 可视化图片
        lines.append("### 可视化图表")
        lines.append("")
        for key, path in chart_paths.items():
            if path:
                rel_path = Path(path).name
                lines.append(f"![{key}](output/{rel_path})")
                lines.append("")
        lines.append("")
        lines.append("---")
        lines.append("")

        # 2. 今日热点
        lines.append("## 🔥 今日AI领域主要热点")
        lines.append("")
        for event in report.hot_events:
            lines.append(f"### Top {event.rank}: {event.title}")
            lines.append("")
            lines.append(f"> **重要性**：{event.significance}")
            lines.append("")
            lines.append(f"{event.summary}")
            lines.append("")

            # 关联新闻
            related = [n for n in insight.news_items if n.id in event.related_news_ids]
            if related:
                lines.append("**相关新闻：**")
                for n in related:
                    lines.append(f"- [{n.title}]({n.url}) — *{n.source}*")
            lines.append("")

        lines.append("---")
        lines.append("")

        # 3. 深度分析
        lines.append("## 📝 重要事件深度总结")
        lines.append("")
        for analysis in report.deep_analyses:
            lines.append(f"### {analysis.event_title}")
            lines.append("")
            lines.append(f"**背景**：{analysis.background}")
            lines.append("")
            lines.append(f"**影响分析**：{analysis.impact_analysis}")
            lines.append("")
            lines.append(f"> 💡 **关键洞察**：{analysis.key_insight}")
            lines.append("")

        lines.append("---")
        lines.append("")

        # 4. 趋势判断
        lines.append("## 🔮 趋势判断")
        lines.append("")
        for trend in report.trends:
            direction_icon = {
                "技术": "🛠️",
                "应用": "📱",
                "政策": "🏛️",
                "资本": "💰",
            }
            icon = direction_icon.get(trend.direction, "📌")
            lines.append(f"### {icon} {trend.direction}方向")
            lines.append("")
            lines.append(trend.description)
            lines.append("")
            if trend.evidence:
                lines.append("**支撑证据：**")
                for ev in trend.evidence:
                    lines.append(f"- {ev}")
            lines.append("")

        lines.append("---")
        lines.append("")

        # 5. 风险/机会
        lines.append("## ⚠️ 风险与机会提示")
        lines.append("")
        for item in report.risks_opportunities:
            if item.type == "risk":
                lines.append(f"### 🔴 风险：{item.title}")
            else:
                lines.append(f"### 🟢 机会：{item.title}")
            lines.append("")
            lines.append(item.description)
            lines.append("")

            related = [n for n in insight.news_items if n.id in item.related_news_ids]
            if related:
                lines.append("**关联新闻：**")
                for n in related:
                    lines.append(f"- [{n.title}]({n.url}) — *{n.source}*")
            lines.append("")

        # 6. 附录：完整新闻列表
        lines.append("---")
        lines.append("")
        lines.append("## 📋 附录：完整新闻列表")
        lines.append("")
        lines.append("| # | 标题 | 来源 | 类别 | 情感 | 影响力 |")
        lines.append("|---|------|------|------|------|--------|")
        cat_labels_cn = {
            "technology": "技术突破", "business": "商业融资",
            "policy": "政策监管", "research": "学术研究",
            "social": "社会影响", "other": "其他",
        }
        sentiment_icons = {"positive": "🟢", "negative": "🔴", "neutral": "⚪"}
        for i, item in enumerate(insight.news_items, 1):
            cat_cn = cat_labels_cn.get(item.category.value, item.category.value)
            sent_icon = sentiment_icons.get(item.sentiment.value, "⚪")
            lines.append(
                f"| {i} | [{item.title}]({item.url}) | {item.source} | "
                f"{cat_cn} | {sent_icon} | {item.impact_score}/10 |"
            )
        lines.append("")

        content = "\n".join(lines)
        return content

    def save(self, content: str, filename: Optional[str] = None):
        """保存日报到文件"""
        if filename is None:
            filename = f"daily_report_{date.today().isoformat()}.md"
        path = OUTPUT_DIR / filename
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        logger.success(f"日报已保存到 {path}")
        return str(path)
