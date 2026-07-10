# -*- coding: utf-8 -*-
"""FastAPI Web -- review + settings + cookie acquire + live process"""

from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse, StreamingResponse
from contextlib import asynccontextmanager
from jinja2 import Environment, FileSystemLoader
import uvicorn, asyncio, logging, json, traceback
from pathlib import Path

import config, db, settings_bridge, log_stream
from scheduler import start_scheduler, run_once

logger = logging.getLogger("web")
VALID_PLATFORMS = {"weibo", "zhihu", "bilibili", "hupu", "cctv_news", "cctv_people", "douyin", "xhs", "all"}
PLATFORM_LOGIN_URLS = {
    "weibo": "https://m.weibo.cn",
    "zhihu": "https://www.zhihu.com/signin",
    "bilibili": "https://www.bilibili.com",
    "douyin": "https://www.douyin.com",
    "xhs": "https://www.xiaohongshu.com"
}
jinja_env = Environment(loader=FileSystemLoader(str(Path(__file__).parent / "templates")))

if db.DB_PATH is None: db.set_db_path(config.DATABASE_PATH)

@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.init_db()
    task = asyncio.create_task(_start_async())
    yield; task.cancel()
    try: await task
    except asyncio.CancelledError: pass

async def _start_async():
    try:
        start_scheduler()
        from scheduler import initial_collect
        try: asyncio.create_task(initial_collect())
        except Exception: logger.exception("Initial collection failed")
    except Exception as e: logger.exception(f"Startup failed: {e}")

app = FastAPI(title="emotion-scout", lifespan=lifespan)

# ========== Pages ==========

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    stats = await db.get_stats(); stats["pending_count"] = await db.get_pending_count()
    candidates = await db.get_candidates(status="pending", limit=50)
    return HTMLResponse(jinja_env.get_template("index.html").render(stats=stats, candidates=candidates, tab="pending"))

@app.get("/curated", response_class=HTMLResponse)
async def curated_list(request: Request):
    stats = await db.get_stats(); stats["pending_count"] = await db.get_pending_count()
    curated = await db.get_candidates(status="curated", limit=100)
    return HTMLResponse(jinja_env.get_template("index.html").render(stats=stats, candidates=curated, tab="curated"))

@app.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    stats = await db.get_stats(); stats["pending_count"] = await db.get_pending_count()
    cookies = await settings_bridge.get_all_cookies()
    pcfg = {p: await settings_bridge.get_platform_config(p) for p in ["weibo","zhihu","bilibili","hupu","cctv_news","cctv_people","douyin","xhs"]}
    return HTMLResponse(jinja_env.get_template("settings.html").render(stats=stats, cookies=cookies, platforms=pcfg, tab="settings"))

@app.get("/process", response_class=HTMLResponse)
async def process_page(request: Request):
    stats = await db.get_stats(); stats["pending_count"] = await db.get_pending_count()
    return HTMLResponse(jinja_env.get_template("process.html").render(stats=stats, tab="process"))

# ========== SSE Log Stream ==========

@app.get("/api/log/stream")
async def api_log_stream(request: Request):
    """SSE endpoint — 实时推送采集/分析日志"""
    async def event_stream():
        async for chunk in log_stream.read_logs():
            if await request.is_disconnected():
                break
            yield chunk
    return StreamingResponse(event_stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

# ========== Review API ==========

@app.post("/api/curate/{cid}")
async def api_curate(cid: int, tags: str = Form(""), notes: str = Form("")):
    try: await db.curate_item(cid, tags, notes); return {"ok": True}
    except Exception as e: raise HTTPException(500, detail=str(e))

@app.post("/api/uncurate/{cid}")
async def api_uncurate(cid: int):
    try: await db.uncurate_item(cid); return {"ok": True}
    except Exception as e: raise HTTPException(500, detail=str(e))

@app.post("/api/skip/{cid}")
async def api_skip(cid: int):
    try: await db.skip_candidate(cid); return {"ok": True}
    except Exception as e: raise HTTPException(500, detail=str(e))

@app.get("/api/export")
async def api_export():
    from export import export_markdown
    md = await export_markdown()
    return PlainTextResponse(md, media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": "attachment; filename=emotion_curated.md"})

@app.post("/api/run/{platform}")
async def api_run(platform: str):
    if platform not in VALID_PLATFORMS: raise HTTPException(400, detail=f"Unknown: {platform}")
    try: await run_once(platform if platform != "all" else None); return {"ok": True}
    except Exception as e: raise HTTPException(500, detail=str(e))

@app.get("/api/stats")
async def api_stats():
    s = await db.get_stats(); s["pending_count"] = await db.get_pending_count(); return s

# ========== Settings API ==========

@app.post("/api/settings/cookie")
async def api_save_cookie(platform: str = Form(...), cookie: str = Form("")):
    await settings_bridge.set_cookie(platform, cookie); return {"ok": True}

@app.post("/api/settings/entry")
async def api_save_entry(platform: str = Form(...), entry: str = Form(...), enabled: str = Form("true"),
                         max_items: int = Form(10), keywords: str = Form(""), topics: str = Form(""),
                         min_text_length: int = Form(20)):
    u = {"enabled": enabled == "true", "max_items": max_items, "min_text_length": min_text_length}
    if keywords: u["keywords"] = [k.strip() for k in keywords.split(",") if k.strip()]
    if topics:
        kn = "topics" if platform == "weibo" else "templates"
        u[kn] = [t.strip() for t in topics.split(",") if t.strip()]
    await settings_bridge.update_entry(platform, entry, u); return {"ok": True}

@app.get("/api/settings/platform/{platform}")
async def api_get_platform_config(platform: str):
    cfg = await settings_bridge.get_platform_config(platform)
    cookies = await settings_bridge.get_all_cookies()
    return {"config": cfg, "cookie": cookies.get(platform, "")}

# ========================
#  Cookie Acquire (Playwright)
# ========================

@app.post("/api/settings/cookie/acquire")
async def api_acquire_cookie(platform: str = Form(...)):
    if platform not in PLATFORM_LOGIN_URLS:
        raise HTTPException(400, detail=f"不支持的平台: {platform}")

    try:
        from playwright.async_api import async_playwright
    except ImportError:
        raise HTTPException(500, detail="pip install playwright && python -m playwright install chromium")

    login_url = PLATFORM_LOGIN_URLS[platform]
    browser = None
    ctx = None

    try:
        async with async_playwright() as p:
            try:
                browser = await p.chromium.launch(
                    headless=False,
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--disable-features=IsolateOrigins,site-per-process",
                    ]
                )
            except Exception as e:
                raise RuntimeError(f"浏览器启动失败: {e}。python -m playwright install chromium")

            ctx = await browser.new_context(
                viewport={"width":1280,"height":800},
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
            )
            page = await ctx.new_page()
            # Hide automation traces from XHS detection
            await page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', { get: () => false });
                window.chrome = { runtime: {} };
                const originalQuery = window.navigator.permissions.query;
                window.navigator.permissions.query = (parameters) => (
                    parameters.name === 'notifications' ?
                    Promise.resolve({ state: Notification.permission }) :
                    originalQuery(parameters)
                );
                Object.defineProperty(navigator, 'plugins', { get: () => [1,2,3,4,5] });
                Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN','zh','en'] });
            """)

            try:
                await page.goto(login_url, timeout=30000, wait_until="domcontentloaded")
            except Exception:
                try:
                    await page.goto(login_url, timeout=45000, wait_until="commit")
                except Exception as e2:
                    return {"ok": False, "error": f"无法打开 {platform}: {str(e2)[:80]}"}

            logger.info(f"[Acquire] {platform} opened")

            logged_in = False
            for i in range(90):
                await asyncio.sleep(2)
                try: _ = await page.title()
                except Exception:
                    return {"ok": False, "error": "浏览器页面已断开"}
                try: logged_in = await _check_login(page, platform)
                except Exception: pass
                if logged_in: break

            if not logged_in:
                _safe_close(browser)
                return {"ok": False, "error": "登录超时（3分钟）"}

            await asyncio.sleep(1.5)
            cookies = await ctx.cookies()
            if not cookies:
                _safe_close(browser)
                return {"ok": False, "error": "未获取到Cookie"}

            cookie_str = "; ".join(f"{c['name']}={c['value']}" for c in cookies if c.get("name"))
            await settings_bridge.set_cookie(platform, cookie_str)
            _safe_close(browser)
            preview = cookie_str[:120] + ("..." if len(cookie_str) > 120 else "")
            return {"ok": True, "cookie_preview": preview, "cookie_count": len(cookies)}
    except Exception as e:
        logger.exception(f"[Acquire] {platform} failed")
        _safe_close(browser)
        return {"ok": False, "error": f"失败: {str(e)[:180]}"}


def _safe_close_ctx(ctx):
    if ctx is None: return
    try:
        import asyncio as _a
        try: loop = _a.get_running_loop()
        except RuntimeError: return
        _a.ensure_future(_async_safe_close_ctx(ctx))
    except Exception: pass

async def _async_safe_close_ctx(ctx):
    try: await ctx.close()
    except Exception: pass

def _safe_close(browser):
    if browser is None: return
    try:
        import asyncio as _a
        try:
            loop = _a.get_running_loop()
        except RuntimeError:
            loop = None
        if loop is not None:
            _a.ensure_future(_async_safe_close(browser))
    except Exception: pass

async def _async_safe_close(browser):
    try: await browser.close()
    except Exception: pass

async def _check_login(page, platform: str) -> bool:
    try:
        if platform == "weibo":
            try:
                r = await page.evaluate("""async()=>{try{const r=await fetch('/profile/info');const d=await r.json();return!!(d&&d.data&&d.data.user)}catch(e){return false}}""")
                if r: return True
            except Exception: pass
            url = page.url
            if "/profile/" in url or "/home" in url: return True
            return False
        elif platform == "zhihu":
            try:
                r = await page.evaluate("""async()=>{try{const r=await fetch('/api/v4/me');const d=await r.json();return!!(d&&(d.id||d.uid))}catch(e){return false}}""")
                if r: return True
            except Exception: pass
            url = page.url
            return "signin" not in url.lower() and "login" not in url.lower()
        elif platform == "bilibili":
            try:
                r = await page.evaluate("""async()=>{try{const r=await fetch('/x/web-interface/nav');const d=await r.json();return d&&d.data&&d.data.isLogin===true}catch(e){return false}}""")
                if r: return True
            except Exception: pass
            return False
        elif platform == "douyin":
            try:
                r = await page.evaluate("() => window.localStorage.getItem('HasUserLogin') === '1'")
                if r: return True
            except Exception: pass
            try:
                cookies = await page.context.cookies()
                for c in cookies:
                    if c.get("name") == "LOGIN_STATUS" and c.get("value") == "1":
                        return True
            except Exception: pass
            url = page.url
            if "login" not in url.lower():
                return True
            return False
        elif platform == "xhs":
            # DOM-based detection: check page elements visible only after login
            url = page.url
            if "login" in url.lower():
                return False
            warmup = getattr(_check_login, "xhs_warmup", 0)
            # Entry log every 5 iterations
            if warmup == 0 or warmup % 5 == 0:
                print(f"[XHS] polling warmup={warmup} url={url[:80]}", flush=True)
            warmup += 1
            _check_login.xhs_warmup = warmup
            if warmup < 15:
                return False
            try:
                # Check if logged-in user elements exist on the page
                logged_in = await page.evaluate("""() => {
                    try {
                        const body = document.body ? document.body.innerText : '';
                        // "创作中心" only appears in sidebar when logged in
                        if (body.includes('创作中心')) return true;
                        // Check for user profile/avatar links
                        const allLinks = document.querySelectorAll('a');
                        for (const a of allLinks) {
                            const href = a.getAttribute('href') || '';
                            if (href.includes('/user/profile/')) return true;
                        }
                        // Check for "消息"/"通知" with no "登录/注册" button
                        if ((body.includes('消息') || body.includes('通知')) && !body.includes('登录/注册')) return true;
                        // Check localStorage
                        const ls = window.localStorage;
                        if (ls.getItem('user_id') || ls.getItem('userId') || ls.getItem('xhs_user_id')) return true;
                    } catch(e) {}
                    return false;
                }""")
                print(f"[XHS] warmup={warmup} url={url[:60]} detected={logged_in}", flush=True)
                if logged_in:
                    return True
            except Exception as e:
                print(f"[XHS] detect error: {e}", flush=True)
            return False
    except Exception: pass
    return False

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8765)
