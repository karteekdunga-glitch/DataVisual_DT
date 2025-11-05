# scripts/check_enums.py
from db_connect import get_connection
from psycopg2.extras import RealDictCursor

def main():
    try:
        with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            print("COMPENSATION_TYPE VALUES:")
            cur.execute("SELECT unnest(enum_range(NULL::compensation_type)) AS value;")
            for r in cur.fetchall():
                print("  →", r["value"])

            print("\nSTATUS VALUES:")
            cur.execute("SELECT unnest(enum_range(NULL::status)) AS value;")
            for r in cur.fetchall():
                print("  →", r["value"])

            print("\nSAMPLE time_entries:")
            cur.execute("SELECT compensation_type, status, hours FROM time_entries LIMIT 5;")
            for r in cur.fetchall():
                print("  →", (r["compensation_type"], r["status"], r["hours"]))
    except Exception as e:
        print("❌ ERROR:", e)

if __name__ == "__main__":
    main()
