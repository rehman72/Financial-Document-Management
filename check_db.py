import sqlite3

# Connect to the database
conn = sqlite3.connect('financial_docs.db')
cursor = conn.cursor()

# Get all table names
cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
tables = cursor.fetchall()

print("Database Tables:")
for table in tables:
    print(f"- {table[0]}")

    # Get table structure
    cursor.execute(f"PRAGMA table_info({table[0]})")
    columns = cursor.fetchall()
    if columns:
        print("  Columns:")
        for col in columns:
            print(f"    {col[1]} ({col[2]})")
    print()

conn.close()