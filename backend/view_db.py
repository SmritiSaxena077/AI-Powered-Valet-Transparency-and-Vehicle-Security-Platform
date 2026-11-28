import sqlite3
import sys

DB_PATH = "ai_valet.db"
conn = sqlite3.connect(DB_PATH)
c = conn.cursor()

# Get all tables
c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
tables = [r[0] for r in c.fetchall()]

print("=" * 50)
print("  AI VALET DATABASE VIEWER")
print("=" * 50)

for table in tables:
    c.execute(f"SELECT COUNT(*) FROM [{table}]")
    count = c.fetchone()[0]
    print(f"  {tables.index(table)+1}. {table} ({count} rows)")

print(f"\n  0. View ALL tables")
print(f"  q. Quit")
print("=" * 50)

choice = input("\nEnter table number (or 0 for all): ").strip()

if choice.lower() == 'q':
    sys.exit()

if choice == '0':
    selected = tables
else:
    try:
        idx = int(choice) - 1
        selected = [tables[idx]]
    except:
        print("Invalid choice")
        sys.exit()

for table in selected:
    c.execute(f"PRAGMA table_info([{table}])")
    cols = [col[1] for col in c.fetchall()]
    
    c.execute(f"SELECT * FROM [{table}]")
    rows = c.fetchall()
    
    print(f"\n{'='*50}")
    print(f"  TABLE: {table} ({len(rows)} rows)")
    print(f"{'='*50}")
    print(f"  Columns: {', '.join(cols)}")
    print(f"{'-'*50}")
    
    for row in rows:
        print()
        for col_name, val in zip(cols, row):
            display = str(val)
            if col_name == 'hashed_password':
                display = display[:20] + "... (hidden)"
            if len(display) > 60:
                display = display[:60] + "..."
            print(f"    {col_name:30s}: {display}")
    
    if not rows:
        print("    (empty table)")

conn.close()
print(f"\n{'='*50}")
print("  Done!")
