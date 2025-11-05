# scripts/connect.py
from psycopg2.extras import RealDictCursor
from db_connect import get_connection, version_check

def main():
    try:
        info = version_check()
        print("✅ CONNECTED!")
        print(f"   {info['version']}")
        print(f"   Server time: {info['now']}\n")

        with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                ORDER BY table_name;
            """)
            tables = [r["table_name"] for r in cur.fetchall()]
            print("Public tables:", tables)
    except Exception as e:
        print("❌ ERROR connecting or listing tables:", e)

if __name__ == "__main__":
    main()
