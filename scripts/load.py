# scripts/load.py
import pandas as pd
from db_connect import get_connection
from psycopg2 import sql

def main():
    # Your original query kept intact
    query = """
    SELECT 
        u.first_name || ' ' || u.last_name AS officer_name,
        u.officer_number AS badge_id,
        DATE_TRUNC('week', te.date::date) AS week_of,
        SUM(CASE WHEN te.compensation_type = 'paid' THEN te.hours ELSE 0 END) AS regular_hrs,
        SUM(CASE WHEN te.compensation_type = 'comp_time' AND te.status = 'approved' THEN te.hours ELSE 0 END) AS ot_hrs,
        COALESCE(u.hourly_rate, 50.0) * 1.5 AS ot_rate,
        COALESCE(d.name, 'No Department') AS budget_code
    FROM time_entries te
    JOIN users u ON te.officer_id = u.id
    LEFT JOIN departments d ON u.department_id = d.id
    WHERE te.date >= '2025-01-01'
      AND te.compensation_type IN ('paid', 'comp_time')
    GROUP BY u.id, u.first_name, u.last_name, u.officer_number, DATE_TRUNC('week', te.date::date), u.hourly_rate, d.name
    HAVING SUM(te.hours) > 0
    ORDER BY week_of DESC, officer_name;
    """

    try:
        with get_connection() as conn:
            df = pd.read_sql_query(query, conn)
        df.to_csv("data/kpd_data.csv", index=False)
        print(f"✅ LOADED {len(df)} ROWS → data/kpd_data.csv")
        print(df.head(10))
    except Exception as e:
        print("❌ ERROR loading data:", e)

if __name__ == "__main__":
    main()
