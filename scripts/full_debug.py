# scripts/full_debug.py
from db_connect import get_connection
from psycopg2.extras import RealDictCursor

def main():
    try:
        with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            print("1. ALL USERS:")
            cur.execute("SELECT id, first_name, last_name, officer_number, department_id, hourly_rate FROM users;")
            for row in cur.fetchall():
                print("  →", (row["id"], row["first_name"], row["last_name"], row["officer_number"], row["department_id"], row["hourly_rate"]))

            print("\n2. ALL DEPARTMENTS:")
            cur.execute("SELECT id, name, code FROM departments;")
            for row in cur.fetchall():
                print("  →", (row["id"], row["name"], row["code"]))

            print("\n3. time_entries (last 10 by date):")
            cur.execute("""
                SELECT officer_id, compensation_type, hours, date, status
                FROM time_entries
                ORDER BY date DESC
                LIMIT 10;
            """)
            for row in cur.fetchall():
                print("  →", (row["officer_id"], row["compensation_type"], row["hours"], row["date"], row["status"]))
    except Exception as e:
        print("❌ ERROR:", e)

if __name__ == "__main__":
    main()
