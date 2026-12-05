"""Create the portable demo workbook and seed a separate PostgreSQL demo database."""

import argparse
from getpass import getpass
import os
from pathlib import Path
import sys

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dealerflow.db import Database, DatabaseSettings, prepare_database
from dealerflow.demo import seed_demo


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=5432, type=int)
    parser.add_argument("--database", default="dealerflow_demo")
    parser.add_argument("--user", default="postgres")
    parser.add_argument("--create", action="store_true")
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--workbook", type=Path, default=Path("demo-output/dealerflow-opening.xlsx"))
    args = parser.parse_args()
    settings = DatabaseSettings(host=args.host, port=args.port, dbname=args.database, user=args.user)
    password = os.getenv("DEALERFLOW_DB_PASSWORD") or getpass("PostgreSQL password (blank uses pgpass): ") or None
    admin = os.getenv("DEALERFLOW_ADMIN_PASSWORD") or getpass("New demo admin password (blank for existing): ") or None
    if args.reset:
        if not admin or len(admin) < 10:
            parser.error("Enter a replacement admin password of at least 10 characters for reset.")
        with psycopg.connect(**settings.parameters(password)) as connection:
            connection.execute("SELECT pg_advisory_xact_lock(640071, 2)")
            mode = connection.execute("SELECT mode FROM dealerflow.installation").fetchone()
            if not mode or mode[0] != "demo" or input(f"Type {args.database} to reset its demo data: ") != args.database:
                parser.error("Demo reset confirmation failed.")
            connection.execute("DROP SCHEMA dealerflow CASCADE")
    prepare_database(settings, password, admin, args.create)
    args.workbook.parent.mkdir(parents=True, exist_ok=True)
    db = Database(settings, password)
    try:
        print("Demo records loaded." if seed_demo(db, args.workbook) else "Demo records already exist.")
        print(args.workbook.resolve())
    finally:
        db.close()


if __name__ == "__main__":
    main()
