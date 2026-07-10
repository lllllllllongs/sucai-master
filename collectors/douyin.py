# -*- coding: utf-8 -*-
"""抖音采集器 — 3入口: 关键词搜索 + 指定视频 + 创作者监控"""

import httpx, json, asyncio, traceback
from typing import Optional
from urllib.parse import urlencode, quote

from . import BaseCollector
from .douyin_sign import get_web_id, get_a_bogus, parse_video_info, parse_creator_info
import config
import settings_bridge
import db
from terminal_ui import ui


class DouyinCollector(BaseCollector):
    platform = "douyin"
    host = "https://www.douyin.com"

    def __init__(self, cookie: str = "", on_item=None, on_entry=None):
        super().__init__(cookie, on_item, on_entry)
        self.cfg = config.DOUYIN_CONFIG

    async def collect(self) -> list[dict]:
        self.cfg = await settings_bridge.get_platform_config("douyin")
        results = []
        async with httpx.AsyncClient(timeout=30) as client:
            if self.cfg["search"]["enabled"]:
                r = await self._collect_search(client)
                results.extend(r)
                ui.entry_done("douyin", "关键词搜索", len(r), self._entry_new_count())

            if self.cfg["detail"]["enabled"]:
                r = await self._collect_detail(client)
                results.extend(r)
                ui.entry_done("douyin", "指定视频", len(r), self._entry_new_count())

            if self.cfg["creator"]["enabled"] and self.cookie:
                r = await self._collect_creator(client)
                results.extend(r)
                ui.entry_done("douyin", "创作者监控", len(r), self._entry_new_count())

        return results

    # ==================== 入口1: 关键词搜索 ====================

    async def _collect_search(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        sr_cfg = self.cfg["search"]
        max_items = sr_cfg["max_items"]
        keywords = sr_cfg["keywords"]
        min_len = sr_cfg.get("min_text_length", 10)
        self._start_entry("关键词搜索", max_items)

        ms_token = await self._get_ms_token()

        for keyword in keywords:
            if len(items) >= max_items:
                break
            try:
                params = {
                    "device_platform": "webapp",
                    "aid": "6383",
                    "channel": "channel_pc_web",
                    "search_channel": "aweme_general",
                    "sort_type": 0,
                    "publish_time": 0,
                    "keyword": keyword,
                    "search_source": "tab_search",
                    "query_correct_type": "1",
                    "is_filter_search": "0",
                    "from_group_id": "7378810571505847586",
                    "offset": 0,
                    "count": "15",
                    "need_filter_settings": "1",
                    "list_type": "multi",
                    "version_code": "190600",
                    "version_name": "19.6.0",
                    "cookie_enabled": "true",
                    "screen_width": "1920",
                    "screen_height": "1080",
                    "browser_language": "zh-CN",
                    "browser_platform": "Win32",
                    "browser_name": "Chrome",
                    "browser_version": "131.0.0.0",
                    "browser_online": "true",
                    "engine_name": "Blink",
                    "engine_version": "131.0.0.0",
                    "os_name": "Windows",
                    "os_version": "10",
                    "cpu_core_num": "8",
                    "device_memory": "8",
                    "platform": "PC",
                    "webid": get_web_id(),
                    "msToken": ms_token,
                }
                # 搜索接口不需要 a_bogus（MediaCrawler 跳过此端点）
                headers = self._default_headers()
                headers["Referer"] = "https://www.douyin.com/"

                resp = await client.get(
                    f"{self.host}/aweme/v1/web/general/search/single/",
                    params=params,
                    headers=headers,
                )
                data = resp.json()
                if data.get("status_code") != 0:
                    ui.warn(f"搜索 '{keyword}': {data.get('status_msg', 'unknown')}")
                    continue

                # 解析抖音搜索结果（参考 MediaCrawler 结构）
                post_items = data.get("data")
                if not post_items or not isinstance(post_items, list):
                    ui.warn(f"搜索 '{keyword}': 无搜索结果")
                    continue

                for post_item in post_items:
                    if len(items) >= max_items:
                        break
                    # 提取 aweme_info（普通视频）或 aweme_mix_info（合集）
                    try:
                        aweme_info = post_item.get("aweme_info") or post_item.get("aweme_mix_info", {}).get("mix_items", [None])[0]
                    except (TypeError, IndexError):
                        aweme_info = None
                    if not aweme_info or not isinstance(aweme_info, dict):
                        continue
                    title = (aweme_info.get("desc") or "").strip()
                    if len(title) < min_len:
                        continue
                    aweme_id = aweme_info.get("aweme_id", "")
                    author = aweme_info.get("author", {}).get("nickname", "")
                    statistics = aweme_info.get("statistics", {})

                    item = self._make_raw_item(
                        content_id=f"dy_{aweme_id}",
                        title=title[:100],
                        content=title,
                        author=author,
                        url=f"https://www.douyin.com/video/{aweme_id}" if aweme_id else "",
                        source_type="search",
                        source_keyword=keyword,
                        hot_metrics={
                            "play": statistics.get("play_count", 0),
                            "digg": statistics.get("digg_count", 0),
                            "comment": statistics.get("comment_count", 0),
                            "share": statistics.get("share_count", 0),
                        },
                    )
                    items.append(item)
                    self._emit_item(title, len(title), item.get("hot_metrics"))

            except Exception as e:
                ui.warn(f"搜索 '{keyword}': {e}")
                traceback.print_exc()
            await self._sleep(2)

        return items[:max_items]

    # ==================== 入口2: 指定视频 ====================

    async def _collect_detail(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        dt_cfg = self.cfg["detail"]
        video_urls = dt_cfg.get("video_ids", [])
        if not video_urls:
            return items
        max_items = dt_cfg["max_items"]
        self._start_entry("指定视频", max_items)

        ms_token = await self._get_ms_token()
        ua = self._default_headers().get("User-Agent", "")

        for url in video_urls:
            if len(items) >= max_items:
                break
            try:
                video_info = parse_video_info(url)
                aweme_id = video_info.get("aweme_id", "")
                if not aweme_id:
                    ui.warn(f"视频解析失败: {url}")
                    continue

                params = {
                    "device_platform": "webapp",
                    "aid": "6383",
                    "channel": "channel_pc_web",
                    "aweme_id": aweme_id,
                    "version_code": "190600",
                    "version_name": "19.6.0",
                    "update_version_code": "170400",
                    "pc_client_type": "1",
                    "cookie_enabled": "true",
                    "screen_width": "1920",
                    "screen_height": "1080",
                    "browser_language": "zh-CN",
                    "browser_platform": "Win32",
                    "browser_name": "Chrome",
                    "browser_version": "131.0.0.0",
                    "browser_online": "true",
                    "engine_name": "Blink",
                    "engine_version": "131.0.0.0",
                    "os_name": "Windows",
                    "os_version": "10",
                    "cpu_core_num": "8",
                    "device_memory": "8",
                    "platform": "PC",
                    "webid": get_web_id(),
                    "msToken": ms_token,
                }
                # 计算 a_bogus
                uri = "/aweme/v1/web/aweme/detail/"
                a_bogus = get_a_bogus(uri, params, ua)
                params["a_bogus"] = a_bogus

                headers = self._default_headers()
                headers["Referer"] = f"https://www.douyin.com/video/{aweme_id}"

                resp = await client.get(
                    f"{self.host}/aweme/v1/web/aweme/detail/",
                    params=params,
                    headers=headers,
                )
                data = resp.json()
                aweme_detail = data.get("aweme_detail", {})
                if not aweme_detail:
                    ui.warn(f"视频 {aweme_id}: 未获取到详情")
                    continue

                title = (aweme_detail.get("desc") or "").strip()
                author = aweme_detail.get("author", {}).get("nickname", "")
                statistics = aweme_detail.get("statistics", {})

                item = self._make_raw_item(
                    content_id=f"dy_detail_{aweme_id}",
                    title=title[:100],
                    content=title,
                    author=author,
                    url=f"https://www.douyin.com/video/{aweme_id}",
                    source_type="detail",
                    source_keyword=url,
                    hot_metrics={
                        "play": statistics.get("play_count", 0),
                        "digg": statistics.get("digg_count", 0),
                        "comment": statistics.get("comment_count", 0),
                        "share": statistics.get("share_count", 0),
                    },
                )
                items.append(item)
                self._emit_item(title, len(title), item.get("hot_metrics"))

            except Exception as e:
                ui.warn(f"视频 '{url[:40]}': {e}")
            await self._sleep(1)

        return items[:max_items]

    # ==================== 入口3: 创作者监控 ====================

    async def _collect_creator(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        cr_cfg = self.cfg["creator"]
        creator_ids = cr_cfg.get("creator_ids", [])
        if not creator_ids:
            return items
        max_items = cr_cfg["max_items"]
        self._start_entry("创作者监控", max_items)

        ms_token = await self._get_ms_token()
        ua = self._default_headers().get("User-Agent", "")

        for cid in creator_ids:
            if len(items) >= max_items:
                break
            try:
                creator_info = parse_creator_info(cid)
                sec_user_id = creator_info.get("sec_user_id", "")
                if not sec_user_id:
                    ui.warn(f"创作者解析失败: {cid}")
                    continue

                params = {
                    "sec_user_id": sec_user_id,
                    "count": min(18, max_items - len(items)),
                    "max_cursor": "0",
                    "locate_query": "false",
                    "publish_video_strategy_type": "2",
                    "device_platform": "webapp",
                    "aid": "6383",
                    "channel": "channel_pc_web",
                    "version_code": "190600",
                    "version_name": "19.6.0",
                    "update_version_code": "170400",
                    "pc_client_type": "1",
                    "cookie_enabled": "true",
                    "screen_width": "1920",
                    "screen_height": "1080",
                    "browser_language": "zh-CN",
                    "browser_platform": "Win32",
                    "browser_name": "Chrome",
                    "browser_version": "131.0.0.0",
                    "browser_online": "true",
                    "engine_name": "Blink",
                    "engine_version": "131.0.0.0",
                    "os_name": "Windows",
                    "os_version": "10",
                    "cpu_core_num": "8",
                    "device_memory": "8",
                    "platform": "PC",
                    "webid": get_web_id(),
                    "msToken": ms_token,
                }
                uri = "/aweme/v1/web/aweme/post/"
                a_bogus = get_a_bogus(uri, params, ua)
                params["a_bogus"] = a_bogus

                headers = self._default_headers()
                headers["Referer"] = f"https://www.douyin.com/user/{sec_user_id}"

                resp = await client.get(
                    f"{self.host}/aweme/v1/web/aweme/post/",
                    params=params,
                    headers=headers,
                )
                data = resp.json()
                aweme_list = data.get("aweme_list", [])
                for aweme in aweme_list:
                    if len(items) >= max_items:
                        break
                    title = (aweme.get("desc") or "").strip()
                    aweme_id = aweme.get("aweme_id", "")
                    author = aweme.get("author", {}).get("nickname", "")
                    statistics = aweme.get("statistics", {})

                    item = self._make_raw_item(
                        content_id=f"dy_creator_{aweme_id}",
                        title=title[:100],
                        content=title,
                        author=author,
                        url=f"https://www.douyin.com/video/{aweme_id}" if aweme_id else "",
                        source_type="creator",
                        source_keyword=f"uid:{cid}",
                        hot_metrics={
                            "play": statistics.get("play_count", 0),
                            "digg": statistics.get("digg_count", 0),
                            "comment": statistics.get("comment_count", 0),
                            "share": statistics.get("share_count", 0),
                        },
                    )
                    items.append(item)
                    self._emit_item(title, len(title), item.get("hot_metrics"))

            except Exception as e:
                ui.warn(f"创作者 '{cid[:30]}': {e}")
            await self._sleep(2)

        return items[:max_items]

    # ==================== Helper ====================

    async def _get_ms_token(self) -> str:
        """从 settings DB 读取 msToken（登录时由 web.py 提取）"""
        return await db.get_setting("douyin_mstoken", "")

    def _default_headers(self) -> dict:
        h = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
        }
        if self.cookie:
            # HTTP header 只允许 ASCII，对非 ASCII 字符做 URL 编码
            import urllib.parse
            safe_cookie = []
            for ch in self.cookie:
                if ord(ch) < 128:
                    safe_cookie.append(ch)
                else:
                    safe_cookie.append(urllib.parse.quote(ch, safe=""))
            h["Cookie"] = "".join(safe_cookie)
        return h