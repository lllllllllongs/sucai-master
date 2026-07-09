# -*- coding: utf-8 -*-
"""SQLite -- raw_content / candidates / curated / settings + skip"""

import aiosqlite, json, os
from datetime import datetime
from typing import Optional

DB_PATH = None

def set_db_path(path: str):
    global DB_PATH; DB_PATH = path

async def get_db() -> aiosqlite.Connection:
    if DB_PATH is None:
        raise RuntimeError("DB_PATH not set. Call db.set_db_path() first.")
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA foreign_keys=ON")
    return db

async def init_db():
    db = await get_db()
    try:
        await db.execute("""CREATE TABLE IF NOT EXISTS raw_content (
            id INTEGER PRIMARY KEY AUTOINCREMENT, platform TEXT NOT NULL,
            source_type TEXT NOT NULL, source_keyword TEXT, content_id TEXT NOT NULL,
            title TEXT, content TEXT, author TEXT, url TEXT, hot_metrics TEXT,
            raw_json TEXT, fetched_at TEXT NOT NULL, status TEXT DEFAULT 'pending',
            UNIQUE(platform, content_id))""")
        await db.execute("""CREATE TABLE IF NOT EXISTS candidates (
            id INTEGER PRIMARY KEY AUTOINCREMENT, raw_id INTEGER NOT NULL UNIQUE,
            total_score INTEGER NOT NULL, hook_score INTEGER DEFAULT 0,
            tension_score INTEGER DEFAULT 0, spread_score INTEGER DEFAULT 0,
            adapt_score INTEGER DEFAULT 0, scarcity_score INTEGER DEFAULT 0,
            verdict TEXT NOT NULL, emotion_tag TEXT, core_narrative TEXT,
            content_angle TEXT, similar_warning TEXT, llm_raw TEXT,
            skipped INTEGER DEFAULT 0, analyzed_at TEXT NOT NULL,
            FOREIGN KEY (raw_id) REFERENCES raw_content(id))""")
        await db.execute("""CREATE TABLE IF NOT EXISTS curated (
            id INTEGER PRIMARY KEY AUTOINCREMENT, candidate_id INTEGER NOT NULL UNIQUE,
            tags TEXT, notes TEXT, curated_at TEXT NOT NULL,
            FOREIGN KEY (candidate_id) REFERENCES candidates(id))""")
        await db.execute("""CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)""")
        # Migration: add skipped column if upgrading from older schema
        try: await db.execute("ALTER TABLE candidates ADD COLUMN skipped INTEGER DEFAULT 0")
        except Exception: pass
        await db.commit()
    finally:
        await db.close()

# --- Raw ---
async def insert_raw(item: dict) -> Optional[int]:
    db = await get_db()
    try:
        await db.execute("""INSERT OR IGNORE INTO raw_content
            (platform,source_type,source_keyword,content_id,title,content,author,url,hot_metrics,raw_json,fetched_at,status)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (item["platform"],item["source_type"],item.get("source_keyword"),item["content_id"],
             item.get("title",""),item.get("content",""),item.get("author",""),item.get("url",""),
             json.dumps(item.get("hot_metrics",{}),ensure_ascii=False),json.dumps(item,ensure_ascii=False),
             datetime.now().isoformat(),"pending"))
        await db.commit()
        cursor = await db.execute("SELECT last_insert_rowid()")
        row = await cursor.fetchone()
        return row[0] if row else None
    finally: await db.close()

async def get_pending_raw(limit: int = 50) -> list:
    db = await get_db()
    try:
        cursor = await db.execute("SELECT * FROM raw_content WHERE status='pending' ORDER BY id LIMIT ?",(limit,))
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]
    finally: await db.close()

async def mark_raw_analyzed(raw_id: int):
    db = await get_db()
    try:
        await db.execute("UPDATE raw_content SET status='analyzed' WHERE id=?",(raw_id,))
        await db.commit()
    finally: await db.close()

async def mark_raw_discarded(raw_id: int):
    db = await get_db()
    try:
        await db.execute("UPDATE raw_content SET status='discarded' WHERE id=?",(raw_id,))
        await db.commit()
    finally: await db.close()

# --- Candidates ---
async def insert_candidate(raw_id: int, scoring: dict):
    db = await get_db()
    try:
        cursor = await db.execute("SELECT last_insert_rowid()")
        await db.execute("""INSERT OR IGNORE INTO candidates
            (raw_id,total_score,hook_score,tension_score,spread_score,adapt_score,scarcity_score,
             verdict,emotion_tag,core_narrative,content_angle,similar_warning,llm_raw,analyzed_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (raw_id, scoring.get("total",0),
             scoring.get("scores",{}).get("hook",0), scoring.get("scores",{}).get("tension",0),
             scoring.get("scores",{}).get("spread",0), scoring.get("scores",{}).get("adapt",0),
             scoring.get("scores",{}).get("scarcity",0),
             scoring.get("verdict","丢弃"), scoring.get("emotion_tag",""),
             scoring.get("core_narrative",""), scoring.get("content_angle",""),
             str(scoring.get("similar_warning","")), json.dumps(scoring,ensure_ascii=False),
             datetime.now().isoformat()))
        await db.commit()
        cursor = await db.execute("SELECT last_insert_rowid()")
        row = await cursor.fetchone()
        return row[0] if row else None
    finally: await db.close()

async def get_candidates(status: str = None, limit: int = 50) -> list:
    db = await get_db()
    try:
        if status == "curated":
            sql = """SELECT c.*, r.title, r.content, r.platform, r.url, r.author,
                     cur.id as curated_id, cur.tags as curated_tags, cur.notes as curated_notes
                     FROM candidates c JOIN raw_content r ON c.raw_id=r.id
                     JOIN curated cur ON cur.candidate_id=c.id ORDER BY c.total_score DESC LIMIT ?"""
        elif status == "pending":
            sql = """SELECT c.*, r.title, r.content, r.platform, r.url, r.author
                     FROM candidates c JOIN raw_content r ON c.raw_id=r.id
                     LEFT JOIN curated cur ON cur.candidate_id=c.id
                     WHERE cur.id IS NULL AND c.skipped=0 ORDER BY c.total_score DESC LIMIT ?"""
        else:
            sql = """SELECT c.*, r.title, r.content, r.platform, r.url, r.author
                     FROM candidates c JOIN raw_content r ON c.raw_id=r.id
                     ORDER BY c.total_score DESC LIMIT ?"""
        cursor = await db.execute(sql,(limit,))
        return [dict(r) for r in await cursor.fetchall()]
    finally: await db.close()

# --- Curated ---
async def curate_item(candidate_id: int, tags: str = "", notes: str = ""):
    db = await get_db()
    try:
        await db.execute("INSERT OR IGNORE INTO curated (candidate_id,tags,notes,curated_at) VALUES (?,?,?,?)",
                         (candidate_id,tags,notes,datetime.now().isoformat()))
        await db.commit()
    finally: await db.close()

async def uncurate_item(candidate_id: int):
    db = await get_db()
    try:
        await db.execute("DELETE FROM curated WHERE candidate_id=?",(candidate_id,))
        await db.commit()
    finally: await db.close()

async def get_curated_for_export() -> list:
    db = await get_db()
    try:
        cursor = await db.execute("""SELECT c.*, r.title, r.content, r.platform, r.url, r.author, r.fetched_at,
                     cur.tags as curated_tags, cur.notes as curated_notes, cur.curated_at
                     FROM curated cur JOIN candidates c ON cur.candidate_id=c.id
                     JOIN raw_content r ON c.raw_id=r.id ORDER BY cur.curated_at DESC""")
        return [dict(r) for r in await cursor.fetchall()]
    finally: await db.close()

# --- Skip ---
async def skip_candidate(candidate_id: int):
    db = await get_db()
    try:
        await db.execute("UPDATE candidates SET skipped=1 WHERE id=?",(candidate_id,))
        await db.commit()
    finally: await db.close()

async def get_pending_count() -> int:
    db = await get_db()
    try:
        cursor = await db.execute("""SELECT COUNT(*) as cnt FROM candidates c
            LEFT JOIN curated cur ON cur.candidate_id=c.id
            WHERE cur.id IS NULL AND c.skipped=0""")
        row = await cursor.fetchone()
        return row["cnt"] if row else 0
    finally: await db.close()

# --- Stats ---
async def get_stats() -> dict:
    db = await get_db()
    try:
        raw = await (await db.execute("SELECT COUNT(*) as cnt FROM raw_content")).fetchone()
        cand = await (await db.execute("SELECT COUNT(*) as cnt FROM candidates")).fetchone()
        cur = await (await db.execute("SELECT COUNT(*) as cnt FROM curated")).fetchone()
        bp = await (await db.execute("SELECT platform, COUNT(*) as cnt FROM raw_content GROUP BY platform")).fetchall()
        return {"raw_total":raw["cnt"],"candidates_total":cand["cnt"],"curated_total":cur["cnt"],
                "by_platform":{r["platform"]:r["cnt"] for r in bp}}
    finally: await db.close()

# --- Settings ---
async def get_setting(key: str, default: str = "") -> str:
    db = await get_db()
    try:
        cursor = await db.execute("SELECT value FROM settings WHERE key=?",(key,))
        row = await cursor.fetchone()
        return row["value"] if row else default
    finally: await db.close()

async def set_setting(key: str, value: str):
    db = await get_db()
    try:
        await db.execute("INSERT OR REPLACE INTO settings (key,value,updated_at) VALUES (?,?,?)",
                         (key,value,datetime.now().isoformat()))
        await db.commit()
    finally: await db.close()

async def get_setting_json(key: str, default: dict = None) -> dict:
    val = await get_setting(key, json.dumps(default or {}, ensure_ascii=False))
    try: return json.loads(val)
    except Exception: return default or {}