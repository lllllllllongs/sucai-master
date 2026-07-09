# -*- coding: utf-8 -*-
"""实时日志流 — async queue + SSE 广播"""

import asyncio
import json
from datetime import datetime
from typing import Optional

# 全局 log 队列
_log_queue: Optional[asyncio.Queue] = None
_listeners: int = 0

def get_queue() -> asyncio.Queue:
    global _log_queue
    if _log_queue is None:
        _log_queue = asyncio.Queue(maxsize=500)
    return _log_queue

async def push_log(line: str):
    """推送一行日志到所有 SSE 客户端"""
    q = get_queue()
    try:
        entry = json.dumps({
            "ts": datetime.now().strftime("%H:%M:%S"),
            "text": line,
        }, ensure_ascii=False)
        q.put_nowait(entry)
    except asyncio.QueueFull:
        # 丢弃最旧的一条
        try:
            q.get_nowait()
            q.put_nowait(entry)
        except Exception:
            pass

async def read_logs():
    """SSE generator: 从队列读取日志并 yield"""
    global _listeners
    _listeners += 1
    q = get_queue()
    try:
        while True:
            try:
                entry = await asyncio.wait_for(q.get(), timeout=30)
                yield f"data: {entry}\n\n"
            except asyncio.TimeoutError:
                yield f"data: {json.dumps({'ts': '', 'text': '__ping__'})}\n\n"
    finally:
        _listeners -= 1
