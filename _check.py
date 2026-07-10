import py_compile, sys
files = [
    r"D:\codex\sucai-master\collectors\douyin_sign.py",
    r"D:\codex\sucai-master\collectors\douyin.py",
    r"D:\codex\sucai-master\config.py",
    r"D:\codex\sucai-master\scheduler.py",
    r"D:\codex\sucai-master\web.py",
    r"D:\codex\sucai-master\settings_bridge.py",
]
errs = 0
for f in files:
    try:
        py_compile.compile(f, doraise=True)
        nm = f.rsplit(chr(92), 1)[-1]
        sys.stdout.write(f"OK: {nm}\n")
    except py_compile.PyCompileError as e:
        sys.stdout.write(f"ERR: {e}\n")
        errs += 1
sys.stdout.write("All OK\n" if errs == 0 else f"{errs} ERRORS\n")
