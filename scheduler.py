# -*- coding: utf-8 -*-
"""APScheduler 定时调度 — 协调采集、分析、入库全流程"""

import asyncio
import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler

import config
import settings_bridge
import db
from analyzer import EmotionAnalyzer
from collectors.weibo import WeiboCollector
from collectors.zhihu import ZhihuCollector
from collectors.bilibili import BilibiliCollector
from collectors.hupu import HupuCollector
from collectors.cctv_news import CctvNewsCollector
from collectors.cctv_people import CctvPeopleCollector
from collectors.douyin import DouyinCollector
from collectors.xiaohongshu import XiaohongshuCollector
from collectors.douyin_sign import get_web_id as dy_get_web_id
from terminal_ui import ui

logging.basicConfig(level=logging.WARNING)  # suppress httpx/etc noise
logger = logging.getLogger("scheduler")

scheduler = AsyncIOScheduler()
analyzer = EmotionAnalyzer()

PLATFORM_NAMES = {"weibo": "微博", "zhihu": "知乎", "bilibili": "B站", "hupu": "虎扑", "cctv_news": "央视网新闻", "cctv_people": "央视网人物", "douyin": "抖音", "xhs": "小红书"}
PLATFORM_EMOJI = {"weibo": "🔴", "zhihu": "🔵", "bilibili": "🟣", "hupu": "🟠", "cctv_news": "🟢", "cctv_people": "🟡", "douyin": "🎵", "xhs": "📕"}


async def _safe_collect(platform: str, collector_fn):
    try:
        await collector_fn()
    except Exception:
        import traceback; traceback.print_exc()
        logger.exception(f"[{platform}] Collection failed")


async def _get_enabled_entries(platform: str) -> list[str]:
    """返回已启用的入口名称列表"""
    cfg = await settings_bridge.get_platform_config(platform)
    return [k for k, v in cfg.items() if v.get("enabled", False)]


# === 采集任务 ===

async def weibo_collect():
    entries = await _get_enabled_entries("weibo")
    ui.collection_start("weibo", entries)

    collector = WeiboCollector(cookie=await settings_bridge.get_cookie("weibo"))
    items = await collector.collect()
    count = 0
    for item in items:
        rid = await db.insert_raw(item)
        if rid:
            count += 1

    ui.collection_done("weibo", len(items), count)


async def zhihu_collect():
    entries = await _get_enabled_entries("zhihu")
    ui.collection_start("zhihu", entries)

    collector = ZhihuCollector(cookie=await settings_bridge.get_cookie("zhihu"))
    items = await collector.collect()
    count = 0
    for item in items:
        rid = await db.insert_raw(item)
        if rid:
            count += 1

    ui.collection_done("zhihu", len(items), count)


async def bilibili_collect():
    entries = await _get_enabled_entries("bilibili")
    ui.collection_start("bilibili", entries)

    collector = BilibiliCollector(cookie=await settings_bridge.get_cookie("bilibili"))
    items = await collector.collect()
    count = 0
    for item in items:
        rid = await db.insert_raw(item)
        if rid:
            count += 1

    ui.collection_done("bilibili", len(items), count)


async def hupu_collect():
    entries = await _get_enabled_entries("hupu")
    ui.collection_start("hupu", entries)

    collector = HupuCollector()
    items = await collector.collect()
    count = 0
    for item in items:
        rid = await db.insert_raw(item)
        if rid:
            count += 1

    ui.collection_done("hupu", len(items), count)


async def cctv_news_collect():
    entries = await _get_enabled_entries("cctv_news")
    ui.collection_start("cctv_news", entries)

    collector = CctvNewsCollector()
    items = await collector.collect()
    count = 0
    for item in items:
        rid = await db.insert_raw(item)
        if rid:
            count += 1

    ui.entry_done("cctv_news", "?????", len(items), count)
    ui.collection_done("cctv_news", len(items), count)


async def cctv_people_collect():
    entries = await _get_enabled_entries("cctv_people")
    ui.collection_start("cctv_people", entries)

    collector = CctvPeopleCollector()
    items = await collector.collect()
    count = 0
    for item in items:
        rid = await db.insert_raw(item)
        if rid:
            count += 1

    ui.entry_done("cctv_people", "?????", len(items), count)

async def douyin_collect():
    entries = await _get_enabled_entries("douyin")
    ui.collection_start("douyin", entries)

    collector = DouyinCollector(cookie=await settings_bridge.get_cookie("douyin"))
    items = await collector.collect()
    count = 0
    for item in items:
        rid = await db.insert_raw(item)
        if rid:
            count += 1

    ui.collection_done("douyin", len(items), count)
    await analyze_pending()


async def xhs_collect():
    entries = await _get_enabled_entries("xhs")
    ui.collection_start("xhs", entries)

    collector = XiaohongshuCollector(cookie=await settings_bridge.get_cookie("xhs"))
    items = await collector.collect()
    count = 0
    for item in items:
        rid = await db.insert_raw(item)
        if rid:
            count += 1

    ui.collection_done("xhs", len(items), count)
    await analyze_pending()



# === 分析任务 ===

async def analyze_pending():
    print("[ANALYZE-DEBUG] analyze_pending() called", flush=True)
    """从 raw_content 中取待分析的数据，调用 LLM 评分后写入 candidates"""
    try:
        items = await db.get_pending_raw(limit=999999)
        if not items:
            return

        ui.analysis_start(len(items))
        all_scored = []
        batch_size = config.BATCH_ANALYZE_SIZE
        for i in range(0, len(items), batch_size):
            batch = items[i:i+batch_size]
            batch_scored = await analyzer.analyze_batch(batch)
            all_scored.extend(batch_scored)
        scored = all_scored

        kept = fringe = discarded = 0
        for raw_id, scoring in scored:
            total = scoring.get("total", 0)
            if total >= config.CANDIDATE_THRESHOLD:
                await db.insert_candidate(raw_id, scoring)
                await db.mark_raw_analyzed(raw_id)
                kept += 1
            elif total >= config.FRINGE_THRESHOLD:
                await db.insert_candidate(raw_id, scoring)
                await db.mark_raw_analyzed(raw_id)
                fringe += 1
            else:
                await db.mark_raw_discarded(raw_id)
                discarded += 1

        ui.analysis_done(kept, fringe, discarded)
    except Exception:
        import traceback; traceback.print_exc()
        logger.exception("[Analyze] Analysis failed")


def start_scheduler():
    scheduler.add_job(
        lambda: asyncio.create_task(_safe_collect("weibo", weibo_collect)),
        "interval", minutes=config.SCHEDULE_WEIBO, id="weibo"
    )
    scheduler.add_job(
        lambda: asyncio.create_task(_safe_collect("zhihu", zhihu_collect)),
        "interval", minutes=config.SCHEDULE_ZHIHU, id="zhihu"
    )
    scheduler.add_job(
        lambda: asyncio.create_task(_safe_collect("bilibili", bilibili_collect)),
        "interval", minutes=config.SCHEDULE_BILIBILI, id="bilibili"
    )
    scheduler.add_job(
        lambda: asyncio.create_task(_safe_collect("hupu", hupu_collect)),
        "interval", minutes=config.SCHEDULE_HUPU, id="hupu"
    )
    scheduler.add_job(
        lambda: asyncio.create_task(_safe_collect("cctv_news", cctv_news_collect)),
        "interval", minutes=config.SCHEDULE_CCTV_NEWS, id="cctv_news"
    )
    scheduler.add_job(
        lambda: asyncio.create_task(_safe_collect("cctv_people", cctv_people_collect)),
        "interval", minutes=config.SCHEDULE_CCTV_PEOPLE, id="cctv_people"
    )
    scheduler.add_job(
        lambda: asyncio.create_task(_safe_collect("douyin", douyin_collect)),
        "interval", minutes=config.SCHEDULE_DOUYIN, id="douyin"
    )
    scheduler.add_job(
        lambda: asyncio.create_task(_safe_collect("xhs", xhs_collect)),
        "interval", minutes=getattr(config, "SCHEDULE_XHS", 30), id="xhs"
    )
    scheduler.add_job(
        lambda: asyncio.create_task(analyze_pending()),
        "interval", minutes=config.SCHEDULE_ANALYZE, id="analyze"
    )

    scheduler.start()
    ui.ok("调度器已启动（微博30min / 知乎2h / B站2h / 虎扑2h / 央视新闻30min / 央视人物2h / 抖音30min / 小红书30min / 分析5min）")


async def initial_collect():
    """首次启动时跑一轮全平台采集"""
    ui.info("首次启动 — 全平台采集...")

    await asyncio.gather(
        _safe_collect("weibo", weibo_collect),
        _safe_collect("zhihu", zhihu_collect),
        _safe_collect("bilibili", bilibili_collect),
        _safe_collect("hupu", hupu_collect),
        _safe_collect("cctv_news", cctv_news_collect),
        _safe_collect("cctv_people", cctv_people_collect),
        _safe_collect("xhs", xhs_collect),
        return_exceptions=True,
    )
    await analyze_pending()


async def run_once(platform: str = None):
    """手动跑一次指定平台"""
    collectors = {
        "weibo": weibo_collect,
        "zhihu": zhihu_collect,
        "bilibili": bilibili_collect,
        "hupu": hupu_collect,
        "cctv_news": cctv_news_collect,
        "cctv_people": cctv_people_collect,
        "douyin": douyin_collect,
        "xhs": xhs_collect,
    }
    if platform and platform in collectors:
        await _safe_collect(platform, collectors[platform])
    else:
        for name, cfn in collectors.items():
            await _safe_collect(name, cfn)
    await analyze_pending()
