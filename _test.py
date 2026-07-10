import sys
sys.path.insert(0, r"D:\codex\sucai-master")
try:
    import config
    print("config.DOUYIN_CONFIG:", "OK" if hasattr(config, "DOUYIN_CONFIG") else "MISSING")
except Exception as e:
    print("config import error:", e)

try:
    from collectors.douyin_sign import get_web_id
    print("douyin_sign:", "OK")
except Exception as e:
    print("douyin_sign error:", e)

try:
    from collectors.douyin import DouyinCollector
    print("douyin collector:", "OK")
except Exception as e:
    print("douyin collector error:", e)
