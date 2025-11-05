# scripts/db_connect.py
import os
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

# Load .env into the environment (works in Jupyter, VS Code, or CLI)
load_dotenv()

def get_connection():
    """
    Returns a psycopg2 connection using DATABASE_URL from .env.
    Ensures SSL is required (DigitalOcean/Neon compliant).
    """
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Make sure .env is loaded.")

    # If the URL doesn't specify sslmode, enforce it.
    if "sslmode=" not in url:
        connector = psycopg2.connect(url, sslmode="require")
    else:
        connector = psycopg2.connect(url)

    return connector

def version_check():
    """Quick check to verify connectivity."""
    with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT version() AS version, NOW() AS now;")
        return cur.fetchone()
