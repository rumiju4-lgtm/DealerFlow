from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import pbkdf2_hmac
from hmac import compare_digest
from pathlib import Path
from secrets import token_hex

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field


class BusinessError(ValueError):
    def __init__(self, english, bangla):
        super().__init__(english)
        self.bangla = bangla


class DatabaseSettings(BaseModel):
    host: str = "127.0.0.1"
    port: int = Field(default=5432, gt=0, le=65535)
    dbname: str = "dealerflow_demo"
    user: str = "postgres"
    mode: str = Field(default="demo", pattern="^(demo|live)$")
    sslmode: str = Field(default="prefer", pattern="^(prefer|require|verify-full)$")

    def parameters(self, password=None):
        return self.model_dump(exclude={"mode"}) | {"password": password, "connect_timeout": 4}


PERMISSIONS = {
    "catalog": ("Manage master data", "মাস্টার ডেটা পরিচালনা"),
    "receiving": ("Receive purchases", "ক্রয়ের মাল গ্রহণ"),
    "stock": ("Move and return stock", "স্টক স্থানান্তর ও ফেরত"),
    "adjust": ("Approve stock adjustment", "স্টক সমন্বয় অনুমোদন"),
    "sell": ("Orders and sales", "অর্ডার ও বিক্রি"),
    "credit_override": ("Exceed credit limit", "বাকির সীমা অতিক্রম"),
    "cancel": ("Cancel invoices", "চালান বাতিল"),
    "money": ("Payments and expenses", "পেমেন্ট ও খরচ"),
    "finance": ("Loans, journals and opening balances", "ঋণ, জার্নাল ও প্রারম্ভিক হিসাব"),
    "price": ("Propose prices and offers", "দাম ও অফার প্রস্তাব"),
    "approve_price": ("Approve prices and offers", "দাম ও অফার অনুমোদন"),
    "people": ("Employee records and reviews", "কর্মী তথ্য ও মূল্যায়ন"),
    "close": ("Close cash and SR shifts", "ক্যাশ ও এসআর শিফট বন্ধ"),
    "report": ("Financial reports", "আর্থিক রিপোর্ট"),
    "backup": ("Run backups", "ব্যাকআপ চালান"),
}


def password_hash(password, salt=None):
    salt = salt or token_hex(24)
    digest = pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000)
    return f"{salt}:{digest.hex()}"


@dataclass(frozen=True)
class Session:
    id: int
    username: str
    permissions: frozenset[str]
    administrator: bool

    def can(self, permission):
        return self.administrator or permission in self.permissions


def prepare_database(settings, password, admin_password=None, create=False, company_name=""):
    parameters = settings.parameters(password)
    if create:
        with psycopg.connect(**(parameters | {"dbname": "postgres"}), autocommit=True) as connection:
            if not connection.execute("SELECT 1 FROM pg_database WHERE datname=%s",
                                      (settings.dbname,)).fetchone():
                connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(settings.dbname)))
    with psycopg.connect(**parameters, row_factory=dict_row) as connection:
        connection.execute("SELECT pg_advisory_xact_lock(640071, 0)")
        installed = connection.execute(
            "SELECT to_regclass('dealerflow.installation') AS installation"
        ).fetchone()["installation"]
        if not installed:
            if not admin_password or len(admin_password) < 10:
                raise BusinessError("Choose an admin password of at least 10 characters.",
                                    "অ্যাডমিনের পাসওয়ার্ড অন্তত ১০ অক্ষরের দিন।")
            schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
            connection.execute(schema, prepare=False)
            connection.execute("INSERT INTO dealerflow.installation (mode) VALUES (%s)", (settings.mode,))
            if settings.mode == "live" and company_name.strip():
                connection.execute("INSERT INTO dealerflow.company_profile (name) VALUES (%s)",
                                   (company_name.strip(),))
            connection.execute(
                "INSERT INTO dealerflow.app_user (username,password_hash,administrator) VALUES ('admin',%s,true)",
                (password_hash(admin_password),),
            )
        else:
            registry = connection.execute(
                "SELECT mode, schema_version FROM dealerflow.installation"
            ).fetchone()
            if not registry or registry != {"mode": settings.mode, "schema_version": 1}:
                raise BusinessError("Database mode or schema version does not match this installation.",
                                    "ডেটাবেসের মোড বা স্কিমা সংস্করণ এই ইনস্টলেশনের সঙ্গে মেলেনি।")


class Database:
    def __init__(self, settings, password=None):
        self.settings = settings
        self.password = password
        self.pool = ConnectionPool(
            kwargs=settings.parameters(password) | {"row_factory": dict_row},
            min_size=0, max_size=6, timeout=8, open=False
        )
        self.pool.open()

    def close(self):
        self.pool.close()

    @contextmanager
    def transaction(self, session=None, permission=None, *, snapshot=False):
        with self.pool.connection() as connection:
            if snapshot:
                connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            connection.execute("SET LOCAL search_path TO dealerflow, public")
            connection.execute("SET LOCAL statement_timeout TO '15s'")
            if session and not self.allowed(connection, session, permission):
                raise BusinessError("You do not have permission for this operation.",
                                    "এই কাজের অনুমতি আপনার নেই।")
            yield connection

    @staticmethod
    def allowed(connection, session, permission=None):
        if not session:
            return False
        access = connection.execute(
            """SELECT active, administrator,
               EXISTS(SELECT 1 FROM app_grant WHERE user_id=app_user.id AND permission=%s) AS granted
               FROM app_user WHERE id=%s""", (permission, session.id)
        ).fetchone()
        return bool(access and access["active"] and
                    (not permission or access["administrator"] or
                     (permission != "admin" and access["granted"])))

    def authenticate(self, username, password):
        with self.transaction() as connection:
            user = connection.execute(
                "SELECT * FROM app_user WHERE username=%s AND active", (username.strip().casefold(),)
            ).fetchone()
            stored = user["password_hash"] if user else "00" * 24 + ":" + "00" * 32
            if not compare_digest(password_hash(password, stored.partition(":")[0]), stored) or not user:
                raise BusinessError("Invalid username or password.", "ইউজারনেম বা পাসওয়ার্ড ভুল।")
            grants = connection.execute(
                "SELECT permission FROM app_grant WHERE user_id=%s", (user["id"],)
            ).fetchall()
            return Session(user["id"], user["username"],
                           frozenset(row["permission"] for row in grants), user["administrator"])


def audit(connection, session, operation, entity, reference, **info):
    connection.execute(
        "INSERT INTO audit_event (user_id,operation,entity,reference,detail) VALUES (%s,%s,%s,%s,%s)",
        (session.id, operation, entity, str(reference), Jsonb(info)),
    )
