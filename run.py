# -*- coding: utf-8 -*-
"""emotion-scout -- Web + scheduler"""

import asyncio, uvicorn, os, sys

os.environ["PYTHONUNBUFFERED"] = "1"
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import config, db
from terminal_ui import ui

db.set_db_path(config.DATABASE_PATH)

async def main():
    ui.banner(config.DATABASE_PATH, config.DEEPSEEK_MODEL, "http://127.0.0.1:8765")

    await db.init_db()
    s = await db.get_stats()
    s["pending_count"] = await db.get_pending_count()
    ui.ok(f"[DB] {s['raw_total']}raw | {s['candidates_total']}candidates | {s['pending_count']}pending | {s['curated_total']}curated")
    ui.separator()
    ui.blank()

    from web import app
    uconfig = uvicorn.Config(app, host="127.0.0.1", port=8765, log_level="error")
    server = uvicorn.Server(uconfig)
    await server.serve()

if __name__ == "__main__":
    asyncio.run(main())
