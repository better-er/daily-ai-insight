"""
数据采集模块

数据源选择理由：
1. Hacker News: 高质量技术社区，AI相关讨论活跃，更新频率高
2. TechCrunch RSS: 权威科技媒体的AI分类RSS（API已403，改用RSS）
3. The Verge RSS: 知名科技媒体，AI报道覆盖面广
4. arXiv AI: 最新AI学术论文预印本，追踪前沿研究
5. GitHub Trending: 开源AI项目趋势
6. Hacker News 热榜: 补充HN中高分的AI文章

中英文混合覆盖，兼顾国际动态。
"""

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
import xml.etree.ElementTree as ET

import feedparser
import httpx
from loguru import logger

from .schema import Category, NewsItem, Sentiment

DATA_DIR = Path(__file__).parent / "data"


def _make_id(url: str, title: str) -> str:
    """生成唯一ID"""
    raw = f"{url}|{title}"
    return hashlib.md5(raw.encode()).hexdigest()[:12]


class NewsCollector:
    """新闻采集器"""

    def __init__(self):
        self.client = httpx.Client(timeout=30, follow_redirects=True)
        self._raw_items: list[dict] = []

    def collect_all(self) -> list[dict]:
        """采集所有数据源，返回原始数据列表"""
        self._raw_items = []

        sources = [
            ("hacker_news", self._fetch_hacker_news),
            ("hacker_news_top", self._fetch_hacker_news_top),
            ("techcrunch_rss", self._fetch_techcrunch_rss),
            ("google_news_rss", self._fetch_google_news_rss),
            ("arxiv_ai", self._fetch_arxiv_ai),
            ("arxiv_lg", self._fetch_arxiv_lg),
            ("github_trending", self._fetch_github_trending),
        ]

        for name, fetcher in sources:
            try:
                items = fetcher()
                for item in items:
                    item["_source_collector"] = name
                self._raw_items.extend(items)
                logger.success(f"采集 [{name}] 成功，获取 {len(items)} 条")
            except Exception as e:
                logger.error(f"采集 [{name}] 失败: {e}")

        # 去重（基于标题相似度简单去重）
        seen_titles = set()
        unique_items = []
        for item in self._raw_items:
            title_lower = item.get("title", "").lower().strip()
            if title_lower and title_lower not in seen_titles:
                seen_titles.add(title_lower)
                unique_items.append(item)

        self._raw_items = unique_items
        logger.info(f"去重后共 {len(self._raw_items)} 条原始数据")
        return self._raw_items

    def save_raw(self, filename: str = "raw_news.json"):
        """保存原始数据到文件"""
        path = DATA_DIR / filename
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self._raw_items, f, ensure_ascii=False, indent=2, default=str)
        logger.info(f"原始数据已保存到 {path}")

    def load_raw(self, filename: str = "raw_news.json") -> list[dict]:
        """从文件加载原始数据"""
        path = DATA_DIR / filename
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    # ---- 各数据源采集方法 ----

    def _fetch_hacker_news(self) -> list[dict]:
        """采集 Hacker News AI相关（按日期排序）"""
        url = "https://hn.algolia.com/api/v1/search_by_date"
        params = {
            "query": "AI",
            "tags": "story",
            "hitsPerPage": 20,
            "numericFilters": f"created_at_i>{(time.time() - 86400 * 3)}",
        }
        resp = self.client.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()
        items = []
        for hit in data.get("hits", []):
            items.append({
                "title": hit.get("title", ""),
                "url": hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID', '')}",
                "summary": hit.get("story_text", "") or "",
                "source": "Hacker News",
                "source_type": "aggregator",
                "published_at": datetime.fromtimestamp(
                    hit.get("created_at_i", time.time()), tz=timezone.utc
                ).isoformat(),
                "points": hit.get("points", 0),
            })
        return items

    def _fetch_hacker_news_top(self) -> list[dict]:
        """采集 Hacker News 当前热榜（高分AI文章，最近7天）"""
        items = []
        # HN Algolia search 接口用 points>0 配合 tag filter 获取 AI 相关高分文章
        for query in ["AI", "LLM", "GPT"]:
            url = "https://hn.algolia.com/api/v1/search"
            params = {
                "query": query,
                "tags": "story",
                "hitsPerPage": 5,
            }
            resp = self.client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
            for hit in data.get("hits", []):
                items.append({
                    "title": hit.get("title", ""),
                    "url": hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID', '')}",
                    "summary": hit.get("story_text", "") or "",
                    "source": "Hacker News Top",
                    "source_type": "aggregator",
                    "published_at": datetime.fromtimestamp(
                        hit.get("created_at_i", time.time()), tz=timezone.utc
                    ).isoformat(),
                    "points": hit.get("points", 0),
                })
        return items

    def _fetch_techcrunch_rss(self) -> list[dict]:
        """采集 TechCrunch AI分类 RSS"""
        url = "https://techcrunch.com/category/artificial-intelligence/feed/"
        resp = self.client.get(url)
        resp.raise_for_status()
        feed = feedparser.parse(resp.text)
        items = []
        for entry in feed.entries[:15]:
            items.append({
                "title": entry.get("title", ""),
                "url": entry.get("link", ""),
                "summary": (entry.get("summary", "") or "")[:800],
                "source": "TechCrunch",
                "source_type": "media",
                "published_at": (entry.get("published", "") or ""),
            })
        return items

    def _fetch_google_news_rss(self) -> list[dict]:
        """采集 Google News AI 相关新闻 RSS"""
        url = "https://news.google.com/rss/search"
        params = {"q": "AI OR artificial intelligence", "hl": "en-US", "gl": "US", "ceid": "US:en"}
        resp = self.client.get(url, params=params)
        resp.raise_for_status()
        feed = feedparser.parse(resp.text)
        items = []
        for entry in feed.entries[:15]:
            items.append({
                "title": entry.get("title", ""),
                "url": entry.get("link", ""),
                "summary": (entry.get("summary", "") or "")[:600],
                "source": "Google News",
                "source_type": "aggregator",
                "published_at": (entry.get("published", "") or ""),
            })
        return items

    def _fetch_arxiv(self, cat: str, max_results: int = 10) -> list[dict]:
        """通用 arXiv 采集"""
        url = "http://export.arxiv.org/api/query"
        today = datetime.now(timezone.utc).strftime("%Y%m%d")
        # 过去7天
        from datetime import timedelta
        week_ago = (datetime.now(timezone.utc) - timedelta(days=14)).strftime("%Y%m%d")
        params = {
            "search_query": f"cat:{cat} AND submittedDate:[{week_ago}0000 TO {today}2359]",
            "sortBy": "submittedDate",
            "sortOrder": "descending",
            "max_results": max_results,
        }
        resp = self.client.get(url, params=params)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        items = []
        for entry in root.findall("a:entry", ns):
            title_el = entry.find("a:title", ns)
            summary_el = entry.find("a:summary", ns)
            published_el = entry.find("a:published", ns)
            link_el = entry.find("a:id", ns)
            items.append({
                "title": (title_el.text or "").replace("\n", " ").strip() if title_el is not None else "",
                "url": (link_el.text or "").strip() if link_el is not None else "",
                "summary": (summary_el.text or "").strip()[:800] if summary_el is not None else "",
                "source": "arXiv",
                "source_type": "official",
                "published_at": (published_el.text or "").strip() if published_el is not None else "",
            })
        return items

    def _fetch_arxiv_ai(self) -> list[dict]:
        """采集 arXiv cs.AI 最新论文"""
        return self._fetch_arxiv("cs.AI", 10)

    def _fetch_arxiv_lg(self) -> list[dict]:
        """采集 arXiv cs.LG（机器学习）最新论文"""
        return self._fetch_arxiv("cs.LG", 10)

    def _fetch_github_trending(self) -> list[dict]:
        """采集 GitHub Trending AI 相关仓库"""
        url = "https://api.github.com/search/repositories"
        params = {
            "q": "AI OR artificial-intelligence OR machine-learning created:>2026-06-15",
            "sort": "stars",
            "order": "desc",
            "per_page": 15,
        }
        headers = {"Accept": "application/vnd.github.v3+json"}
        resp = self.client.get(url, params=params, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        items = []
        for repo in data.get("items", []):
            items.append({
                "title": f"[GitHub] {repo.get('full_name', '')} - {repo.get('description', '') or ''}",
                "url": repo.get("html_url", ""),
                "summary": repo.get("description", "") or "",
                "source": "GitHub Trending",
                "source_type": "official",
                "published_at": repo.get("created_at", ""),
                "stars": repo.get("stargazers_count", 0),
            })
        return items


