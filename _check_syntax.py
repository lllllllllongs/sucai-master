import py_compile
files = [
    r"D:\codex\sucai-master\config.py",
    r"D:\codex\sucai-master\collectors\cctv_news.py",
    r"D:\codex\sucai-master\collectors\cctv_people.py",
    r"D:\codex\sucai-master\scheduler.py",
]
for f in files:
    try:
        py_compile.compile(f, doraise=True)
        print(f"OK: {f.split(chr(92))[-1]}")
    except py_compile.PyCompileError as e:
        print(f"ERROR: {e}")
