# scripts/inspect.py
import psycopg2
from dotenv import load_dotenv
import os

load_dotenv()
url = os.getenv('DATABASE_URL')

conn = psycopg2.connect(url)
cur = conn.cursor()

tables = ['time_entries', 'sessions', 'users', 'departments']

for table in tables:
    print(f"\n--- COLUMNS IN {table.upper()} ---")
    cur.execute(f"""
        SELECT column_name, data_type 
        FROM information_schema.columns 
        WHERE table_name = '{table}' 
        ORDER BY ordinal_position;
    """)
    for col in cur.fetchall():
        print(f"  {col[0]:25} {col[1]}")

cur.close()
conn.close()