import os
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from time import time
from zoneinfo import ZoneInfo

import click
from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

ZONE = ZoneInfo("America/Toronto")
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('student', 'staff'))
);
CREATE TABLE IF NOT EXISTS rooms (
    id INTEGER PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
    room_id INTEGER NOT NULL REFERENCES rooms(id), starts INTEGER NOT NULL,
    ends INTEGER NOT NULL, deadline INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'booked'
        CHECK(status IN ('booked', 'checked_in', 'released'))
);
CREATE INDEX IF NOT EXISTS bookings_room_time ON bookings(room_id, starts, ends);
CREATE TABLE IF NOT EXISTS waitlist (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
    room_id INTEGER NOT NULL REFERENCES rooms(id), starts INTEGER NOT NULL,
    UNIQUE(user_id, room_id, starts)
);
CREATE TABLE IF NOT EXISTS outbox (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
    room_name TEXT NOT NULL, starts INTEGER NOT NULL, sent INTEGER NOT NULL
);
"""


@contextmanager
def database(path, write=False):
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        if write:
            connection.execute("BEGIN IMMEDIATE")
        with connection:
            yield connection
    finally:
        connection.close()


def occupants(db, room_id, starts, ends):
    return db.execute(
        """SELECT * FROM bookings WHERE room_id = ? AND starts < ? AND ends > ?
           AND status != 'released'""",
        (room_id, ends, starts),
    ).fetchall()


def release_no_shows(path, now):
    with database(path, write=True) as db:
        expired = db.execute(
            """UPDATE bookings SET status = 'released'
               WHERE status = 'booked' AND deadline <= ?
               RETURNING room_id, starts, ends""",
            (now,),
        ).fetchall()
        for booking in expired:
            if booking["ends"] <= now:
                continue
            waiters = db.execute(
                """SELECT waitlist.*, rooms.name FROM waitlist JOIN rooms ON rooms.id = room_id
                   WHERE room_id = ? AND starts >= ? AND starts < ?
                   AND starts + 3600 > ? AND rooms.active = 1""",
                (booking["room_id"], booking["starts"], booking["ends"], now),
            ).fetchall()
            for waiter in waiters:
                if occupants(db, waiter["room_id"], waiter["starts"], waiter["starts"] + 3600):
                    continue
                db.execute(
                    "INSERT INTO outbox (user_id, room_name, starts, sent) VALUES (?, ?, ?, ?)",
                    (waiter["user_id"], waiter["name"], waiter["starts"], now),
                )
                db.execute("DELETE FROM waitlist WHERE id = ?", (waiter["id"],))
        db.execute("DELETE FROM waitlist WHERE starts + 3600 <= ?", (now,))


def create_app(config=None):
    app = Flask(__name__)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    app.config.from_mapping(
        DATABASE=os.environ.get("USSOS_DATABASE", str(Path(app.instance_path) / "ussos.db")),
        SECRET_KEY=os.environ.get("USSOS_SECRET_KEY") or secrets.token_hex(32),
        CLOCK=lambda: int(time()),
        EXPIRY_WORKER=True,
    )
    app.config.update(config or {})
    path = app.config["DATABASE"]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with database(path) as db:
        db.executescript(SCHEMA)

    def now():
        return app.config["CLOCK"]()

    if app.config["EXPIRY_WORKER"]:
        def expire_periodically():
            timer = threading.Event()
            while not timer.wait(10):
                try:
                    release_no_shows(path, now())
                except sqlite3.Error:
                    app.logger.exception("Could not release expired bookings")

        threading.Thread(target=expire_periodically, daemon=True).start()

    @app.template_filter("local_time")
    def local_time(value):
        return datetime.fromtimestamp(value, ZONE).strftime("%a, %b %d at %H:%M")

    @app.before_request
    def protect_forms():
        session.setdefault("csrf", secrets.token_hex(24))
        if request.method == "POST":
            token = request.form.get("csrf", "")
            if not secrets.compare_digest(session["csrf"], token):
                abort(400)

    @app.cli.command("seed")
    def seed():
        """Add example rooms and demo accounts."""
        with database(path, write=True) as db:
            for room in ("Maple", "Cedar", "Birch"):
                db.execute("INSERT OR IGNORE INTO rooms (name) VALUES (?)", (room,))
            for name, role in (("Alex", "student"), ("Sam", "student"), ("Staff", "staff")):
                db.execute(
                    "INSERT OR IGNORE INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
                    (name, f"{name.lower()}@example.test", generate_password_hash("demo-study"), role),
                )
        click.echo("Seeded rooms and accounts. Demo password: demo-study")

    @app.get("/")
    def home():
        current = now()
        release_no_shows(path, current)
        today = datetime.fromtimestamp(current, ZONE).date()
        try:
            day = date.fromisoformat(request.args.get("day", today.isoformat()))
        except ValueError:
            abort(400)
        with database(path) as db:
            rooms = db.execute("SELECT * FROM rooms WHERE active = 1 ORDER BY name").fetchall()
            slots = []
            if today <= day <= today + timedelta(days=30):
                for hour in range(9, 18):
                    start = int(datetime(day.year, day.month, day.day, hour, tzinfo=ZONE).timestamp())
                    if current >= start + 3600:
                        continue
                    slots.append((f"{hour:02d}:00", start, {
                        room["id"]: bool(occupants(db, room["id"], start, start + 3600))
                        for room in rooms
                    }))
        return render_template("home.html", rooms=rooms, slots=slots, day=day, today=today,
                               last_day=today + timedelta(days=30))

    @app.post("/login")
    def login():
        with database(path) as db:
            user = db.execute("SELECT * FROM users WHERE email = ?",
                              (request.form.get("email", "").strip().lower(),)).fetchone()
        if not user or not check_password_hash(user["password"], request.form.get("password", "")):
            flash("Email or password is incorrect.")
            return redirect(url_for("home"))
        session.clear()
        session.update(user_id=user["id"], name=user["name"], role=user["role"])
        return redirect(url_for("staff" if user["role"] == "staff" else "home"))

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("home"))

    @app.post("/slots/<int:room_id>/<int:starts>/<action>")
    def slot_action(room_id, starts, action):
        if session.get("role") != "student":
            abort(403)
        if action not in ("book", "wait"):
            abort(404)
        current = now()
        today = datetime.fromtimestamp(current, ZONE).date()
        try:
            slot = datetime.fromtimestamp(starts, ZONE)
        except (OverflowError, OSError, ValueError):
            abort(400)
        if (not today <= slot.date() <= today + timedelta(days=30)
                or not 9 <= slot.hour < 18 or slot.minute or slot.second
                or current >= starts + 3600):
            abort(400)
        release_no_shows(path, current)
        with database(path, write=True) as db:
            if not db.execute("SELECT id FROM rooms WHERE id = ? AND active = 1",
                              (room_id,)).fetchone():
                abort(404)
            bookings = occupants(db, room_id, starts, starts + 3600)
            user_id = session["user_id"]
            if action == "book" and not bookings:
                ends = starts + 3600
                deadline = min(ends, max(starts, current) + 900)
                db.execute(
                    """INSERT INTO bookings (user_id, room_id, starts, ends, deadline)
                       VALUES (?, ?, ?, ?, ?)""",
                    (user_id, room_id, starts, ends, deadline),
                )
                db.execute("DELETE FROM waitlist WHERE user_id = ? AND room_id = ? AND starts = ?",
                           (user_id, room_id, starts))
                flash("Room booked.")
            elif action == "wait" and bookings and bookings[0]["user_id"] != user_id:
                db.execute("INSERT OR IGNORE INTO waitlist (user_id, room_id, starts) VALUES (?, ?, ?)",
                           (user_id, room_id, starts))
                flash("You’re on the waitlist.")
            elif bookings and bookings[0]["user_id"] == user_id:
                flash("You already booked this slot.")
            elif bookings:
                flash("This slot is booked. You can join the waitlist.")
            else:
                flash("This slot is available. You can book it now.")
        return redirect(url_for("home", day=slot.date()))

    @app.get("/bookings")
    def my_bookings():
        if session.get("role") != "student":
            abort(403)
        current = now()
        release_no_shows(path, current)
        with database(path) as db:
            bookings = db.execute(
                """SELECT bookings.*, rooms.name FROM bookings JOIN rooms ON rooms.id = room_id
                   WHERE user_id = ? ORDER BY starts DESC""",
                (session["user_id"],),
            ).fetchall()
            messages = db.execute("SELECT * FROM outbox WHERE user_id = ? ORDER BY sent DESC",
                                  (session["user_id"],)).fetchall()
        return render_template("bookings.html", bookings=bookings, messages=messages, now=current)

    @app.post("/bookings/<int:booking_id>/check-in")
    def check_in(booking_id):
        if session.get("role") != "student":
            abort(403)
        current = now()
        release_no_shows(path, current)
        with database(path, write=True) as db:
            changed = db.execute(
                """UPDATE bookings SET status = 'checked_in'
                   WHERE id = ? AND user_id = ? AND status = 'booked'
                   AND starts <= ? AND deadline > ?""",
                (booking_id, session["user_id"], current, current),
            ).rowcount
        flash("Checked in." if changed else "Check-in is unavailable for this booking.")
        return redirect(url_for("my_bookings"))

    @app.route("/staff", methods=["GET", "POST"])
    def staff():
        if session.get("role") != "staff":
            abort(403)
        current = now()
        release_no_shows(path, current)
        if request.method == "POST":
            with database(path, write=True) as db:
                if "room_id" in request.form:
                    room_id = request.form.get("room_id", type=int)
                    room = db.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
                    if room is None:
                        abort(404)
                    active_bookings = db.execute(
                        """SELECT id FROM bookings WHERE room_id = ? AND ends > ?
                           AND status != 'released' LIMIT 1""", (room_id, current),
                    ).fetchone()
                    if room["active"] and active_bookings:
                        flash("This room has current or upcoming bookings.")
                    else:
                        db.execute("UPDATE rooms SET active = ? WHERE id = ?",
                                   (1 - room["active"], room_id))
                        flash("Room updated.")
                else:
                    name = request.form.get("name", "").strip()
                    if not 1 <= len(name) <= 60:
                        abort(400)
                    added = db.execute("INSERT OR IGNORE INTO rooms (name) VALUES (?)", (name,))
                    flash("Room added." if added.rowcount else "A room already uses that name.")
            return redirect(url_for("staff"))
        with database(path) as db:
            rooms = db.execute("SELECT * FROM rooms ORDER BY name").fetchall()
            bookings = db.execute(
                """SELECT bookings.*, rooms.name AS room, users.name AS student
                   FROM bookings JOIN rooms ON rooms.id = room_id JOIN users ON users.id = user_id
                   ORDER BY starts DESC"""
            ).fetchall()
        return render_template("staff.html", rooms=rooms, bookings=bookings)

    return app
