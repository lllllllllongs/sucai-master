# -*- coding: utf-8 -*-
"""采集器基类 — 支持终端UI回调"""

from abc import ABC, abstractmethod
from typing import Optional, Callable
import asyncio
import random


class BaseCollector(ABC):
    platform: str = "unknown"

    def __init__(self, cookie: str = "", on_item: Optional[Callable] = None, on_entry: Optional[Callable] = None):
        self.cookie = cookie
        self.on_item = on_item      # (platform, idx, title, content_len, hot_metrics, duplicate) -> None
        self.on_entry = on_entry    # (platform, entry_name, total) -> None
        self._entry_item_idx = 0
        self._entry_total_new = 0

    @abstractmethod
    async def collect(self) -> list[dict]:
        """返回 RawItem 列表"""
        pass

    async def _sleep(self, base: float = 2.0):
        await asyncio.sleep(base + random.uniform(0, base))

    def _start_entry(self, entry_name: str, total: int):
        self._entry_item_idx = 0
        self._entry_total_new = 0
        if self.on_entry:
            self.on_entry(self.platform, entry_name, total)

    def _emit_item(self, title: str, content_len: int, hot_metrics: dict = None, duplicate: bool = False):
        self._entry_item_idx += 1
        if not duplicate:
            self._entry_total_new += 1
        if self.on_item:
            self.on_item(self.platform, self._entry_item_idx, title, content_len, hot_metrics, duplicate)

    def _entry_new_count(self) -> int:
        return self._entry_total_new

    def _make_raw_item(self, content_id: str, title: str, content: str,
                       author: str = "", url: str = "",
                       source_type: str = "search", source_keyword: str = "",
                       hot_metrics: Optional[dict] = None) -> dict:
        return {
            "platform": self.platform,
            "source_type": source_type,
            "source_keyword": source_keyword,
            "content_id": str(content_id),
            "title": title or "",
            "content": content or "",
            "author": author or "",
            "url": url or "",
            "hot_metrics": hot_metrics or {},
        }

    def _default_headers(self) -> dict:
        h = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/128.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
        }
        if self.cookie:
            h["Cookie"] = self.cookie
        return h
