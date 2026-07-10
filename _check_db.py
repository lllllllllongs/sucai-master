import sqlite3
conn = sqlite3.connect(r"D:\codex\sucai-master\emotion_scout.db")
cur = conn.cursor()
cur.execute("SELECT key, substr(value, 1, 300) FROM settings WHERE key LIKE '%xhs%' OR key LIKE '%cookie%'")
rows = cur.fetchall()
for row in rows:
    print(f"{row[0]}: {row[1]}")
if not rows:
    print("No matching rows found")
conn.close()
