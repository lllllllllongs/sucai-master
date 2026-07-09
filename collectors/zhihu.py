# -*- coding: utf-8 -*-
"""知乎采集器 — 4入口: 模板问题 + 热榜过滤 + 话题广场 + 盐选专栏"""

import httpx, re
from typing import Optional

from . import BaseCollector
import config
import settings_bridge
from terminal_ui import ui


class ZhihuCollector(BaseCollector):
    platform = "zhihu"
    host = "https://www.zhihu.com"

    def __init__(self, cookie: str = "", on_item=None, on_entry=None):
        super().__init__(cookie, on_item, on_entry)
        self.cfg = config.ZHIHU_CONFIG

    @staticmethod
    def _to_web_url(url: str) -> str:
        if not url:
            return ""
        return url.replace("api.zhihu.com", "www.zhihu.com")

    async def collect(self) -> list[dict]:
        self.cfg = await settings_bridge.get_platform_config("zhihu")
        results = []
        async with httpx.AsyncClient(timeout=30) as client:
            if self.cfg["questions"]["enabled"]:
                r = await self._collect_questions(client)
                results.extend(r)
                ui.entry_done("zhihu", "模板问题", len(r), self._entry_new_count())

            if self.cfg["hot_list"]["enabled"]:
                r = await self._collect_hot(client)
                results.extend(r)
                ui.entry_done("zhihu", "热榜过滤", len(r), self._entry_new_count())

            if self.cfg["topics"]["enabled"]:
                r = await self._collect_topics(client)
                results.extend(r)
                ui.entry_done("zhihu", "话题广场", len(r), self._entry_new_count())

            if self.cfg["yanxuan"]["enabled"] and self.cookie:
                r = await self._collect_yanxuan(client)
                results.extend(r)
                ui.entry_done("zhihu", "盐选专栏", len(r), self._entry_new_count())

        return results

    async def _collect_questions(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        q_cfg = self.cfg["questions"]
        max_items = q_cfg["max_items"]
        min_len = q_cfg["min_text_length"]
        self._start_entry("模板问题", max_items)

        for keyword in q_cfg["templates"]:
            if len(items) >= max_items:
                break
            try:
                resp = await client.get(
                    f"{self.host}/api/v4/search_v3",
                    params={"t": "general", "q": keyword, "correction": 1, "offset": 0, "limit": 20,
                            "lc_idx": 0, "show_all_topics": 0, "search_source": "Normal"},
                    headers=self._default_headers(),
                )
                data = resp.json()
                for c in data.get("data", []):
                    if len(items) >= max_items:
                        break
                    obj = c.get("object", {})
                    if c.get("type") != "search_result":
                        continue
                    title = obj.get("title", "")
                    excerpt = re.sub(r"<[^>]+>", "", obj.get("excerpt", ""))
                    if len(excerpt) >= min_len:
                        item = self._make_raw_item(
                            content_id=f"zh_{obj.get('id', '')}",
                            title=title[:100], content=excerpt,
                            author=obj.get("author", {}).get("name", ""),
                            url=self._to_web_url(obj.get("url", "")),
                            source_type="question_search",
                            source_keyword=keyword,
                            hot_metrics={"voteup": obj.get("voteup_count", 0), "comment": obj.get("comment_count", 0)},
                        )
                        items.append(item)
                        self._emit_item(item["title"], len(item["content"]), item.get("hot_metrics"))
            except Exception as e:
                ui.warn(f"提问 '{keyword}': {e}")
            await self._sleep(2)
        return items

    async def _collect_hot(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        hl_cfg = self.cfg["hot_list"]
        max_items = hl_cfg["max_items"]
        filter_words = hl_cfg["filter_keywords"]
        self._start_entry("热榜过滤", max_items)

        try:
            resp = await client.get(
                f"{self.host}/api/v3/feed/topstory/hot-lists/total",
                params={"limit": 50, "desktop": "true"},
                headers=self._default_headers(),
            )
            data = resp.json()
            for item_data in data.get("data", []):
                if len(items) >= max_items:
                    break
                target = item_data.get("target", {})
                title = target.get("title", "")
                if any(w in title for w in filter_words):
                    item = self._make_raw_item(
                        content_id=f"zh_hot_{target.get('id', '')}",
                        title=title[:100],
                        content=target.get("excerpt", title)[:300],
                        url=self._to_web_url(target.get("url", "")),
                        source_type="hot_list",
                        source_keyword="热榜情感过滤",
                        hot_metrics={"heat": item_data.get("detail_text", "")},
                    )
                    items.append(item)
                    self._emit_item(item["title"], len(item["content"]), item.get("hot_metrics"))
        except Exception as e:
            ui.warn(f"热榜: {e}")
        return items

    async def _collect_topics(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        tp_cfg = self.cfg["topics"]
        max_items = tp_cfg["max_items"]
        self._start_entry("话题广场", max_items)

        for tid in tp_cfg["topic_ids"]:
            if len(items) >= max_items:
                break
            try:
                resp = await client.get(
                    f"{self.host}/api/v4/topics/{tid}/feeds/essence",
                    params={"limit": 10, "offset": 0},
                    headers=self._default_headers(),
                )
                data = resp.json()
                for obj in data.get("data", []):
                    if len(items) >= max_items:
                        break
                    target = obj.get("target", {})
                    title = target.get("title", "")
                    content = target.get("excerpt", "")
                    if title:
                        item = self._make_raw_item(
                            content_id=f"zh_topic_{target.get('id', '')}",
                            title=title[:100],
                            content=re.sub(r"<[^>]+>", "", content)[:300],
                            url=self._to_web_url(target.get("url", "")),
                            source_type="topic",
                            source_keyword=f"topic:{tid}",
                            hot_metrics={"voteup": target.get("voteup_count", 0)},
                        )
                        items.append(item)
                        self._emit_item(item["title"], len(item["content"]), item.get("hot_metrics"))
            except Exception as e:
                ui.warn(f"话题 tid={tid}: {e}")
            await self._sleep(2)
        return items

    async def _collect_yanxuan(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        max_items = self.cfg["yanxuan"]["max_items"]
        self._start_entry("盐选专栏", max_items)

        try:
            resp = await client.get(
                f"{self.host}/api/v4/market/theme/recommendation",
                params={"limit": max_items},
                headers=self._default_headers(),
            )
            data = resp.json()
            for obj in data.get("data", [])[:max_items]:
                title = obj.get("title", "")
                desc = obj.get("description", "")
                if title:
                    item = self._make_raw_item(
                        content_id=f"zh_yanxuan_{obj.get('id', '')}",
                        title=title[:100], content=desc[:300],
                        url=self._to_web_url(obj.get("url", "")),
                        source_type="yanxuan",
                        source_keyword="盐选推荐",
                    )
                    items.append(item)
                    self._emit_item(item["title"], len(item["content"]))
        except Exception as e:
            ui.warn(f"盐选: {e}")
        return items[:max_items]
