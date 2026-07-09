# -*- coding: utf-8 -*-
"""央视网社会新闻采集器 — JSONP分页 + 本地关键词过滤"""

import httpx, re, json
from typing import Optional
from urllib.parse import urljoin

from . import BaseCollector
import config
import settings_bridge
from terminal_ui import ui


class CctvNewsCollector(BaseCollector):
    platform = "cctv_news"
    host = "https://news.cctv.com"
    api_template = "https://news.cctv.com/2019/07/gaiban/cmsdatainterface/page/society_{page}.jsonp?cb=society"

    def __init__(self, cookie: str = "", on_item=None, on_entry=None):
        super().__init__(cookie, on_item, on_entry)
        self.cfg = config.CCTV_NEWS_CONFIG

    async def collect(self) -> list[dict]:
        self.cfg = await settings_bridge.get_platform_config("cctv_news")
        results = []
        async with httpx.AsyncClient(timeout=30) as client:
            if self.cfg["keywords"]["enabled"]:
                r = await self._collect_keywords(client)
                results.extend(r)
                ui.entry_done("cctv_news", "关键词过滤", len(r), self._entry_new_count())
        return results

    async def _collect_keywords(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        kw_cfg = self.cfg["keywords"]
        max_items = kw_cfg["max_items"]
        min_len = kw_cfg["min_text_length"]
        keywords = kw_cfg["keywords"]
        self._start_entry("关键词过滤", max_items)

        page = 1
        while len(items) < max_items:
            try:
                articles = await self._fetch_page(client, page)
                if not articles:
                    break

                for article in articles:
                    if len(items) >= max_items:
                        break
                    title = (article.get("title") or "").strip()
                    brief = (article.get("brief") or "").strip()
                    full_text = title + " " + brief

                    matched_kw = next((kw for kw in keywords if kw in full_text), None)
                    if not matched_kw:
                        continue
                    if len(full_text) < min_len:
                        continue

                    url = article.get("url", "")
                    if url and not url.startswith("http"):
                        url = urljoin(self.host, url)

                    item = self._make_raw_item(
                        content_id=f"cctv_news_{article.get('id', page * 1000 + len(items))}",
                        title=title[:100],
                        content=brief[:500] if brief else title[:500],
                        author=article.get("source", "央视网"),
                        url=url or "",
                        source_type="keyword_filter",
                        source_keyword=matched_kw,
                        hot_metrics={"publish_time": article.get("focus_date", "")},
                    )
                    items.append(item)
                    self._emit_item(title, len(full_text), {"time": article.get("focus_date", "")})

                page += 1
                if page > 20:
                    break
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 404:
                    break
                ui.warn(f"第{page}页请求失败: {e}")
                break
            except Exception as e:
                ui.warn(f"第{page}页请求失败: {e}")
                break
            await self._sleep(1)

        return items[:max_items]

    async def _fetch_page(self, client: httpx.AsyncClient, page: int) -> list[dict]:
        url = self.api_template.format(page=page)
        resp = await client.get(url, headers=self._default_headers())
        resp.raise_for_status()
        text = resp.text

        jsonp_match = re.search(r"society\s*\((.+)\)\s*;?\s*$", text, re.DOTALL)
        json_str = jsonp_match.group(1) if jsonp_match else text
        data = json.loads(json_str)

        if isinstance(data, dict):
            inner = data.get("data", data)
            if isinstance(inner, dict):
                return inner.get("list", [])
            if isinstance(inner, list):
                return inner
        if isinstance(data, list):
            return data
        return []