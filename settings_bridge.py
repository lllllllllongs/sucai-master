# -*- coding: utf-8 -*-
"""运行时配置桥接层 — 优先读 DB settings，fallback 到 config.py 默认值"""

import json
import config
import db


# ============================================================
#  Cookie 管理
# ============================================================

async def get_cookie(platform: str) -> str:
    """获取平台 Cookie：DB > config.py"""
    key = f"cookie_{platform}"
    val = await db.get_setting(key, "")
    if val:
        return val
    # fallback
    return getattr(config, f"{platform.upper()}_COOKIE", "")

async def set_cookie(platform: str, cookie: str):
    await db.set_setting(f"cookie_{platform}", cookie)

async def get_all_cookies() -> dict:
    """返回 {weibo: xxx, zhihu: xxx, bilibili: xxx}"""
    result = {}
    for p in ["weibo", "zhihu", "bilibili", "douyin", "xhs"]:
        result[p] = await get_cookie(p)
    return result


# ============================================================
#  入口配置
# ============================================================

PLATFORM_ENTRY_DEFAULTS = {
    "weibo": config.WEIBO_CONFIG,
    "zhihu": config.ZHIHU_CONFIG,
    "bilibili": config.BILIBILI_CONFIG,
    "hupu": config.HUPU_CONFIG,
    "cctv_news": config.CCTV_NEWS_CONFIG,
    "cctv_people": config.CCTV_PEOPLE_CONFIG,
    "douyin": config.DOUYIN_CONFIG,
    "xhs": config.XHS_CONFIG,
}

async def get_platform_config(platform: str) -> dict:
    """获取平台完整配置：DB 覆盖 config.py 默认"""
    defaults = PLATFORM_ENTRY_DEFAULTS.get(platform, {})
    key = f"platform_cfg_{platform}"
    stored = await db.get_setting_json(key, {})
    # 深度合并：stored 的值覆盖 defaults
    merged = json.loads(json.dumps(defaults))  # deep copy
    for entry_name, entry_cfg in stored.items():
        if entry_name in merged:
            merged[entry_name].update(entry_cfg)
    return merged

async def set_platform_config(platform: str, cfg: dict):
    """保存平台配置到 DB"""
    await db.set_setting(f"platform_cfg_{platform}", json.dumps(cfg, ensure_ascii=False))

async def update_entry(platform: str, entry_name: str, updates: dict):
    """更新单个入口的配置项（enabled/max_items/keywords 等）"""
    cfg = await get_platform_config(platform)
    if entry_name in cfg:
        cfg[entry_name].update(updates)
    else:
        cfg[entry_name] = updates
    await set_platform_config(platform, cfg)


# ============================================================
#  便捷读取
# ============================================================

async def get_enabled_entries(platform: str) -> dict:
    """只返回 enabled=True 的入口"""
    cfg = await get_platform_config(platform)
    return {k: v for k, v in cfg.items() if v.get("enabled", True)}

async def entry_is_enabled(platform: str, entry_name: str) -> bool:
    cfg = await get_platform_config(platform)
    return cfg.get(entry_name, {}).get("enabled", True)

async def get_entry_config(platform: str, entry_name: str) -> dict:
    cfg = await get_platform_config(platform)
    defaults = PLATFORM_ENTRY_DEFAULTS.get(platform, {}).get(entry_name, {})
    result = dict(defaults)
    result.update(cfg.get(entry_name, {}))
    return result
