"""Run a manual backup or use --due HH:MM from a server-side scheduled task."""

import argparse
from datetime import datetime, time
import os
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dealerflow.backups import backup
from dealerflow.db import Database, DatabaseSettings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5432)
    parser.add_argument("--database", required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--mode", choices=["demo","live"], required=True)
    parser.add_argument("--sslmode", choices=["prefer","require","verify-full"], default="prefer")
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--pg-bin", type=Path)
    parser.add_argument("--retain", type=int, default=14)
    parser.add_argument("--due", type=time.fromisoformat)
    args = parser.parse_args()
    now = datetime.now(ZoneInfo("Asia/Dhaka"))
    if args.due and now.time() < args.due:
        return
    settings = DatabaseSettings(host=args.host, port=args.port, dbname=args.database, user=args.user,
                                mode=args.mode, sslmode=args.sslmode)
    db = Database(settings, os.getenv("DEALERFLOW_DB_PASSWORD"))
    try:
        with db.transaction() as connection:
            registry = connection.execute("SELECT mode FROM installation").fetchone()
            if not registry or registry["mode"] != args.mode:
                parser.error("Backup mode and database mode differ.")
        result = backup(db, args.folder, args.retain, args.pg_bin, now.date() if args.due else None)
        if result:
            print(result)
    finally:
        db.close()


if __name__ == "__main__":
    main()
