#!/usr/bin/env python3
# Apply Sprint 1 v4 migration. Requires DATABASE_URL. Refuses otherwise. Additive only.
import os, sys
from urllib.parse import urlparse

def main():
    if not os.environ.get("DATABASE_URL"):
        sys.exit("ERROR: DATABASE_URL not set. Refusing to run migration without a target DB.")
    here = os.path.dirname(os.path.abspath(__file__))
    sql_path = os.path.join(here, "..", "db", "migrations", "001_v4_foundation.sql")
    sql = open(sql_path, encoding="utf-8").read()
    url = os.environ["DATABASE_URL"]
    try:
        import psycopg2
        conn = psycopg2.connect(url)
    except Exception:
        import pg8000
        p = urlparse(url)
        conn = pg8000.dbapi.connect(user=p.username or "postgres", password=p.password or "",
                                    host=p.hostname or "localhost", port=p.port or 5432,
                                    database=(p.path or "/postgres").lstrip("/"))
    cur = conn.cursor()
    applied = 0
    for chunk in sql.split(";"):
        body = chunk.strip()
        if not body or all(l.strip().startswith("--") or not l.strip() for l in body.splitlines()):
            continue
        cur.execute(body)
        applied += 1
    conn.commit()
    cur.close(); conn.close()
    print("Migration 001_v4_foundation applied (%d statements)." % applied)

if __name__ == "__main__":
    main()
