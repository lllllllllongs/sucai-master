# -*- coding: utf-8 -*-
"""终端仪表盘 — ANSI 彩色实时输出 + SSE 日志流"""

import sys
import os
import json
import time
from datetime import datetime

def _fix_encoding():
    if sys.platform == "win32":
        try:
            import io
            if hasattr(sys.stdout, "buffer"):
                sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
            if hasattr(sys.stderr, "buffer"):
                sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
        except Exception: pass
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
        except Exception: pass

_fix_encoding()

class Ansi:
    RST="\033[0m";BOLD="\033[1m";DIM="\033[2m";RED="\033[91m";GREEN="\033[92m"
    YELLOW="\033[93m";BLUE="\033[94m";MAGENTA="\033[95m";CYAN="\033[96m";WHITE="\033[97m";GRAY="\033[90m"

def _strip_ansi(text: str) -> str:
    import re
    return re.sub(r'\033\[[0-9;]*m', '', text)

def _safe_print(*args, **kwargs):
    kwargs.setdefault("flush", True)
    # 拼接纯文本用于 SSE 推送
    plain = " ".join(_strip_ansi(str(a)) for a in args)
    try:
        import log_stream, asyncio
        try:
            loop = asyncio.get_running_loop()
            if loop is not None:
                asyncio.ensure_future(log_stream.push_log(plain))
        except RuntimeError:
            pass
    except Exception:
        pass
    # 终端输出
    try: print(*args, **kwargs)
    except UnicodeEncodeError:
        safe_args = [(a.encode("ascii",errors="replace").decode("ascii") if isinstance(a,str) else a) for a in args]
        print(*safe_args, **kwargs)

def _bar(width, pct, fill="#", empty="-"):
    w = max(1, min(width, 40)); filled = int(w * pct)
    return fill * filled + empty * (w - filled)

def _trunc(text, max_len=50):
    return text if len(text) <= max_len else text[:max_len-1] + "..."

def _fmt_num(n):
    try: n=int(n)
    except: return str(n)
    if n>=10000: return f"{n/10000:.1f}w"
    if n>=1000: return f"{n/1000:.1f}k"
    return str(n)

class TerminalUI:
    def banner(self, db_path, model, url):
        _safe_print()
        _safe_print(f"  {Ansi.BOLD}{Ansi.CYAN}{'='*54}{Ansi.RST}")
        _safe_print(f"  {Ansi.BOLD}{Ansi.CYAN}  emotion-scout{Ansi.RST}")
        _safe_print(f"  {Ansi.BOLD}{Ansi.CYAN}{'='*54}{Ansi.RST}")
        _safe_print(f"  {Ansi.GRAY}DB:{Ansi.RST}  {db_path}")
        _safe_print(f"  {Ansi.GRAY}LLM:{Ansi.RST} {model}")
        _safe_print(f"  {Ansi.GRAY}Web:{Ansi.RST} {url}")
        _safe_print(f"  {Ansi.DIM}{'-'*54}{Ansi.RST}")
        _safe_print()

    def collection_start(self, platform, entries):
        name={"weibo":"Weibo","zhihu":"Zhihu","bilibili":"Bilibili","hupu":"Hupu","cctv_news":"CCTV_News","cctv_people":"CCTV_People","douyin":"Douyin"}.get(platform,platform)
        _safe_print()
        _safe_print(f"  [{platform.upper()}] {Ansi.BOLD}{name}{Ansi.RST} collecting...")
        _safe_print(f"  {Ansi.DIM}|- entries: {', '.join(entries)}{Ansi.RST}")

    def entry_start(self, platform, entry_name, total):
        _safe_print(f"  |")
        _safe_print(f"  |- {Ansi.CYAN}{entry_name}{Ansi.RST} {Ansi.DIM}(max {total}){Ansi.RST}")

    def item_collected(self, platform, idx, title, content_len, hot_metrics=None, duplicate=False):
        marker=f"  {Ansi.DIM}|  |-{Ansi.RST}"
        dup_tag=f" {Ansi.YELLOW}[dup]{Ansi.RST}" if duplicate else f" {Ansi.GREEN}[+]{Ansi.RST}"
        title_short=_trunc(title.replace("\n"," "),44)
        extra=""
        if hot_metrics:
            parts=[]
            if hot_metrics.get("reposts"): parts.append(f"{hot_metrics['reposts']}rp")
            if hot_metrics.get("comments"): parts.append(f"{hot_metrics['comments']}cm")
            if hot_metrics.get("attitudes"): parts.append(f"{hot_metrics['attitudes']}lk")
            if hot_metrics.get("play"): parts.append(f"{_fmt_num(hot_metrics['play'])}pl")
            if hot_metrics.get("voteup"): parts.append(f"{hot_metrics['voteup']}up")
            extra=f" {Ansi.DIM}({content_len}c, {', '.join(parts)}){Ansi.RST}" if parts else f" {Ansi.DIM}({content_len}c){Ansi.RST}"
        else: extra=f" {Ansi.DIM}({content_len}c){Ansi.RST}"
        _safe_print(f"{marker}{dup_tag} {title_short}{extra}")

    def entry_done(self, platform, entry_name, collected, new_count):
        _safe_print(f"  |  '- {Ansi.GREEN}{collected} items{Ansi.RST} (+{Ansi.BOLD}{new_count}{Ansi.RST} new)")

    def entry_empty(self, platform, entry_name, reason=""):
        t=f" -- {reason}" if reason else ""
        _safe_print(f"  {Ansi.GRAY}|- {entry_name}: 0{t}{Ansi.RST}")

    def collection_done(self, platform, total_collected, total_new):
        name={"weibo":"Weibo","zhihu":"Zhihu","bilibili":"Bilibili","hupu":"Hupu","cctv_news":"CCTV_News","cctv_people":"CCTV_People","douyin":"Douyin"}.get(platform,platform)
        s=f"  '- [OK] {name}: {total_collected}"
        if total_new: s+=f" (+{Ansi.BOLD}{total_new}{Ansi.RST} new)"
        _safe_print(f"  |");_safe_print(s);_safe_print()

    def analysis_start(self, pending_count):
        _safe_print()
        _safe_print(f"  {Ansi.MAGENTA}[ANALYZE] DeepSeek: {pending_count} pending{Ansi.RST}")
        _safe_print(f"  {Ansi.DIM}{'-'*54}{Ansi.RST}")

    def item_scored(self, idx, total, title, scoring):
        score=scoring.get("total",0)
        if score>=18: icon,color,vt="[v]",Ansi.GREEN,"KEEP"
        elif score>=12: icon,color,vt="[~]",Ansi.YELLOW,"FRINGE"
        else: icon,color,vt="[x]",Ansi.RED,"DROP"
        title_short=_trunc(title.replace("\n"," "),30)
        pct=idx/total if total else 0;bar=_bar(12,pct)
        scores=scoring.get("scores",{})
        detail=f"  h:{scores.get('hook',0)} t:{scores.get('tension',0)} s:{scores.get('spread',0)} a:{scores.get('adapt',0)} r:{scores.get('scarcity',0)}"
        tag=scoring.get("emotion_tag","")
        _safe_print(f"  {Ansi.DIM}[{idx}/{total}]{Ansi.RST} {bar} {icon} {Ansi.BOLD}{color}{score}{Ansi.RST} {vt}")
        _safe_print(f"  {Ansi.DIM}       '-{Ansi.RST} {title_short}")
        _safe_print(f"  {Ansi.DIM}         {Ansi.GRAY}{detail}{Ansi.RST}  {Ansi.CYAN}{tag}{Ansi.RST}")

    def analysis_done(self, kept, fringe, discarded):
        _safe_print(f"  {Ansi.DIM}{'-'*54}{Ansi.RST}")
        parts=[f"{Ansi.GREEN}KEEP {Ansi.BOLD}{kept}{Ansi.RST}",f"{Ansi.YELLOW}FRINGE {Ansi.BOLD}{fringe}{Ansi.RST}",f"{Ansi.RED}DROP {Ansi.BOLD}{discarded}{Ansi.RST}"]
        _safe_print(f"  [SUMMARY] {'  |  '.join(parts)}");_safe_print()

    def ok(self,msg): _safe_print(f"  {Ansi.GREEN}[OK]{Ansi.RST} {msg}")
    def warn(self,msg): _safe_print(f"  {Ansi.YELLOW}[WARN]{Ansi.RST} {msg}")
    def error(self,msg): _safe_print(f"  {Ansi.RED}[ERR]{Ansi.RST} {msg}")
    def info(self,msg): _safe_print(f"  {Ansi.BLUE}[INFO]{Ansi.RST} {msg}")
    def separator(self): _safe_print(f"  {Ansi.DIM}{'-'*54}{Ansi.RST}")
    def blank(self): _safe_print()

ui=TerminalUI()
