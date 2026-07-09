# -*- coding: utf-8 -*-
"""B站采集器 — 3入口: 分区标签 + 每周必看 + UP主监控"""

import httpx, re
from typing import Optional

from . import BaseCollector
import config
import settings_bridge
from terminal_ui import ui


class BilibiliCollector(BaseCollector):
    platform = "bilibili"
    host = "https://api.bilibili.com"

    def __init__(self, cookie: str = "", on_item=None, on_entry=None):
        super().__init__(cookie, on_item, on_entry)
        self.cfg = config.BILIBILI_CONFIG

    async def collect(self) -> list[dict]:
        self.cfg = await settings_bridge.get_platform_config("bilibili")
        results = []
        async with httpx.AsyncClient(timeout=30) as client:
            if self.cfg["tags"]["enabled"]:
                r = await self._collect_tags(client)
                results.extend(r)
                ui.entry_done("bilibili", "标签搜索", len(r), self._entry_new_count())

            if self.cfg["weekly"]["enabled"]:
                r = await self._collect_weekly(client)
                results.extend(r)
                ui.entry_done("bilibili", "每周必看", len(r), self._entry_new_count())

            if self.cfg["creators"]["enabled"]:
                r = await self._collect_creators(client)
                results.extend(r)
                ui.entry_done("bilibili", "UP主监控", len(r), self._entry_new_count())

        return results

    async def _collect_tags(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        tag_cfg = self.cfg["tags"]
        max_items = tag_cfg["max_items"]
        min_len = tag_cfg["min_title_length"]
        self._start_entry("标签搜索", max_items)

        for tag in tag_cfg["tags"]:
            if len(items) >= max_items:
                break
            for page in range(1, 4):
                if len(items) >= max_items:
                    break
                try:
                    resp = await client.get(
                        f"{self.host}/x/web-interface/search/type",
                        params={"search_type": "video", "keyword": tag, "page": page, "page_size": 20},
                        headers=self._default_headers(),
                    )
                    data = resp.json()
                    if data.get("code") != 0:
                        break
                    for video in data.get("data", {}).get("result", []):
                        if len(items) >= max_items:
                            break
                        title = re.sub(r"<[^>]+>", "", video.get("title", ""))
                        if len(title) < min_len:
                            continue
                        item = self._make_raw_item(
                            content_id=f"bili_{video.get('aid', video.get('bvid', ''))}",
                            title=title[:100],
                            content=f"{title}\n{video.get('description', '')}"[:500],
                            author=video.get("author", ""),
                            url=video.get("arcurl", f"https://www.bilibili.com/video/{video.get('bvid', '')}"),
                            source_type="tag_search",
                            source_keyword=tag,
                            hot_metrics={
                                "play": video.get("play", 0),
                                "danmaku": video.get("video_review", 0),
                                "favorites": video.get("favorites", 0),
                            },
                        )
                        items.append(item)
                        self._emit_item(item["title"], len(item["content"]), item.get("hot_metrics"))
                except Exception as e:
                    ui.warn(f"标签 '{tag}' p{page}: {e}")
                    break
                await self._sleep(2)
        return items

    async def _collect_weekly(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        max_items = self.cfg["weekly"]["max_items"]
        self._start_entry("每周必看", max_items)

        try:
            resp = await client.get(
                f"{self.host}/x/web-interface/popular/series/one",
                params={"number": 1},
                headers=self._default_headers(),
            )
            data = resp.json()
            if data.get("code") != 0:
                ui.warn("每周必看: 获取期号失败")
                return items

            series_data = data.get("data", {})
            series_number = series_data.get("number", 0)
            if not series_number:
                return items

            resp2 = await client.get(
                f"{self.host}/x/web-interface/popular/series/one",
                params={"number": series_number},
                headers=self._default_headers(),
            )
            data2 = resp2.json()
            emotion_words = ["感动", "泪目", "温暖", "励志", "人生", "故事", "真实", "英雄"]
            for video in data2.get("data", {}).get("list", [])[:max_items]:
                title = re.sub(r"<[^>]+>", "", video.get("title", ""))
                if not any(w in title for w in emotion_words):
                    continue
                item = self._make_raw_item(
                    content_id=f"bili_weekly_{video.get('aid', video.get('bvid', ''))}",
                    title=title[:100],
                    content=video.get("desc", title)[:300],
                    author=video.get("owner", {}).get("name", ""),
                    url=f"https://www.bilibili.com/video/{video.get('bvid', '')}",
                    source_type="weekly",
                    source_keyword=f"每周必看#{series_number}",
                    hot_metrics={"play": video.get("stat", {}).get("view", 0)},
                )
                items.append(item)
                self._emit_item(item["title"], len(item["content"]), item.get("hot_metrics"))
        except Exception as e:
            ui.warn(f"每周必看: {e}")
        return items[:max_items]

    async def _collect_creators(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        cr_cfg = self.cfg["creators"]
        max_items = cr_cfg["max_items"]
        self._start_entry("UP主监控", max_items)

        for uid in cr_cfg["creator_ids"]:
            if len(items) >= max_items:
                break
            try:
                resp = await client.get(
                    f"{self.host}/x/space/wbi/arc/search",
                    params={"mid": uid, "ps": 10, "pn": 1},
                    headers=self._default_headers(),
                )
                data = resp.json()
                for video in data.get("data", {}).get("list", {}).get("vlist", [])[:5]:
                    item = self._make_raw_item(
                        content_id=f"bili_up_{video.get('aid', video.get('bvid', ''))}",
                        title=video.get("title", "")[:100],
                        content=video.get("description", "")[:300],
                        author=video.get("author", ""),
                        url=f"https://www.bilibili.com/video/{video.get('bvid', '')}",
                        source_type="creator",
                        source_keyword=f"uid:{uid}",
                        hot_metrics={"play": video.get("play", 0)},
                    )
                    items.append(item)
                    self._emit_item(item["title"], len(item["content"]), item.get("hot_metrics"))
            except Exception as e:
                ui.warn(f"UP主 uid={uid}: {e}")
            await self._sleep(3)
        return items[:max_items]
