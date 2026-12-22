"""Helper script to ensure fieldops role and fieldops_browser_qa database exist on local PostgreSQL."""
import os

import psycopg
from psycopg import sql


def _require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Environment variable {name} is required.")
    return value


def main():
    admin_password = _require_env("POSTGRES_ADMIN_PASSWORD")
    fieldops_password = _require_env("FIELDOPS_DB_PASSWORD")
    host = os.environ.get("POSTGRES_HOST", "localhost")
    port = os.environ.get("POSTGRES_PORT", "5432")
    admin_user = os.environ.get("POSTGRES_ADMIN_USER", "postgres")

    conn = psycopg.connect(
        host=host,
        port=port,
        user=admin_user,
        password=admin_password,
        dbname="postgres",
        autocommit=True,
    )
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname='fieldops'")
    if not cur.fetchone():
        cur.execute(
            sql.SQL("CREATE ROLE fieldops WITH LOGIN PASSWORD {} SUPERUSER CREATEDB").format(
                sql.Literal(fieldops_password)
            )
        )
        print("Created role fieldops")
    else:
        cur.execute(
            sql.SQL("ALTER ROLE fieldops WITH LOGIN PASSWORD {} SUPERUSER CREATEDB").format(
                sql.Literal(fieldops_password)
            )
        )
        print("Updated role fieldops")

    cur.execute("SELECT 1 FROM pg_database WHERE datname='fieldops_browser_qa'")
    if not cur.fetchone():
        cur.execute("CREATE DATABASE fieldops_browser_qa OWNER fieldops")
        print("Created database fieldops_browser_qa")
    else:
        print("Database fieldops_browser_qa already exists")
    conn.close()

    conn2 = psycopg.connect(
        host=host,
        port=port,
        user="fieldops",
        password=fieldops_password,
        dbname="fieldops_browser_qa",
    )
    print("Connected successfully as fieldops to fieldops_browser_qa!")
    conn2.close()


if __name__ == "__main__":
    main()
