# SPDX-License-Identifier: MIT
"""Create three small sources filled with invented data, then run the pipelines."""
import csv
import hashlib
import os
import random
import sqlite3
from contextlib import closing
from pathlib import Path

import psycopg
from psycopg import sql

from lagoon.classify import luhn_ok

random.seed(1962)
DATA = Path("data")
FIRST = ["Asha", "Marlon", "Keisha", "Devon", "Simone", "Andre", "Tanya", "Omar"]
LAST = ["Campbell", "Brown", "Grant", "Reid", "Clarke", "Bailey", "Wright", "Lewis"]


def with_check_digit(body: str) -> str:
    return next(body + str(d) for d in range(10) if luhn_ok(body + str(d)))


def digits(n: int) -> str:
    return "".join(random.choice("0123456789") for _ in range(n))


def person() -> tuple[str, str]:
    return random.choice(FIRST), random.choice(LAST)


def email(first: str, last: str) -> str:
    return f"{first}.{last}{random.randint(1, 99)}@example.com".lower()


def phone() -> str:
    return f"876-555-01{random.randint(0, 99):02d}"


def day(start: int, end: int) -> str:
    return f"{random.randint(start, end)}-{random.randint(1, 12):02d}-{random.randint(1, 28):02d}"


def seed_clinic() -> None:
    path = DATA / "mandeville_clinic.db"
    path.unlink(missing_ok=True)
    with closing(sqlite3.connect(path)) as db:
        db.execute("""CREATE TABLE patients (
            patient_id INTEGER NOT NULL, full_name TEXT NOT NULL, dob TEXT,
            sin TEXT, contact TEXT, email_opt_in INTEGER)""")
        db.execute("""CREATE TABLE bookings (
            booking_id INTEGER NOT NULL, patient_id INTEGER NOT NULL,
            booked_for TEXT, business_unit TEXT)""")
        for i in range(1, 121):
            first, last = person()
            # SINs starting with 0 are not issued to people.
            db.execute("INSERT INTO patients VALUES (?,?,?,?,?,?)", (
                i, f"{first} {last}", day(1940, 2010), with_check_digit("0" + digits(7)),
                email(first, last), random.randint(0, 1)))
            db.execute("INSERT INTO bookings VALUES (?,?,?,?)", (
                i, random.randint(1, 120), day(2026, 2026), random.choice(["North", "South"])))
        db.commit()


def seed_orders() -> None:
    folder = DATA / "falmouth_orders"
    folder.mkdir(exist_ok=True)
    with (folder / "orders.csv").open("w", newline="", encoding="utf-8") as handle:
        out = csv.writer(handle)
        out.writerow(["order_id", "customerEmail", "delivery_tel", "tracking_ref", "total"])
        for i in range(1, 201):
            first, last = person()
            out.writerow([i, email(first, last), phone(), digits(9),
                          f"{random.uniform(5, 400):.2f}"])


def seed_payments() -> None:
    reader_password = os.environ["READER_PASSWORD"]
    with psycopg.connect(os.environ["ADMIN_DSN"]) as db:
        db.execute("DROP SCHEMA IF EXISTS masked CASCADE")
        db.execute("DROP TABLE IF EXISTS campaign_audience, customer_contacts, payments, accounts")
        db.execute("""CREATE TABLE accounts (
            account_id integer PRIMARY KEY, last_name text NOT NULL,
            mobile text, opened_on date NOT NULL)""")
        db.execute("""CREATE TABLE payments (
            payment_id integer PRIMARY KEY,
            account_id integer NOT NULL REFERENCES accounts,
            instrument text NOT NULL, amount numeric(10,2) NOT NULL, paid_at timestamp)""")
        for i in range(1, 101):
            db.execute("INSERT INTO accounts VALUES (%s,%s,%s,%s)",
                       (i, person()[1], phone(), day(2015, 2025)))
        for i in range(1, 151):
            db.execute("INSERT INTO payments VALUES (%s,%s,%s,%s,%s)", (
                i, random.randint(1, 100), with_check_digit("400000" + digits(9)),
                round(random.uniform(1, 900), 2), day(2026, 2026)))

        # Least privilege: the scanner's login can read these tables, nothing more.
        exists = db.execute(
            "SELECT 1 FROM pg_roles WHERE rolname = 'metadata_reader'").fetchone()
        verb = "ALTER" if exists else "CREATE"
        db.execute(sql.SQL(verb + " ROLE metadata_reader LOGIN PASSWORD {}").format(
            sql.Literal(reader_password)))
        db.execute("GRANT USAGE ON SCHEMA public TO metadata_reader")
        db.execute("GRANT SELECT ON accounts, payments TO metadata_reader")


def run_pipelines() -> None:
    """Run each pipeline over both systems, then store its table in PostgreSQL."""
    with closing(sqlite3.connect(":memory:")) as lab, psycopg.connect(os.environ["ADMIN_DSN"]) as db:
        lab.create_function("md5", 1, lambda v: hashlib.md5(v.encode(), usedforsecurity=False).hexdigest())
        lab.execute('ATTACH ":memory:" AS "kingston-payments"')
        lab.execute('ATTACH ":memory:" AS "falmouth-orders"')
        lab.execute('CREATE TABLE "kingston-payments".accounts (account_id INTEGER, last_name TEXT)')
        lab.executemany('INSERT INTO "kingston-payments".accounts VALUES (?, ?)',
                        db.execute("SELECT account_id, last_name FROM accounts").fetchall())
        lab.execute('CREATE TABLE "falmouth-orders".orders (order_id INTEGER, "customerEmail" TEXT, total REAL)')
        with (DATA / "falmouth_orders" / "orders.csv").open(newline="", encoding="utf-8") as handle:
            lab.executemany('INSERT INTO "falmouth-orders".orders VALUES (?, ?, ?)',
                            [(r["order_id"], r["customerEmail"], r["total"]) for r in csv.DictReader(handle)])
        for name in ("customer_contacts", "campaign_audience"):
            lab.execute(Path("pipelines", f"{name}.sql").read_text(encoding="utf-8"))
            result = lab.execute(f'SELECT * FROM "kingston-payments".{name}')  # noqa: S608
            columns = [c[0] for c in result.description]
            rows = result.fetchall()
            kinds = {int: "integer", float: "numeric(12,2)", str: "text"}
            db.execute(sql.SQL("CREATE TABLE {} ({})").format(sql.Identifier(name), sql.SQL(", ").join(
                sql.SQL("{} {}").format(sql.Identifier(c), sql.SQL(kinds[type(v)]))
                for c, v in zip(columns, rows[0], strict=True))))
            with db.cursor() as cursor:
                cursor.executemany(sql.SQL("INSERT INTO {} VALUES ({})").format(
                    sql.Identifier(name), sql.SQL(", ").join([sql.Placeholder()] * len(columns))), rows)
        db.execute("GRANT SELECT ON customer_contacts, campaign_audience TO metadata_reader")


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    seed_clinic()
    seed_orders()
    seed_payments()
    run_pipelines()
    print("Three sources created and two pipelines run")
