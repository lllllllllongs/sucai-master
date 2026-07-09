# -*- coding: utf-8 -*-
"""微博采集器 — 4入口: 话题广场 + 关键词搜索 + 大V监控 + 热搜过滤"""

import httpx, re, asyncio
from typing import Optional
from urllib.parse import quote

from . import BaseCollector
import config
import settings_bridge
from terminal_ui import ui


class WeiboCollector(BaseCollector):
    platform = "weibo"
    host = "https://m.weibo.cn"

    def __init__(self, cookie: str = "", on_item=None, on_entry=None):
        super().__init__(cookie, on_item, on_entry)
        self.cfg = config.WEIBO_CONFIG

    async def collect(self) -> list[dict]:
        self.cfg = await settings_bridge.get_platform_config("weibo")
        results = []
        async with httpx.AsyncClient(timeout=30) as client:
            if self.cfg["topics"]["enabled"]:
                r = await self._collect_topics(client)
                results.extend(r)
                ui.entry_done("weibo", "话题广场", len(r), self._entry_new_count())

            if self.cfg["keywords"]["enabled"]:
                r = await self._collect_keywords(client)
                results.extend(r)
                ui.entry_done("weibo", "关键词搜索", len(r), self._entry_new_count())

            if self.cfg["creators"]["enabled"] and self.cookie:
                r = await self._collect_creators(client)
                results.extend(r)
                ui.entry_done("weibo", "大V监控", len(r), self._entry_new_count())

            if self.cfg["hot_search"]["enabled"]:
                r = await self._collect_hot_search(client)
                results.extend(r)
                ui.entry_done("weibo", "热搜过滤", len(r), self._entry_new_count())

        return results

    # ---------- 入口1: 话题广场 ----------

    async def _collect_topics(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        max_items = self.cfg["topics"]["max_items"]
        self._start_entry("话题广场", max_items)

        for topic_name in self.cfg["topics"]["topics"]:
            if len(items) >= max_items:
                break
            try:
                containerid = f"100103type=1&q={quote(topic_name)}"
                resp = await client.get(
                    f"{self.host}/api/container/getIndex",
                    params={"containerid": containerid, "page_type": "searchall", "page": 1},
                    headers=self._default_headers(),
                )
                data = resp.json()
                if data.get("ok") != 1:
                    continue
                cards = data.get("data", {}).get("cards", [])
                for card in cards:
                    if len(items) >= max_items:
                        break
                    item = self._parse_card(card, source_type="topic", keyword=topic_name)
                    if item:
                        items.append(item)
                        self._emit_item(item["title"], len(item["content"]), item.get("hot_metrics"))
            except Exception as e:
                ui.warn(f"话题 '{topic_name}': {e}")
            await self._sleep(2)
        return items

    # ---------- 入口2: 关键词搜索 ----------

    async def _collect_keywords(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        kw_cfg = self.cfg["keywords"]
        max_items = kw_cfg["max_items"]
        min_len = kw_cfg["min_text_length"]
        self._start_entry("关键词搜索", max_items)

        for keyword in kw_cfg["keywords"]:
            if len(items) >= max_items:
                break
            for page in range(1, 4):
                if len(items) >= max_items:
                    break
                try:
                    containerid = f"100103type=1&q={quote(keyword)}"
                    resp = await client.get(
                        f"{self.host}/api/container/getIndex",
                        params={"containerid": containerid, "page_type": "searchall", "page": page},
                        headers=self._default_headers(),
                    )
                    data = resp.json()
                    if data.get("ok") != 1:
                        break
                    cards = data.get("data", {}).get("cards", [])
                    for card in cards:
                        if len(items) >= max_items:
                            break
                        item = self._parse_card(card, source_type="search", keyword=keyword, min_text_len=min_len)
                        if item:
                            items.append(item)
                            self._emit_item(item["title"], len(item["content"]), item.get("hot_metrics"))
                    if len(cards) < 10:
                        break
                except Exception as e:
                    ui.warn(f"关键词 '{keyword}' p{page}: {e}")
                    break
                await self._sleep(2)
        return items

    # ---------- 入口3: 大V监控 ----------

    async def _collect_creators(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        max_items = self.cfg["creators"]["max_items"]
        self._start_entry("大V监控", max_items)

        for uid in self.cfg["creators"]["creator_ids"]:
            if len(items) >= max_items:
                break
            try:
                containerid = f"100505{uid}"
                resp = await client.get(
                    f"{self.host}/api/container/getIndex",
                    params={"type": "uid", "value": uid, "containerid": containerid},
                    headers=self._default_headers(),
                )
                data = resp.json()
                if data.get("ok") != 1:
                    continue
                cards = data.get("data", {}).get("cards", [])
                for card in cards[:max_items]:
                    item = self._parse_card(card, source_type="creator", keyword=f"uid:{uid}")
                    if item:
                        items.append(item)
                        self._emit_item(item["title"], len(item["content"]), item.get("hot_metrics"))
            except Exception as e:
                ui.warn(f"大V uid={uid}: {e}")
            await self._sleep(3)
        return items[:max_items]

    # ---------- 入口4: 热搜过滤 ----------

    async def _collect_hot_search(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        hs_cfg = self.cfg["hot_search"]
        max_items = hs_cfg["max_items"]
        filter_words = hs_cfg["filter_keywords"]
        self._start_entry("热搜过滤", max_items)

        try:
            resp = await client.get(
                f"{self.host}/api/container/getIndex",
                params={"containerid": "106003type=25&t=3&disable_hot=1&filter_type=realtimehot"},
                headers=self._default_headers(),
            )
            data = resp.json()
            cards = data.get("data", {}).get("cards", [])
            for card in cards:
                if len(items) >= max_items:
                    break
                card_group = card.get("card_group", [])
                for g in card_group:
                    if len(items) >= max_items:
                        break
                    title = g.get("title", "")
                    if any(w in title for w in filter_words):
                        item = self._make_raw_item(
                            content_id=f"wb_hot_{g.get('mid', '')}",
                            title=title[:100],
                            content=title,
                            url=g.get("scheme", ""),
                            source_type="hot_search",
                            source_keyword="热搜情感过滤",
                            hot_metrics={"heat": g.get("heat", 0)},
                        )
                        items.append(item)
                        self._emit_item(item["title"], len(item["content"]), item.get("hot_metrics"))
        except Exception as e:
            ui.warn(f"热搜: {e}")
        return items

    # ---------- 公共解析 ----------

    def _parse_card(self, card: dict, source_type: str, keyword: str, min_text_len: int = 30) -> Optional[dict]:
        if card.get("card_type") == 9:
            return self._parse_mblog(card.get("mblog", {}), source_type, keyword, min_text_len)
        for g in card.get("card_group", []):
            if g.get("card_type") == 9:
                return self._parse_mblog(g.get("mblog", {}), source_type, keyword, min_text_len)
        return None

    def _parse_mblog(self, mblog: dict, source_type: str, keyword: str, min_text_len: int) -> Optional[dict]:
        if not mblog:
            return None
        text = re.sub(r"<[^>]+>", "", mblog.get("text", ""))
        if len(text) < min_text_len:
            return None
        user = mblog.get("user", {})
        mid = mblog.get("id", "")
        return self._make_raw_item(
            content_id=f"wb_{mid}",
            title=text[:80],
            content=text,
            author=user.get("screen_name", ""),
            url=f"https://m.weibo.cn/detail/{mid}" if mid else "",
            source_type=source_type,
            source_keyword=keyword,
            hot_metrics={
                "reposts": mblog.get("reposts_count", 0),
                "comments": mblog.get("comments_count", 0),
                "attitudes": mblog.get("attitudes_count", 0),
            },
        )
