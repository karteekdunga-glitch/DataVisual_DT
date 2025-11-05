# server/main.py
# FastAPI backend matching your Captain pages (DigitalOcean Postgres)
# pip install fastapi uvicorn psycopg2-binary python-dotenv

import os
from datetime import datetime, date, timedelta
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import psycopg2
from psycopg2.pool import SimpleConnectionPool
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv, find_dotenv

# --- env & db pool ---
load_dotenv(find_dotenv(usecwd=True))
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL missing in environment/.env")
POOL = SimpleConnectionPool(minconn=1, maxconn=8, dsn=DATABASE_URL, sslmode="require")

def q(sql: str, params: Tuple | Dict | None = None) -> List[Dict[str, Any]]:
    conn = POOL.getconn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params or ())
            return cur.fetchall()
    finally:
        POOL.putconn(conn)

app = FastAPI(title="Captain Analytics API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- Models (match your TSX usage) ----------
class Department(BaseModel):
    id: str
    name: str
    code: Optional[str] = None

class Squad(BaseModel):
    id: str
    name: str
    code: Optional[str] = None
    departmentId: str

class User(BaseModel):
    id: str
    firstName: str
    lastName: str
    officerNumber: Optional[str] = None
    role: str
    departmentId: Optional[str] = None
    squadId: Optional[str] = None

class TimeEntry(BaseModel):
    id: str
    officerId: str
    type: str                   # "overtime" | "off_duty"
    date: date
    hours: float
    status: str                 # "approved" | "pending" | "denied"
    description: Optional[str] = None
    overtimeType: Optional[str] = None  # "mandatory" | "voluntary" | "court_ordered" | "training"
    bureauWorked: Optional[str] = None
    districtWorked: Optional[str] = None
    squadWorked: Optional[str] = None
    compensationType: Optional[str] = None
    chargeCodeId: Optional[str] = None

# ---------- Helpers ----------
def monday_of(dt: date) -> date:
    return dt - timedelta(days=dt.weekday())

def current_week_bounds(now: Optional[date] = None) -> Tuple[date, date]:
    today = now or date.today()
    start = monday_of(today)
    end = start + timedelta(days=7)  # exclusive
    return start, end

def _filters_sql(dept: Optional[str], squad: Optional[str]) -> Tuple[str, Dict[str, Any]]:
    where = []
    params: Dict[str, Any] = {}
    if dept and dept != "all":
        where.append("u.department_id = %(dept)s")
        params["dept"] = dept
    if squad and squad != "all":
        where.append("u.squad_id = %(squad)s")
        params["squad"] = squad
    return (" AND " + " AND ".join(where)) if where else "", params

def _range_sql(start_iso: str, end_iso: str) -> Tuple[str, Dict[str, Any]]:
    params = {"start": start_iso, "end": end_iso}
    return " AND te.date >= %(start)s AND te.date < %(end)s", params

# ---------- Reference endpoints used by your components ----------
@app.get("/api/departments", response_model=List[Department])
def get_departments():
    rows = q("""SELECT id::text AS id, name, code FROM departments ORDER BY name;""")
    return rows

@app.get("/api/departments/{dept_id}/squads", response_model=List[Squad])
def get_squads(dept_id: str):
    rows = q("""
        SELECT id::text AS id, name, code, department_id::text AS "departmentId"
        FROM squads
        WHERE department_id = %s
        ORDER BY name;
    """, (dept_id,))
    return rows

@app.get("/api/users", response_model=List[User])
def get_users():
    rows = q("""
        SELECT id::text AS id,
               first_name AS "firstName",
               last_name  AS "lastName",
               officer_number AS "officerNumber",
               role,
               department_id::text AS "departmentId",
               squad_id::text AS "squadId"
        FROM users
        ORDER BY last_name, first_name;
    """)
    return rows

@app.get("/api/charge-codes")
def get_charge_codes():
    return q("""SELECT id::text AS id, code, description FROM charge_codes ORDER BY code;""")

@app.get("/api/time-entries/all-for-approvals", response_model=List[TimeEntry])
def all_time_entries_for_approvals():
    rows = q("""
        SELECT te.id::text AS id,
               te.officer_id::text AS "officerId",
               te.type,
               te.date::date AS date,
               te.hours::float AS hours,
               te.status,
               te.description,
               te.ot_type AS "overtimeType",
               te.bureau AS "bureauWorked",
               te.district AS "districtWorked",
               te.squad AS "squadWorked",
               te.comp_type AS "compensationType",
               te.charge_code_id::text AS "chargeCodeId"
        FROM time_entries te
        ORDER BY te.date DESC, te.created_at DESC;
    """)
    return rows

# ---------- Captain Dashboard: Weekly Hours ----------
@app.get("/api/analytics/weekly-hours")
def weekly_hours(departmentId: Optional[str] = None, squadId: Optional[str] = None):
    start, end = current_week_bounds()
    extra, params = _filters_sql(departmentId, squadId)
    params.update({"start": start.isoformat(), "end": end.isoformat()})

    rows = q(f"""
        WITH base AS (
            SELECT te.officer_id,
                   u.first_name, u.last_name, u.officer_number, u.department_id, u.squad_id,
                   te.type,
                   te.hours::float AS hours
            FROM time_entries te
            JOIN users u ON u.id = te.officer_id
            WHERE te.status IN ('approved','denied')
              AND te.date >= %(start)s AND te.date < %(end)s
              {extra}
        ),
        agg AS (
            SELECT officer_id,
                   SUM(CASE WHEN type='overtime' THEN hours ELSE 0 END) AS overtime_hours,
                   SUM(CASE WHEN type='off_duty' THEN hours ELSE 0 END) AS off_duty_hours,
                   SUM(hours) AS total_hours
            FROM base
            GROUP BY officer_id
        )
        SELECT
            json_build_object(
              'id', b.officer_id::text,
              'firstName', b.first_name,
              'lastName',  b.last_name,
              'officerNumber', b.officer_number,
              'departmentId', b.department_id::text,
              'squadId', b.squad_id::text
            ) AS officer,
            a.total_hours      AS "totalHours",
            (a.total_hours - a.overtime_hours - a.off_duty_hours) AS "regularHours",
            a.overtime_hours   AS "overtimeHours",
            a.off_duty_hours   AS "offDutyHours",
            %(start)s::date    AS "weekStart",
            (a.total_hours >= 30 AND a.total_hours < 40) AS "isWarning",
            (a.total_hours >= 40) AS "isViolation"
        FROM agg a
        JOIN (
          SELECT DISTINCT ON (officer_id)
                 officer_id, first_name, last_name, officer_number, department_id, squad_id
          FROM base
        ) b ON b.officer_id = a.officer_id
        ORDER BY a.total_hours DESC;
    """, params)

    return rows

# ---------- Captain Analytics: Metrics / Trends / Breakdown / Fatigue ----------
@app.get("/api/analytics/metrics")
def analytics_metrics(
    startDate: str = Query(...),
    endDate: str   = Query(...),
    departmentId: Optional[str] = None,
    squadId: Optional[str] = None,
):
    extra, params = _filters_sql(departmentId, squadId)
    range_sql, range_params = _range_sql(startDate, endDate)
    params.update(range_params)

    # budgets: assume overtime is 1.5x a base rate when paid; adapt if you store actual rate per entry
    rows = q(f"""
        WITH base AS (
            SELECT te.*, u.hourly_rate, u.id AS uid
            FROM time_entries te
            JOIN users u ON u.id = te.officer_id
            WHERE te.status = 'approved' {range_sql} {extra}
        )
        SELECT
          COALESCE(SUM(hours)::float,0) AS "totalHours",
          COALESCE(SUM(CASE WHEN type='overtime' THEN hours END)::float,0) AS "overtimeHours",
          COALESCE(SUM(CASE WHEN type='off_duty' THEN hours END)::float,0) AS "offDutyHours",
          GREATEST(COALESCE(SUM(hours)::float,0) - 
                   COALESCE(SUM(CASE WHEN type IN ('overtime','off_duty') THEN hours END)::float,0), 0) AS "regularHours",
          COALESCE(SUM(CASE WHEN type='overtime' THEN hours * hourly_rate * 1.5 END)::float,0) AS "overtimeBudget",
          COALESCE(SUM(CASE WHEN type='off_duty' THEN hours * hourly_rate END)::float,0) AS "offDutyBudget",
          COALESCE(SUM(CASE WHEN type NOT IN ('overtime','off_duty') THEN hours * hourly_rate END)::float,0) AS "regularBudget",
          0 AS "totalBudget",
          0 AS "offersAtRisk",
          0 AS "violations",
          0 AS "warnings"
        FROM base;
    """, params)
    m = rows[0] if rows else {}
    # fill derived:
    m["totalBudget"] = float(m.get("regularBudget",0) + m.get("overtimeBudget",0) + m.get("offDutyBudget",0))
    # simple flags: count officers with >=30 or >=40 hours in window
    counts = q(f"""
        SELECT
          SUM(CASE WHEN sum_hours >= 30 AND sum_hours < 40 THEN 1 ELSE 0 END) AS warnings,
          SUM(CASE WHEN sum_hours >= 40 THEN 1 ELSE 0 END) AS violations
        FROM (
          SELECT te.officer_id, SUM(te.hours)::float AS sum_hours
          FROM time_entries te
          JOIN users u ON u.id = te.officer_id
          WHERE te.status='approved' {range_sql} {extra}
          GROUP BY te.officer_id
        ) s;
    """, params)[0]
    m["warnings"] = int(counts["warnings"] or 0)
    m["violations"] = int(counts["violations"] or 0)
    m["offersAtRisk"] = m["warnings"]  # aligns with your card naming
    return m

@app.get("/api/analytics/trends")
def analytics_trends(
    startDate: str = Query(...),
    endDate: str   = Query(...),
    departmentId: Optional[str] = None,
    squadId: Optional[str] = None,
):
    extra, params = _filters_sql(departmentId, squadId)
    range_sql, range_params = _range_sql(startDate, endDate)
    params.update(range_params)

    rows = q(f"""
        SELECT
          d::date AS date,
          COALESCE(SUM(CASE WHEN te.type='overtime' THEN te.hours END)::float,0) AS "overtimeHours",
          COALESCE(SUM(CASE WHEN te.type='off_duty' THEN te.hours END)::float,0) AS "offDutyHours",
          COALESCE(SUM(te.hours)::float,0) AS hours,
          0::float AS budget,
          0::float AS "regularHours",
          0::float AS "regularBudget",
          0::float AS "overtimeBudget",
          0::float AS "offDutyBudget"
        FROM generate_series(%(start)s::date, (%(end)s::date - INTERVAL '1 day')::date, INTERVAL '1 day') d
        LEFT JOIN time_entries te
          ON te.date = d::date
         AND te.status='approved' {extra}
        GROUP BY d
        ORDER BY d;
    """, params)
    return rows

@app.get("/api/analytics/overtime-breakdown")
def overtime_breakdown(
    startDate: str = Query(...),
    endDate: str   = Query(...),
    departmentId: Optional[str] = None,
    squadId: Optional[str] = None,
):
    extra, params = _filters_sql(departmentId, squadId)
    range_sql, range_params = _range_sql(startDate, endDate)
    params.update(range_params)

    rows = q(f"""
        WITH base AS (
          SELECT te.*, u.hourly_rate
          FROM time_entries te
          JOIN users u ON u.id = te.officer_id
          WHERE te.status='approved' {range_sql} {extra} AND te.type='overtime'
        )
        SELECT
          COALESCE(SUM(CASE WHEN ot_type='Mandatory' OR ot_type='mandatory' THEN hours END)::float,0) AS mandatory,
          COALESCE(SUM(CASE WHEN ot_type='Voluntary' OR ot_type='voluntary' THEN hours END)::float,0) AS voluntary,
          COALESCE(SUM(CASE WHEN ot_type='Court-Ordered' OR ot_type='court_ordered' THEN hours END)::float,0) AS "courtOrdered",
          COALESCE(SUM(CASE WHEN ot_type='Training' OR ot_type='training' THEN hours END)::float,0) AS training,
          COALESCE(SUM(CASE WHEN ot_type ILIKE 'mandatory' THEN hours * hourly_rate * 1.5 END)::float,0) AS "mandatoryBudget",
          COALESCE(SUM(CASE WHEN ot_type ILIKE 'voluntary' THEN hours * hourly_rate * 1.5 END)::float,0) AS "voluntaryBudget",
          COALESCE(SUM(CASE WHEN ot_type ILIKE 'court%' THEN hours * hourly_rate * 1.5 END)::float,0) AS "courtOrderedBudget",
          COALESCE(SUM(CASE WHEN ot_type ILIKE 'training' THEN hours * hourly_rate * 1.5 END)::float,0) AS "trainingBudget"
        FROM base;
    """, params)
    return rows[0] if rows else {
        "mandatory":0,"voluntary":0,"courtOrdered":0,"training":0,
        "mandatoryBudget":0,"voluntaryBudget":0,"courtOrderedBudget":0,"trainingBudget":0
    }

@app.get("/api/analytics/fatigue")
def fatigue(
    departmentId: Optional[str] = None,
    squadId: Optional[str] = None,
):
    # last 8 weeks window
    end = date.today()
    start = end - timedelta(weeks=8)
    extra, params = _filters_sql(departmentId, squadId)
    params.update({"start": start.isoformat(), "end": end.isoformat()})

    rows = q(f"""
        WITH base AS (
          SELECT te.officer_id, te.date::date AS d, te.hours::float AS h,
                 u.first_name, u.last_name
          FROM time_entries te
          JOIN users u ON u.id = te.officer_id
          WHERE te.status='approved' AND te.date >= %(start)s AND te.date < %(end)s {extra}
        ),
        weekly AS (
          SELECT officer_id, date_trunc('week', d)::date AS wk, SUM(h)::float AS wh
          FROM base GROUP BY officer_id, date_trunc('week', d)
        ),
        flags AS (
          SELECT officer_id,
                 SUM(CASE WHEN wh > 40 THEN 1 ELSE 0 END) FILTER (WHERE wk >= (date_trunc('week', %(end)s::date) - INTERVAL '21 days')) AS high_recent_3,
                 COALESCE(MAX(CASE WHEN wk = date_trunc('week', %(end)s::date) THEN wh END),0) AS current_week_hours
          FROM weekly
          GROUP BY officer_id
        )
        SELECT b.officer_id::text AS "officerId",
               (SELECT first_name FROM base WHERE officer_id=b.officer_id LIMIT 1) || ' ' ||
               (SELECT last_name  FROM base WHERE officer_id=b.officer_id LIMIT 1) AS "officerName",
               f.high_recent_3 AS "consecutiveHighWeeks",
               f.current_week_hours AS "currentWeekHours",
               LEAST(100, ROUND( (f.current_week_hours/40.0)*100 + f.high_recent_3*10 )) AS "fatigueScore"
        FROM base b
        JOIN flags f ON f.officer_id=b.officer_id
        GROUP BY b.officer_id, "officerName", f.high_recent_3, f.current_week_hours
        ORDER BY "fatigueScore" DESC;
    """, params)
    # distinct by officer
    seen, out = set(), []
    for r in rows:
        if r["officerId"] in seen: continue
        seen.add(r["officerId"]); out.append(r)
    return out

# ---------- run ----------
# uvicorn server.main:app --reload
