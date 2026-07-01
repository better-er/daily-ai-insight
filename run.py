#!/usr/bin/env python3
"""
AI 舆情分析日报系统 - 入口脚本

使用方式：
  uv run run.py --help
  uv run run.py run
  uv run run.py run --no-cache
  uv run run.py collect-only

环境变量：
  DEEPSEEK_API_KEY: DeepSeek API Key（可选，不配置则使用规则引擎降级）
"""

from daily_insight.cli import cli

if __name__ == "__main__":
    cli()
