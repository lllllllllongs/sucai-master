# -*- coding: utf-8 -*-
"""小红书采集器 — 3入口: 关键词搜索 + 指定笔记 + 创作者监控"""

import httpx, json, asyncio
from typing import Optional
from urllib.parse import urlencode, quote

from . import BaseCollector
import config
import settings_bridge
from terminal_ui import ui

# 懒加载签名模块（需要 xhshow 包）
_xhs_sign = None

def _get_xhs_sign():
    global _xhs_sign
    if _xhs_sign is None:
        from .xhs_playwright_sign import sign_with_xhshow
        _xhs_sign = sign_with_xhshow
    return _xhs_sign

def _get_search_id():
    from .xhs_help import get_search_id
    return get_search_id()


class XiaohongshuCollector(BaseCollector):
    platform = "xhs"
    host = "https://edith.xiaohongshu.com"
    api_host = "https://edith.xiaohongshu.com"
    web_host = "https://www.xiaohongshu.com"

    def __init__(self, cookie: str = "", on_item=None, on_entry=None):
        super().__init__(cookie, on_item, on_entry)
        self.cfg = config.XHS_CONFIG

    async def collect(self) -> list[dict]:
        self.cfg = await settings_bridge.get_platform_config("xhs")
        results = []
        async with httpx.AsyncClient(timeout=30) as client:
            if self.cfg["search"]["enabled"]:
                r = await self._collect_search(client)
                results.extend(r)
                ui.entry_done("xhs", "关键词搜索", len(r), self._entry_new_count())

            if self.cfg["detail"]["enabled"]:
                r = await self._collect_detail(client)
                results.extend(r)
                ui.entry_done("xhs", "指定笔记", len(r), self._entry_new_count())

            if self.cfg["creator"]["enabled"] and self.cookie:
                r = await self._collect_creator(client)
                results.extend(r)
                ui.entry_done("xhs", "创作者监控", len(r), self._entry_new_count())

        return results

    # ==================== 签名 ====================

    def _sign_headers(self, uri: str, data: dict) -> dict:
        """生成小红书签名头"""
        try:
            sign_fn = _get_xhs_sign()
            signs = sign_fn(uri=uri, data=data, cookie_str=self.cookie, method="POST")
            return {
                "X-S": signs.get("x-s", ""),
                "X-T": str(signs.get("x-t", "")),
                "x-S-Common": signs.get("x-s-common", ""),
                "X-B3-Traceid": signs.get("x-b3-traceid", ""),
            }
        except Exception as e:
            ui.warn(f"xhs签名失败: {e}")
            return {}

    # ==================== 入口1: 关键词搜索 ====================

    async def _collect_search(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        sr_cfg = self.cfg["search"]
        max_items = sr_cfg["max_items"]
        keywords = sr_cfg["keywords"]
        min_len = sr_cfg.get("min_text_length", 10)
        self._start_entry("关键词搜索", max_items)

        for keyword in keywords:
            if len(items) >= max_items:
                break
            try:
                search_id = _get_search_id()
                page = 1
                while len(items) < max_items:
                    data = {
                        "keyword": keyword,
                        "page": page,
                        "page_size": min(20, max_items - len(items)),
                        "search_id": search_id,
                        "sort": "general",
                        "note_type": 0,
                    }
                    sign_headers = self._sign_headers("/api/sns/web/v1/search/notes", data)
                    headers = self._default_headers()
                    headers.update(sign_headers)
                    headers["Content-Type"] = "application/json;charset=UTF-8"

                    resp = await client.post(
                        f"{self.api_host}/api/sns/web/v1/search/notes",
                        content=json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode(),
                        headers=headers,
                    )
                    body_text = resp.text
                    print('[XHS] status=' + str(resp.status_code) + ' body=' + body_text[:200], flush=True)
                    result = json.loads(body_text) if body_text else {}
                    if not result.get("success"):
                        break

                    note_list = result.get("data", {}).get("items", [])
                    if not note_list:
                        break

                    for note_item in note_list:
                        if len(items) >= max_items:
                            break
                        note_card = note_item.get("note_card") or note_item
                        display_title = note_card.get("display_title", "")
                        title = display_title.strip()
                        if len(title) < min_len:
                            continue
                        desc = note_card.get("desc", "")
                        note_id = note_card.get("note_id", "") or note_item.get("id", "")
                        author_info = note_card.get("user", {})
                        author = author_info.get("nick_name", "") or author_info.get("nickname", "")
                        interact = note_card.get("interact_info", {})

                        item = self._make_raw_item(
                            content_id=f"xhs_search_{note_id}",
                            title=title[:100],
                            content=desc if desc else title,
                            author=author,
                            url=f"{self.web_host}/explore/{note_id}" if note_id else "",
                            source_type="search",
                            source_keyword=keyword,
                            hot_metrics={
                                "liked": interact.get("liked_count", 0),
                                "collected": interact.get("collected_count", 0),
                                "comment": interact.get("comment_count", 0),
                                "share": interact.get("share_count", 0),
                            },
                        )
                        items.append(item)
                        self._emit_item(title, len(title), item.get("hot_metrics"))

                    # 检查是否有更多页
                    has_more = result.get("data", {}).get("has_more", False)
                    if not has_more:
                        break
                    page += 1
                    await self._sleep(1)

            except Exception as e:
                ui.warn(f"搜索 '{keyword}': {e}")
            await self._sleep(2)

        return items[:max_items]

    # ==================== 入口2: 指定笔记 ====================

    async def _collect_detail(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        dt_cfg = self.cfg["detail"]
        note_urls = dt_cfg.get("note_urls", [])
        if not note_urls:
            return items
        max_items = dt_cfg["max_items"]
        self._start_entry("指定笔记", max_items)

        for url in note_urls:
            if len(items) >= max_items:
                break
            try:
                # 从 URL 提取 note_id
                import re
                note_id_match = re.search(r"/explore/([a-zA-Z0-9]+)", url)
                if not note_id_match:
                    ui.warn(f"无法解析笔记URL: {url}")
                    continue
                note_id = note_id_match.group(1)

                # 提取 xsec_token
                xsec_match = re.search(r"xsec_token=([^&]+)", url)
                xsec_token = xsec_match.group(1) if xsec_match else ""

                data = {
                    "source_note_id": note_id,
                    "image_formats": ["jpg", "webp", "avif"],
                    "extra": {"need_body_topic": 1},
                    "xsec_source": "pc_search",
                    "xsec_token": xsec_token,
                }
                sign_headers = self._sign_headers("/api/sns/web/v1/feed", data)
                headers = self._default_headers()
                headers.update(sign_headers)
                headers["Content-Type"] = "application/json;charset=UTF-8"

                resp = await client.post(
                    f"{self.api_host}/api/sns/web/v1/feed",
                    content=json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode(),
                    headers=headers,
                )
                result = resp.json()
                items_list = result.get("items", [])
                if not items_list:
                    ui.warn(f"笔记 '{note_id}': 无数据")
                    continue

                note_card = items_list[0].get("note_card", {})
                display_title = note_card.get("display_title", "")
                title = display_title.strip()
                author_info = note_card.get("user", {})
                author = author_info.get("nick_name", "") or author_info.get("nickname", "")
                interact = note_card.get("interact_info", {})

                desc_detail = note_card.get("desc", "")
                item = self._make_raw_item(
                    content_id=f"xhs_detail_{note_id}",
                    title=title[:100],
                    content=desc_detail if desc_detail else title,
                    author=author,
                    url=url,
                    source_type="detail",
                    source_keyword=note_id,
                    hot_metrics={
                        "liked": interact.get("liked_count", 0),
                        "collected": interact.get("collected_count", 0),
                        "comment": interact.get("comment_count", 0),
                        "share": interact.get("share_count", 0),
                    },
                )
                items.append(item)
                self._emit_item(title, len(title), item.get("hot_metrics"))

            except Exception as e:
                ui.warn(f"笔记 '{url[:40]}': {e}")
            await self._sleep(1)

        return items[:max_items]

    # ==================== 入口3: 创作者监控 ====================

    async def _collect_creator(self, client: httpx.AsyncClient) -> list[dict]:
        items = []
        cr_cfg = self.cfg["creator"]
        creator_urls = cr_cfg.get("creator_urls", [])
        if not creator_urls:
            return items
        max_items = cr_cfg["max_items"]
        self._start_entry("创作者监控", max_items)

        for c_url in creator_urls:
            if len(items) >= max_items:
                break
            try:
                # 从 URL 提取 user_id
                import re
                uid_match = re.search(r"/user/profile/([a-zA-Z0-9]+)", c_url)
                if not uid_match:
                    ui.warn(f"无法解析创作者URL: {c_url}")
                    continue
                user_id = uid_match.group(1)

                # 先获取用户信息
                data = {"user_id": user_id}
                sign_headers = self._sign_headers("/api/sns/web/v1/user/otherinfo", data)
                headers = self._default_headers()
                headers.update(sign_headers)
                headers["Content-Type"] = "application/json;charset=UTF-8"

                resp = await client.post(
                    f"{self.api_host}/api/sns/web/v1/user/otherinfo",
                    content=json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode(),
                    headers=headers,
                )
                user_result = resp.json()
                user_data = user_result.get("data", {})
                nickname = user_data.get("basic_info", {}).get("nickname", "")

                # 获取用户笔记列表
                cursor = ""
                while len(items) < max_items:
                    note_data = {
                        "user_id": user_id,
                        "cursor": cursor,
                    }
                    note_sign = self._sign_headers("/api/sns/web/v1/user/posted", note_data)
                    note_headers = self._default_headers()
                    note_headers.update(note_sign)
                    note_headers["Content-Type"] = "application/json;charset=UTF-8"

                    note_resp = await client.post(
                        f"{self.api_host}/api/sns/web/v1/user/posted",
                        content=json.dumps(note_data, separators=(",", ":"), ensure_ascii=False).encode(),
                        headers=note_headers,
                    )
                    note_result = note_resp.json()
                    note_list = note_result.get("data", {}).get("notes", [])
                    if not note_list:
                        break

                    for note_item in note_list:
                        if len(items) >= max_items:
                            break
                        display_title = note_item.get("display_title", "")
                        title = display_title.strip()
                        note_id = note_item.get("note_id", "") or note_item.get("id", "")
                        interact = note_item.get("interact_info", {})

                        item = self._make_raw_item(
                            content_id=f"xhs_creator_{note_id}",
                            title=title[:100],
                            content=title,
                            author=nickname,
                            url=f"{self.web_host}/explore/{note_id}" if note_id else "",
                            source_type="creator",
                            source_keyword=f"uid:{user_id}",
                            hot_metrics={
                                "liked": interact.get("liked_count", 0),
                                "collected": interact.get("collected_count", 0),
                                "comment": interact.get("comment_count", 0),
                                "share": interact.get("share_count", 0),
                            },
                        )
                        items.append(item)
                        self._emit_item(title, len(title), item.get("hot_metrics"))

                    cursor = note_result.get("data", {}).get("cursor", "")
                    has_more = note_result.get("data", {}).get("has_more", False)
                    if not has_more or not cursor:
                        break
                    await self._sleep(1)

            except Exception as e:
                ui.warn(f"创作者 '{c_url[:30]}': {e}")
            await self._sleep(2)

        return items[:max_items]

    # ==================== Helper ====================

    def _default_headers(self) -> dict:
        h = {
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Cache-Control": "no-cache",
            "Content-Type": "application/json;charset=UTF-8",
            "Origin": self.web_host,
            "Pragma": "no-cache",
            "Priority": "u=1, i",
            "Referer": f"{self.web_host}/",
            "Sec-Ch-Ua": '"Chromium";v="131", "Microsoft Edge";v="131", "Not.A/Brand";v="99"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"Windows"',
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-site",
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
        }
        if self.cookie:
            h["Cookie"] = self.cookie.encode("ascii", errors="ignore").decode("ascii")
        return h
