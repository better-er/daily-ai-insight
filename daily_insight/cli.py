"""
命令行入口

使用 Click 提供 CLI 接口
"""

import json
from pathlib import Path

import click
from loguru import logger


@click.group()
def cli():
    """AI 舆情分析日报系统"""
    pass


@cli.command()
@click.option("--no-cache", is_flag=True, help="不使用缓存，重新采集和处理数据")
@click.option("--api-key", envvar="DEEPSEEK_API_KEY", help="DeepSeek API Key")
def run(no_cache: bool, api_key: str):
    """运行完整流水线，生成今日AI分析日报"""
    if api_key:
        import os
        os.environ["DEEPSEEK_API_KEY"] = api_key

    from .pipeline import Pipeline

    pipeline = Pipeline(use_cache=not no_cache)
    insight = pipeline.run()

    # 打印报告摘要
    report = insight.report
    click.echo("\n" + "=" * 60)
    click.echo(f"📋 日报摘要 - {insight.date}")
    click.echo("=" * 60)

    click.echo(f"\n🔥 热点事件 Top {len(report.hot_events)}:")
    for event in report.hot_events:
        click.echo(f"  #{event.rank} {event.title}")

    click.echo(f"\n📝 深度分析: {len(report.deep_analyses)} 篇")
    for analysis in report.deep_analyses:
        click.echo(f"  - {analysis.event_title}")

    click.echo(f"\n🔮 趋势判断: {len(report.trends)} 条")
    for trend in report.trends:
        click.echo(f"  - [{trend.direction}] {trend.description[:60]}...")

    click.echo(f"\n⚠️ 风险/机会: {len(report.risks_opportunities)} 个")
    for item in report.risks_opportunities:
        icon = "🔴" if item.type == "risk" else "🟢"
        click.echo(f"  {icon} {item.title}")

    click.echo("\n" + "=" * 60)
    click.echo("✅ 完成！查看 output/ 目录获取完整日报和图表")


@cli.command()
@click.option("--api-key", envvar="DEEPSEEK_API_KEY", help="DeepSeek API Key")
def collect_only(api_key: str):
    """仅采集数据，不做分析和报告生成"""
    if api_key:
        import os
        os.environ["DEEPSEEK_API_KEY"] = api_key

    from .collector import NewsCollector

    collector = NewsCollector()
    items = collector.collect_all()
    collector.save_raw()

    click.echo(f"\n✅ 采集完成，共 {len(items)} 条数据")
    click.echo(f"数据已保存到 data/raw_news.json")


@cli.command()
def show_outputs():
    """显示已生成的输出文件"""
    output_dir = Path(__file__).parent / "output"
    if not output_dir.exists():
        click.echo("没有找到输出文件，请先运行 run 命令")
        return

    files = sorted(output_dir.iterdir(), key=lambda f: f.stat().st_mtime, reverse=True)
    if not files:
        click.echo("output/ 目录为空")
        return

    click.echo("📂 输出文件：")
    for f in files:
        size = f.stat().st_size
        if size < 1024:
            size_str = f"{size}B"
        elif size < 1024 * 1024:
            size_str = f"{size / 1024:.1f}KB"
        else:
            size_str = f"{size / 1024 / 1024:.1f}MB"
        click.echo(f"  {f.name} ({size_str})")


if __name__ == "__main__":
    cli()
