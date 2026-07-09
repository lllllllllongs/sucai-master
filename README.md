# emotion-scout

情感热点素材自动采集系统。定时采集微博/知乎/B站/虎扑的情感故事，
DeepSeek API 五维度评分筛选，Web 配置 + 人工精选，Markdown 导出。

---

## 快速使用

```bash
pip install -r requirements.txt
python run.py
```
浏览器打开 `http://127.0.0.1:8765` → ⚙️配置 → 填 Cookie → 采集 → 审阅 → 导出。

---

## 数据存储

所有数据在 `emotion_scout.db`（SQLite 单文件，项目根目录）：

| 表 | 内容 |
|----|------|
| `raw_content` | 原始采集数据 |
| `candidates` | AI评分后的候选（含五维度分数） |
| `curated` | 已收录素材 |
| `settings` | 运行时配置 |

---

## Cookie 配置

| 平台 | 需要 Cookie？ | 获取方法 |
|------|:---:|------|
| 微博 | ⚠️ 必须 | 登录 m.weibo.cn → F12 → Application → Cookies |
| 知乎 | ⚠️ 必须 | 登录 zhihu.com → F12 → Application → Cookies |
| B站 | 可选 | 不填也能搜（基础搜索可用），填了更稳定 |
| 虎扑 | 不需要 | 直接可用 |

在 `http://127.0.0.1:8765/settings` 页面粘贴后保存。

---

## 配置页面功能

- **入口开关**：每个采集入口独立启用/禁用
- **配额调整**：每条入口的采集条数
- **关键词自定义**：话题/关键词/模板问题均可修改
- **Cookie 管理**：粘贴 + 保存

---

## 评分

五维度 0-5 分：情绪钩子 · 叙事张力 · 传播基因 · 改编空间 · 稀缺性
≥18 候选池 | 12-17 边缘区 | <12 丢弃

## 参考

[MediaCrawler](https://github.com/NanmiCoder/MediaCrawler) · [weibo-crawler](https://github.com/dataabc/weibo-crawler) · [RSSHub](https://github.com/DIYgod/RSSHub)