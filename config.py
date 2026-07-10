# -*- coding: utf-8 -*-
"""emotion-scout 配置文件 — 按平台/入口分级配置"""

# === DeepSeek API ===
DEEPSEEK_API_KEY = ""
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"

# === LLM 评分阈值 ===
CANDIDATE_THRESHOLD = 18       # 总分>=18 候选池
FRINGE_THRESHOLD = 12          # 12-17 边缘区
BATCH_ANALYZE_SIZE = 10        # 每次批量分析条数

# === 数据库 ===
DATABASE_PATH = "emotion_scout.db"

# === 调度频率（分钟）===
SCHEDULE_WEIBO = 30
SCHEDULE_ZHIHU = 120
SCHEDULE_BILIBILI = 120
SCHEDULE_HUPU = 120
SCHEDULE_CCTV_NEWS = 30
SCHEDULE_CCTV_PEOPLE = 120
SCHEDULE_DOUYIN = 30
SCHEDULE_ANALYZE = 5

# === Cookie ===
WEIBO_COOKIE = ""
ZHIHU_COOKIE = ""
BILIBILI_COOKIE = ""
DOUYIN_COOKIE = ""

# ============================================================
#  平台采集配置 — 每个入口独立配额 + 独立条件
# ============================================================

WEIBO_CONFIG = {
    # 入口1: 话题广场 — 高质量情感话题
    "topics": {
        "enabled": True,
        "max_items": 15,
        "topics": [
            "真实事件", "人间温暖", "这才是爱情", "平凡英雄",
            "感动中国", "励志人生", "凡人善举", "暖心瞬间",
        ],
        "desc": "话题广场热门微博",
    },
    # 入口2: 关键词搜索 — 按热度/实时搜索
    "keywords": {
        "enabled": True,
        "max_items": 30,
        "search_type": "real_time",  # default | real_time | popular
        "keywords": [
            "看哭了", "泪目", "破防", "这才是", "这辈子",
            "没想到", "感动", "暖心", "逆袭",
        ],
        "min_text_length": 30,       # 正文最少30字
        "desc": "关键词实时搜索",
    },
    # 入口3: 大V监控 — 高浓度情感内容账号
    "creators": {
        "enabled": False,            # 需要cookie，默认关闭
        "max_items": 10,
        "creator_ids": [
            "2803301701",  # 人民日报
            "2656274875",  # 央视新闻
            "7516756589",  # 真实故事计划
        ],
        "desc": "指定大V最新微博",
    },
    # 入口4: 热搜二次过滤
    "hot_search": {
        "enabled": True,
        "max_items": 10,
        "filter_keywords": ["感动", "泪目", "暖心", "励志", "破防", "英雄"],
        "desc": "热搜榜标题含情感词",
    },
}

ZHIHU_CONFIG = {
    # 入口1: 模板问题搜索
    "questions": {
        "enabled": True,
        "max_items": 20,
        "templates": [
            "有哪些让你感动的真实故事",
            "你见过最温暖的陌生人",
            "什么经历让你瞬间泪目",
            "真实的故事",
        ],
        "min_text_length": 20,
        "desc": "情感模板问题搜索",
    },
    # 入口2: 热榜过滤
    "hot_list": {
        "enabled": True,
        "max_items": 10,
        "filter_keywords": ["感动", "泪目", "温暖", "逆袭", "故事", "人间"],
        "desc": "知乎热榜情感过滤",
    },
    # 入口3: 话题广场
    "topics": {
        "enabled": True,
        "max_items": 10,
        "topic_ids": ["19551432", "19760830"],  # 人间百态, 真实故事
        "desc": "话题广场精选回答",
    },
    # 入口4: 盐选专栏（需cookie）
    "yanxuan": {
        "enabled": False,
        "max_items": 10,
        "desc": "盐选热门故事",
    },
}

BILIBILI_CONFIG = {
    # 入口1: 分区+标签搜索
    "tags": {
        "enabled": True,
        "max_items": 20,
        "tags": ["感动", "真实事件", "人物志", "励志"],
        "min_title_length": 10,
        "desc": "分区标签视频搜索",
    },
    # 入口2: 每周必看
    "weekly": {
        "enabled": True,
        "max_items": 10,
        "desc": "B站官方每周精选",
    },
    # 入口3: UP主监控
    "creators": {
        "enabled": False,
        "max_items": 10,
        "creator_ids": [
            "437068346",  # 食贫道
        ],
        "desc": "指定UP主最新视频",
    },
}

HUPU_CONFIG = {
    # 入口1: 步行街热帖
    "bxj_hot": {
        "enabled": True,
        "max_items": 20,
        "min_title_length": 8,
        "desc": "步行街首页热帖",
    },
    # 入口2: 关键词搜索
    "keywords": {
        "enabled": True,
        "max_items": 15,
        "keywords": ["分享一下", "我的经历", "真实故事"],
        "min_title_length": 8,
        "desc": "站内关键词搜索",
    },
}

CCTV_NEWS_CONFIG = {
    # 入口1: 关键词过滤 — 通过JSONP分页获取全部社会新闻后本地匹配关键词
    "keywords": {
        "enabled": True,
        "max_items": 20,
        "keywords": [
            "感动", "温暖", "励志", "英雄", "凡人善举",
        ],
        "min_text_length": 20,
        "desc": "JSONP分页获取社会新闻，本地匹配关键词",
    },
}

CCTV_PEOPLE_CONFIG = {
    # 入口1: 关键词过滤 — 通过JSONP分页获取全部人物报道后本地匹配关键词
    "keywords": {
        "enabled": True,
        "max_items": 20,
        "keywords": [
            "人物", "故事", "人生", "奋斗", "奉献",
        ],
        "min_text_length": 20,
        "desc": "JSONP分页获取人物报道，本地匹配关键词",
    },
}
DOUYIN_CONFIG = {
    # 入口1: 关键词搜索
    "search": {
        "enabled": True,
        "max_items": 20,
        "keywords": [
            "感动", "励志", "真实故事", "逆袭", "人生",
        ],
        "min_text_length": 10,
        "desc": "抖音关键词搜索视频",
    },
    # 入口2: 指定视频（支持链接/短链/纯ID）
    "detail": {
        "enabled": False,
        "max_items": 10,
        "video_ids": [
            # 填写抖音视频链接或纯ID
        ],
        "desc": "指定视频链接/短链/ID抓取详情",
    },
    # 入口3: 创作者监控（需Cookie）
    "creator": {
        "enabled": False,
        "max_items": 10,
        "creator_ids": [
            # 填写创作者主页链接或sec_user_id
        ],
        "desc": "指定创作者最新视频",
    },
}

# === 小红书 ===
XHS_COOKIE = ""

XHS_CONFIG = {
    # 入口1: 关键词搜索
    "search": {
        "enabled": True,
        "max_items": 20,
        "keywords": [
            "感动", "励志", "真实故事", "温暖",
        ],
        "min_text_length": 10,
        "desc": "小红书关键词搜索笔记",
    },
    # 入口2: 指定笔记（需完整链接）
    "detail": {
        "enabled": False,
        "max_items": 10,
        "note_urls": [
            # 填写小红书笔记链接
        ],
        "desc": "指定笔记链接抓取详情",
    },
    # 入口3: 创作者监控（需Cookie）
    "creator": {
        "enabled": False,
        "max_items": 10,
        "creator_urls": [
            # 填写创作者主页链接
        ],
        "desc": "指定创作者最新笔记",
    },
}
