# -*- coding: utf-8 -*-
"""抖音签名工具 — a_bogus / webid / URL解析"""

import random
import re
import os
from urllib.parse import urlencode
# execjs imported lazily

_lib_dir = os.path.dirname(os.path.abspath(__file__))
_douyin_js_path = os.path.join(_lib_dir, "..", "libs", "douyin.js")
_douyin_sign_obj = None

def _get_sign_obj():
    global _douyin_sign_obj
    if _douyin_sign_obj is None:
        import execjs
        _douyin_sign_obj = execjs.compile(open(_douyin_js_path, encoding="utf-8-sig").read())
    return _douyin_sign_obj


def get_web_id():
    """随机生成 webid（纯 Python，无需浏览器）"""
    def e(t):
        if t is not None:
            return str(t ^ (int(16 * random.random()) >> (t // 4)))
        else:
            return ''.join([
                str(int(1e7)), '-', str(int(1e3)), '-',
                str(int(4e3)), '-', str(int(8e3)), '-', str(int(1e11))
            ])
    web_id = ''.join(
        e(int(x)) if x in '018' else x for x in e(None)
    )
    return web_id.replace('-', '')[:19]


def get_a_bogus(uri: str, params: dict, user_agent: str) -> str:
    """通过 execjs + douyin.js 计算 a_bogus 签名"""
    query_string = urlencode(params, encoding='utf-8')
    sign_js_name = "sign_reply" if "/reply" in uri else "sign_datail"
    return _get_sign_obj().call(sign_js_name, query_string, user_agent)


def parse_video_info(url: str) -> dict:
    """解析抖音视频链接/短链/纯ID → {aweme_id, url_type}"""
    if url.isdigit():
        return {"aweme_id": url, "url_type": "normal"}
    if "v.douyin.com" in url:
        return {"aweme_id": "", "url_type": "short"}
    params = _extract_url_params(url)
    modal_id = params.get("modal_id", "")
    if modal_id:
        return {"aweme_id": modal_id, "url_type": "modal"}
    match = re.search(r'/video/(\d+)', url)
    if match:
        return {"aweme_id": match.group(1), "url_type": "normal"}
    raise ValueError(f"无法解析视频链接: {url}")


def parse_creator_info(url: str) -> dict:
    """解析抖音创作者链接/sec_user_id → {sec_user_id}"""
    if url.startswith("MS4wLjABAAAA") or ("douyin.com" not in url and not url.startswith("http")):
        return {"sec_user_id": url}
    match = re.search(r'/user/([^/?]+)', url)
    if match:
        return {"sec_user_id": match.group(1)}
    raise ValueError(f"无法解析创作者链接: {url}")


def _extract_url_params(url: str) -> dict:
    """从URL中提取查询参数"""
    if '?' not in url:
        return {}
    qs = url.split('?', 1)[1]
    result = {}
    for pair in qs.split('&'):
        if '=' in pair:
            k, v = pair.split('=', 1)
            result[k] = v
    return result