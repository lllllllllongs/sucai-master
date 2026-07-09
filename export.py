# -*- coding: utf-8 -*-
"""Markdown 导出模块（可独立运行）"""

import asyncio
from datetime import datetime
from pathlib import Path

import config
import db


async def export_markdown(output_path: str = None) -> str:
    """导出已收录素材为 Markdown 文件"""
    if db.DB_PATH is None:
        db.set_db_path(config.DATABASE_PATH)
    await db.init_db()
    items = await db.get_curated_for_export()

    if not items:
        return ""

    lines = []
    lines.append("# 情感素材选题库\n")
    lines.append(f"> 导出时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append(f"> 共计 **{len(items)}** 条素材\n")
    lines.append("---\n")

    # 按分类分组
    by_tag = {}
    for item in items:
        tags = (item.get("curated_tags") or item.get("emotion_tag") or "未分类").split(",")
        for tag in tags:
            tag = tag.strip()
            if tag not in by_tag:
                by_tag[tag] = []
            by_tag[tag].append(item)

    for tag, tag_items in sorted(by_tag.items()):
        lines.append(f"## {tag}\n")
        for item in tag_items:
            title = item.get("title", "无标题")
            pid = item.get("platform", "")
            url = item.get("url", "#")
            score = item.get("total_score", 0)
            narrative = item.get("core_narrative", "")
            angle = item.get("content_angle", "")

            lines.append(f"### [{pid.upper()}] {title}\n")
            lines.append(f"- **评分**：{score}/25")
            if narrative:
                lines.append(f"- **核心叙事**：{narrative}")
            if angle:
                lines.append(f"- **切入角度**：{angle}")
            lines.append(f"- **来源**：[链接]({url})")
            if item.get("curated_notes"):
                lines.append(f"- **备注**：{item['curated_notes']}")

            content = (item.get("content") or "")[:200]
            if content:
                lines.append(f"\n> {content}\n")
            lines.append("")

    if output_path:
        try:
            Path(output_path).write_text("\n".join(lines), encoding="utf-8")
            print(f"已导出到: {output_path}")
        except IOError as e:
            print(f"导出失败: {e}")

    return "\n".join(lines)


async def main():
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else "emotion_curated.md"
    db.set_db_path(config.DATABASE_PATH)
    await export_markdown(out)


if __name__ == "__main__":
    asyncio.run(main())