"""Local, durable reservation before the only permitted combat start tap."""

import sys

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from planner import HOME, Quote, Usage, allowed, schedule
from routine import Halt


def game_day(now=None):
    # Europe daily reset 04:00 UTC+1, fixed server offset.
    return (
        ((now or datetime.now(UTC)).astimezone(UTC) - timedelta(hours=3))
        .date()
        .isoformat()
    )


@contextmanager
def exclusive(path=HOME):
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (path / "farm.lock").open("a") as lock:
        try:
            if sys.platform == "win32":
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            raise Halt("Another farming session is running") from e
        yield


class Ledger:
    def __init__(self, path=HOME, *, expected_profile=None):
        self.expected_profile = expected_profile
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        file = path / "farm.sqlite3"
        self.db = sqlite3.connect(file, timeout=1, isolation_level=None)
        os.chmod(file, 0o600)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""CREATE TABLE IF NOT EXISTS operations(
         id TEXT PRIMARY KEY, profile TEXT, day TEXT, run TEXT, target INTEGER,
         amount INTEGER, cost INTEGER, before INTEGER, after INTEGER, state TEXT,
         started REAL, ended REAL);
         CREATE TABLE IF NOT EXISTS binding(profile TEXT PRIMARY KEY);
         CREATE TABLE IF NOT EXISTS readings(profile TEXT PRIMARY KEY, power INTEGER, observed REAL);""")
        self.run = uuid.uuid4().hex

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.db.close()

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def bound(self):
        if self.expected_profile:
            return self.expected_profile
        row = self.db.execute("SELECT profile FROM binding").fetchone()
        return row[0] if row else None

    def remember_balance(self, profile, power):
        if profile and type(power) is int and 0 <= power <= 300:
            self.db.execute(
                "INSERT OR REPLACE INTO readings VALUES(?,?,?)",
                (profile, power, time.time()),
            )

    def last_balance(self):
        profile = self.bound()
        if not profile:
            return self.db.execute(
                "SELECT power,observed FROM readings ORDER BY observed DESC LIMIT 1"
            ).fetchone()
        return self.db.execute(
            """SELECT power,observed FROM (
            SELECT power, observed FROM readings WHERE profile = ?
            UNION ALL
            SELECT after, ended FROM operations WHERE profile=? AND state='confirmed'
            ) ORDER BY observed DESC LIMIT 1""",
            (profile, profile),
        ).fetchone()

    def usage(self, profile, day):
        rows = self.db.execute(
            "SELECT target,sum(amount),sum(cost) FROM operations WHERE profile=? AND day=? GROUP BY target",
            (profile, day),
        ).fetchall()
        return Usage(sum(r[2] for r in rows), tuple((r[0], r[1]) for r in rows))

    def pending(self):
        return self.db.execute(
            "SELECT id,day,target,amount,cost,before FROM operations WHERE state='pending' ORDER BY started"
        ).fetchall()

    def acknowledge(self, key):
        # A manual review never gives the day's reserved budget back.
        with self.transaction():
            if not self.db.execute(
                "UPDATE operations SET state='reviewed',ended=? WHERE id=? AND state='pending'",
                (time.time(), key),
            ).rowcount:
                raise Halt("Reserve already processed")

    def unbind(self):
        with self.transaction():
            if self.pending():
                raise Halt("First, check out the unfinished fight")
            self.db.execute("DELETE FROM binding")
            self.db.execute("DELETE FROM readings")

    def quote(self, cfg, account, power, activity):
        day = game_day()
        usage = self.usage(account, day)
        return Quote(
            cfg, day, account, power, activity, schedule(cfg, usage, power, activity)
        )

    def verify(self, q, profile):
        if not profile or self.bound() not in (None, profile) or profile != q.account:
            raise Halt("Account changed. Check the linked farming profile")
        if game_day() != q.day:
            raise Halt("It’s another game day")
        if self.pending():
            raise Halt("Review the pending battle before farming")

    def reserve(self, q, batch, power, activity):
        with self.transaction():
            self.verify(q, q.account)
            if q.config.mode == "daily" and activity >= 500:
                raise Halt("Training is already complete")
            spent, n = self.db.execute(
                "SELECT coalesce(sum(cost),0),count(*) FROM operations WHERE run=?",
                (self.run,),
            ).fetchone()
            if (
                n >= len(q.batches)
                or batch != q.batches[n]
                or spent + batch.cost > q.total
            ):
                raise Halt("The series goes beyond a confirmed plan")
            if (
                allowed(
                    q.config, self.usage(q.account, q.day), power, spent, batch.target
                )
                < batch.count
            ):
                raise Halt("Insufficient energy or the limit is exhausted")
            if not self.bound():
                self.db.execute("INSERT INTO binding VALUES (?)", (q.account,))
            key = uuid.uuid4().hex
            self.db.execute(
                "INSERT INTO operations VALUES(?,?,?,?,?,?,?,?,NULL,'pending',?,NULL)",
                (
                    key,
                    q.account,
                    q.day,
                    self.run,
                    batch.target.id,
                    batch.count,
                    batch.cost,
                    power,
                    time.time(),
                ),
            )
        return key

    def settle(self, key, power):
        with self.transaction():
            row = self.db.execute(
                "SELECT before,cost,started,day FROM operations WHERE id=? AND run=? AND state='pending'",
                (key, self.run),
            ).fetchone()
            if not row:
                raise Halt("No open reserve for the series")
            before, cost, started, day = row
            elapsed = time.time() - started
            if (
                game_day() != day
                or not 0 <= elapsed <= 2100
                or not 0 <= power <= 300
                or not 0 <= power - (before - cost) <= int(elapsed // 360) + 1
            ):
                raise Halt("The post-fight balance doesn’t confirm the full series")
            self.db.execute(
                "UPDATE operations SET after=?,state='confirmed',ended=? WHERE id=?",
                (power, time.time(), key),
            )
            return power - (before - cost)
