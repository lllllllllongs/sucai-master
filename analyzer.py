# -*- coding: utf-8 -*-
"""DeepSeek API 五维度情感素材评分引擎"""

import json
import re
import asyncio
from typing import Optional
from openai import AsyncOpenAI

import config
from terminal_ui import ui


ANALYZE_PROMPT = """你是一个顶级内容策划师，专做人物故事和情感类爆款内容。
你的任务是评估一篇内容是否值得纳入"情感素材选题库"。不是所有"感人"的内容都值得收录——你要用内容人的眼光来判断。
───────────────────────
评判标准（每条0-5 分）：
───────────────────────

1. 情绪钩子力：前三秒能不能抓住人？
   5 = "这个人救了17个孩子，自己却被烧成重伤" 级别
   3 = 还算有点触动
   1 = "邻居大爷人很好" 级别，太日常

2. 叙事张力：有没有冲突、转折、意外？
   5 = 出身贫困→逆袭→又被背叛→最终涅槃 级别
   3 = 有起伏但可预测
   1 = 平铺直叙，毫无波澜

3. 传播基因：读者会不会想转发/评论/截图？
   5 = "这不转给所有人看看！" 级别
   3 = 还行，但不一定会转
   1 = 看完就忘

4. 改编空间：能不能变成短视频/文章/图解/播客？
   5 = 画面感极强，天然适合多种形式改编
   3 = 只适合一种形式
   1 = 很难二次创作

5. 稀缺性：是不是你见过一百遍的老梗？
   5 = 独特视角/罕见经历/反直觉
   3 = 常见但角度还行
   1 = "外卖小哥救落水儿童" 第10086个版本
───────────────────────
输出要求（严格JSON）：
───────────────────────

{
  "scores": {
    "hook": 0,
    "tension": 0,
    "spread": 0,
    "adapt": 0,
    "scarcity": 0
  },
  "total": 0,
  "verdict": "收录|边缘|丢弃",
  "emotion_tag": "逆袭|亲情羁绊|陌生人温暖|时代眼泪|体育精神|爱情|人性光芒|小人物人生|社会共鸣",
  "core_narrative": "用一句话提炼故事最扎心的那个点",
  "content_angle": "如果要做成内容，建议的切入角度（15字内）",
  "similar_warning": "是否跟常见情感热点撞车？有就说，没有就填false"
}"""


class EmotionAnalyzer:
    def __init__(self):
        self.client = AsyncOpenAI(
            api_key=config.DEEPSEEK_API_KEY,
            base_url=config.DEEPSEEK_BASE_URL,
        )
        self.model = config.DEEPSEEK_MODEL

    async def analyze_single(self, title: str, content: str, platform: str = "",
                             hot_metrics: dict = None) -> Optional[dict]:
        """分析单条内容"""
        text = f"标题：{title}\n正文：{content[:2000]}\n平台：{platform}"
        if hot_metrics:
            text += f"\n原始热度：{json.dumps(hot_metrics, ensure_ascii=False)}"

        try:
            resp = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "你只输出合法JSON，不要输出任何解释。严格按照用户要求的格式。"},
                    {"role": "user", "content": ANALYZE_PROMPT + "\n\n待评估内容：\n" + text}
                ],
                temperature=0.3,
                max_tokens=800,
            )
            raw = resp.choices[0].message.content.strip()
            json_match = re.search(r'\{[\s\S]*\}', raw)
            if json_match:
                return json.loads(json_match.group())
            return None
        except Exception as e:
            ui.warn(f"API 错误: {e}")
            return None

    async def analyze_batch(self, items: list) -> list[tuple]:
        """批量分析，返回 [(raw_id, scoring_dict), ...]"""
        results = []
        total = len(items)

        for idx, item in enumerate(items, 1):
            raw_id = item["id"]
            title = item.get("title", "")

            # 终端：分析中
            pending_text = f"分析中 [{idx}/{total}]"
            print(f"\r  {pending_text} {title[:40]}...", end="")

            scoring = await self.analyze_single(
                title=title,
                content=item.get("content", ""),
                platform=item.get("platform", ""),
                hot_metrics=json.loads(item.get("hot_metrics", "{}")) if item.get("hot_metrics") else None,
            )
            if scoring:
                results.append((raw_id, scoring))
                ui.item_scored(idx, total, title, scoring)
            else:
                results.append((raw_id, {"total": 0, "verdict": "丢弃", "scores": {}}))
                ui.warn(f"[{idx}/{total}] {title[:30]} → API失败，标记丢弃")

            await asyncio.sleep(0.5)

        return results
