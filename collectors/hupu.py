# -*- coding: utf-8 -*-
"""虎扑采集器 — 2入口: 步行街热帖 + 关键词搜索"""

import httpx, re
from lxml import etree

from . import BaseCollector
import config
import settings_bridge
from terminal_ui import ui


class HupuCollector(BaseCollector):
    platform = "hupu"
    host = "https://bbs.hupu.com"

    def __init__(self, cookie: str = "", on_item=None, on_entry=None):
        super().__init__(cookie, on_item, on_entry)
        self.cfg = config.HUPU_CONFIG

    async def collect(self) -> list[dict]:
        self.cfg = await settings_bridge.get_platform_config("hupu")
        results = []
        async with httpx.AsyncClient(timeout=30) as client:
            if self.cfg["bxj_hot"]["enabled"]:
                r = await self._collect_bxj_hot(client)
                results.extend(r)
                ui.entry_done("hupu", "步行街热帖", len(r), self._entry_new_count())

            if self.cfg["keywords"]["enabled"]:
                r = await self._collect_keywords(client)
                results.extend(r)
                ui.entry_done("hupu", "关键词搜索", len(r), self._entry_new_count())

        return results

    async def _collect_bxj_hot(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        bxj_cfg = self.cfg["bxj_hot"]
        max_items = bxj_cfg["max_items"]
        min_len = bxj_cfg["min_title_length"]
        self._start_entry("步行街热帖", max_items)

        try:
            headers = self._default_headers()
            headers["Accept"] = "text/html,application/xhtml+xml,*/*"
            resp = await client.get(f"{self.host}/bxj", headers=headers)
            tree = etree.HTML(resp.text)

            posts = tree.xpath('//li[contains(@class, "topic")] | //div[contains(@class, "list")]/ul/li')
            for post in posts[:max_items + 10]:
                if len(items) >= max_items:
                    break

                title_el = post.xpath('.//a[contains(@class, "title") or contains(@class, "truetit")]')
                if not title_el:
                    title_el = post.xpath(".//a[contains(@href, '/') and string-length(normalize-space(text()))>5]")
                if not title_el:
                    continue

                title = title_el[0].xpath("string()").strip()
                href = title_el[0].get("href", "")
                if len(title) < min_len:
                    continue

                url = f"{self.host}{href}" if href.startswith("/") else (href or "")
                if not url:
                    continue

                tid = ""
                tid_match = re.search(r"/(\d+)\.html", href)
                if tid_match:
                    tid = tid_match.group(1)

                content_el = post.xpath('.//div[contains(@class, "content") or contains(@class, "summary")]')
                content = content_el[0].xpath("string()").strip() if content_el else ""

                item = self._make_raw_item(
                    content_id=f"hupu_{tid}",
                    title=title[:100],
                    content=content[:300] or title,
                    url=url,
                    source_type="bxj_hot",
                    source_keyword="步行街热帖",
                )
                items.append(item)
                self._emit_item(item["title"], len(item["content"]))
        except Exception as e:
            ui.warn(f"步行街: {e}")
        return items[:max_items]

    async def _collect_keywords(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        kw_cfg = self.cfg["keywords"]
        max_items = kw_cfg["max_items"]
        min_len = kw_cfg["min_title_length"]
        self._start_entry("关键词搜索", max_items)

        headers = self._default_headers()
        headers["Accept"] = "text/html,application/xhtml+xml,*/*"

        for keyword in kw_cfg["keywords"]:
            if len(items) >= max_items:
                break
            try:
                resp = await client.get(
                    f"{self.host}/search",
                    params={"q": keyword},
                    headers=headers,
                )
                tree = etree.HTML(resp.text)
                posts = tree.xpath('//li[contains(@class, "topic")] | //div[contains(@class, "search-result")]//li')

                for post in posts[:15]:
                    if len(items) >= max_items:
                        break
                    title_el = post.xpath('.//a[contains(@class, "title")]')
                    if not title_el:
                        title_el = post.xpath(".//a[contains(@href, '/') and string-length(normalize-space(text()))>3]")
                    if not title_el:
                        continue

                    title = title_el[0].xpath("string()").strip()
                    href = title_el[0].get("href", "")
                    if len(title) < min_len:
                        continue

                    url = f"{self.host}{href}" if href.startswith("/") else (href or "")
                    if not url:
                        continue

                    tid = ""
                    tid_match = re.search(r"/(\d+)\.html", href)
                    if tid_match:
                        tid = tid_match.group(1)

                    item = self._make_raw_item(
                        content_id=f"hupu_{tid}",
                        title=title[:100],
                        content=title,
                        url=url,
                        source_type="keyword_search",
                        source_keyword=keyword,
                    )
                    items.append(item)
                    self._emit_item(item["title"], len(item["content"]))
            except Exception as e:
                ui.warn(f"关键词 '{keyword}': {e}")
            await self._sleep(2)
        return items[:max_items]
