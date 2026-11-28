import sqlite3

conn = sqlite3.connect("ai_valet.db")
c = conn.cursor()

# Get all tables
c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
tables = c.fetchall()

print("=" * 60)
print("  AI VALET PLATFORM - DATABASE OVERVIEW")
print("  Database: ai_valet.db (SQLite)")
print("=" * 60)
print(f"\nTotal Tables: {len(tables)}\n")

for (table_name,) in tables:
    c.execute(f"SELECT COUNT(*) FROM [{table_name}]")
    row_count = c.fetchone()[0]
    
    c.execute(f"PRAGMA table_info([{table_name}])")
    columns = c.fetchall()
    
    print(f"--- {table_name} ({row_count} rows) ---")
    for col in columns:
        pk = " [PK]" if col[5] else ""
        nullable = "" if col[3] else " NULL"
        print(f"  {col[1]:30s} {col[2]:15s}{pk}{nullable}")
    print()

# Show sample data from key tables
print("=" * 60)
print("  SAMPLE DATA")
print("=" * 60)

sample_tables = ["users", "vehicles", "valet_staff", "parking_slots", "valet_tickets"]
for tbl in sample_tables:
    try:
        c.execute(f"SELECT * FROM [{tbl}] LIMIT 5")
        rows = c.fetchall()
        c.execute(f"PRAGMA table_info([{tbl}])")
        cols = [col[1] for col in c.fetchall()]
        if rows:
            print(f"\n--- {tbl} ---")
            # Print header
            header = " | ".join(f"{col[:20]:20s}" for col in cols[:6])
            print(f"  {header}")
            print(f"  {'-' * len(header)}")
            for row in rows:
                vals = " | ".join(f"{str(v)[:20]:20s}" for v in row[:6])
                print(f"  {vals}")
    except Exception as e:
        print(f"\n--- {tbl} --- Error: {e}")

conn.close()
