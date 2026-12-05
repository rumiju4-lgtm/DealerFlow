import os
from pathlib import Path
import re
import shutil
import subprocess
from datetime import datetime, timedelta
from uuid import uuid4

import psycopg

from .db import BusinessError, audit
from .domain import require, today


def executable(name, directory=None):
    binary = name + ".exe" if os.name == "nt" else name
    if directory:
        candidates = [Path(directory) / binary]
    else:
        located = shutil.which(binary)
        candidates = [Path(located)] if located else []
        if os.name == "nt":
            root = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "PostgreSQL"
            versions = [path for path in root.glob("*") if path.name.isdigit()]
            candidates.extend(path / "bin" / binary for path in sorted(
                versions, key=lambda path: int(path.name), reverse=True))
    for path in candidates:
        if path.is_file():
            return str(path)
    raise BusinessError(f"PostgreSQL tool {name} was not found. Set the PostgreSQL bin folder.",
                        f"PostgreSQL-এর {name} পাওয়া যায়নি। PostgreSQL bin ফোল্ডার দিন।")


def run(db, binary, flags, database=None, directory=None):
    config = db.settings
    env = os.environ.copy()
    if db.password:
        env["PGPASSWORD"] = db.password
    env["PGSSLMODE"] = config.sslmode
    command = [executable(binary, directory), *flags]
    if database:
        command[1:1] = ["--host", config.host, "--port", str(config.port),
                        "--username", config.user, "--dbname", database, "--no-password"]
    result = subprocess.run(command, env=env, text=True, errors="replace", capture_output=True,
                            timeout=900, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        message = result.stderr.strip()[-1500:]
        raise BusinessError(f"{binary} failed. {message}", f"{binary} ব্যর্থ হয়েছে। {message}")


def backup(db, folder, retain=14, directory=None, scheduled=None, session=None):
    require(1 <= retain <= 3650, "Retention must be between 1 and 3650 days.",
            "ব্যাকআপ রাখার সময় ১ থেকে ৩৬৫০ দিনের মধ্যে দিন।")
    with db.transaction(session, "backup") as connection:
        row = connection.execute(
            """INSERT INTO backup_job (scheduled_for,status) VALUES (%s,'running')
               ON CONFLICT (scheduled_for) DO UPDATE SET status='running',started_at=clock_timestamp()
               WHERE backup_job.status='failed' OR
                     (backup_job.status='running' AND backup_job.started_at<clock_timestamp()-interval '30 minutes')
               RETURNING id""", (scheduled,),
        ).fetchone()
        if not row:
            return None
        identifier = row["id"]
        if session:
            audit(connection, session, "start", "backup", identifier)
    folder = Path(folder).expanduser().resolve()
    safe_database = re.sub(r"[^a-zA-Z0-9_-]", "_",db.settings.dbname)[:63]
    prefix = f"DealerFlow-{db.settings.mode}-{safe_database}-"
    final = folder / f"{prefix}{today():%Y%m%d}-{datetime.now():%H%M%S}-{uuid4().hex[:8]}.dump"
    partial = final.with_suffix(".partial")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        run(db, "pg_dump", ["--format=custom","--no-owner","--no-acl","--file",str(partial)],
            db.settings.dbname, directory)
        run(db, "pg_restore", ["--list",str(partial)], directory=directory)
        partial.replace(final)
    except Exception as error:
        partial.unlink(missing_ok=True)
        with db.transaction() as connection:
            connection.execute("UPDATE backup_job SET status='failed',detail=%s WHERE id=%s",
                               (str(error)[:1500], identifier))
        raise
    warnings = []
    deadline = today() - timedelta(days=retain)
    for item in folder.glob(f"{prefix}*.dump"):
        match = re.fullmatch(re.escape(prefix) + r"(\d{8})-\d{6}-[0-9a-f]{8}\.dump", item.name)
        if not match or item.is_symlink():
            continue
        try:
            if datetime.strptime(match[1], "%Y%m%d").date() < deadline:
                item.unlink()
        except (OSError, ValueError) as error:
            warnings.append(str(error))
    with db.transaction() as connection:
        connection.execute("UPDATE backup_job SET status='success',path=%s,detail=%s WHERE id=%s",
                           (str(final), "\n".join(warnings)[:1500], identifier))
    return final


def restore(db, session, archive, destination, directory=None):
    require(re.fullmatch(r"[a-z][a-z0-9_]{0,62}", destination or "") and
            destination != db.settings.dbname and destination not in {"postgres","template0","template1"},
            "Enter a different, empty PostgreSQL database name.", "আলাদা ও খালি PostgreSQL ডেটাবেসের নাম দিন।")
    with db.transaction(session, "admin"):
        pass
    archive = Path(archive).resolve()
    require(archive.is_file(), "Choose an existing DealerFlow backup.", "বিদ্যমান DealerFlow ব্যাকআপ ফাইল বেছে নিন।")
    with psycopg.connect(**(db.settings.parameters(db.password) | {"dbname": destination})) as connection:
        has_data = connection.execute(
            """SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
               WHERE n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg_%%'
                 AND c.relkind IN ('r','v','m','p','f') LIMIT 1""",
        ).fetchone()
        require(not has_data, "The restore database must be empty.", "রিস্টোরের ডেটাবেসটি খালি হতে হবে।")
    run(db, "pg_restore", ["--list",str(archive)], directory=directory)
    run(db, "pg_restore", ["--single-transaction","--exit-on-error","--no-owner","--no-acl",str(archive)],
        destination, directory)
    with psycopg.connect(**(db.settings.parameters(db.password) | {"dbname": destination})) as connection:
        registry = connection.execute("SELECT mode,schema_version FROM dealerflow.installation").fetchone()
        require(registry and registry[1] == 1, "Verify this backup before switching databases.",
                "ডেটাবেস বদলানোর আগে এই ব্যাকআপটি যাচাই করুন।")
    with db.transaction(session, "admin") as connection:
        audit(connection, session, "restore", "backup", destination, mode=registry[0])
    return destination
