import os, random, re, secrets, sqlite3
import click
from flask import Flask, g, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

DAYS, PERIODS = 5, 6
INT_FIELDS = {"teacher_id", "class_id", "per_week", "subject_id", "room_id", "day", "period"}
FIELDS = {"teachers": ["name"], "rooms": ["name"], "classes": ["name"],
          "subjects": ["name", "teacher_id", "class_id", "per_week"],
          "lessons": ["subject_id", "room_id", "day", "period"]}
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY, password TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('admin','viewer')));
CREATE TABLE IF NOT EXISTS teachers(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS rooms(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS classes(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS subjects(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
  teacher_id INTEGER NOT NULL REFERENCES teachers ON DELETE CASCADE,
  class_id INTEGER NOT NULL REFERENCES classes ON DELETE CASCADE,
  per_week INTEGER NOT NULL CHECK(per_week BETWEEN 1 AND {DAYS * PERIODS}),
  UNIQUE(name, class_id), UNIQUE(id, teacher_id, class_id));
CREATE TABLE IF NOT EXISTS lessons(id INTEGER PRIMARY KEY,
  subject_id INTEGER NOT NULL, teacher_id INTEGER NOT NULL, class_id INTEGER NOT NULL,
  room_id INTEGER NOT NULL REFERENCES rooms ON DELETE CASCADE,
  day INTEGER NOT NULL CHECK(day BETWEEN 0 AND {DAYS - 1}),
  period INTEGER NOT NULL CHECK(period BETWEEN 0 AND {PERIODS - 1}),
  FOREIGN KEY(subject_id, teacher_id, class_id)
    REFERENCES subjects(id, teacher_id, class_id) ON DELETE CASCADE ON UPDATE CASCADE,
  UNIQUE(day, period, teacher_id), UNIQUE(day, period, class_id), UNIQUE(day, period, room_id));
"""

app = Flask(__name__)
app.config.update(DB=os.environ.get("TIMETABLE_DB", "timetable.db"), SECRET_KEY=secrets.token_hex(32),
                  SESSION_COOKIE_SAMESITE="Lax")  # restarting the app logs everyone out

def db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DB"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        g.db.executescript(SCHEMA)
    return g.db

@app.teardown_appcontext
def close(_):
    if "db" in g:
        g.pop("db").close()

@app.errorhandler(sqlite3.IntegrityError)
def clash(e):
    return jsonify(error=f"Clash or invalid value: {e}"), 409

@app.cli.command("add-user")
@click.argument("username")
@click.argument("role", type=click.Choice(["admin", "viewer"]))
@click.password_option()
def add_user(username, role, password):
    """Create a user, or reset an existing one."""
    uname = username.strip().lower()
    with db():
        existing = db().execute("SELECT username FROM users WHERE LOWER(username)=?", [uname]).fetchone()
        if existing and existing["username"] != uname:
            db().execute("DELETE FROM users WHERE username=?", [existing["username"]])
        db().execute("INSERT OR REPLACE INTO users VALUES(?,?,?)",
                     (uname, generate_password_hash(password), role))
    click.echo(f"Saved {role} {uname}")

@app.before_request
def guard():
    if not request.path.startswith("/api/") or request.path in ("/api/login", "/api/register"):
        return
    user = db().execute("SELECT username, role FROM users WHERE username=?",
                        [session.get("user")]).fetchone()
    if not user:
        return jsonify(error="Please sign in."), 401
    g.user = dict(user)
    if request.method != "GET" and request.path != "/api/logout" and user["role"] != "admin":
        return jsonify(error="Only an admin can make changes."), 403

@app.post("/api/register")
def register():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip().lower()
    password = str(data.get("password", ""))
    if not re.fullmatch(r"[a-z0-9_]{3,30}", username):
        return jsonify(error="Username must be 3-30 characters (letters, numbers, underscore)."), 400
    if len(password) < 8:
        return jsonify(error="Password must be at least 8 characters."), 400
    con = db()
    if con.execute("SELECT 1 FROM users WHERE LOWER(username)=?", [username]).fetchone():
        return jsonify(error="Username is already taken."), 409
    try:
        with con:
            con.execute("INSERT INTO users(username, password, role) VALUES(?,?, 'viewer')",
                        (username, generate_password_hash(password)))
    except sqlite3.IntegrityError:
        return jsonify(error="Username is already taken."), 409
    return jsonify(ok=True), 201

@app.post("/api/login")
def login():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip().lower()
    user = db().execute("SELECT * FROM users WHERE LOWER(username)=?", [username]).fetchone()
    if not user or not check_password_hash(user["password"], str(data.get("password", ""))):
        return jsonify(error="Wrong username or password."), 401
    session.clear()
    session["user"] = user["username"]
    return jsonify(ok=True)

@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)

@app.get("/api/me")
def me():
    return jsonify(g.user)

@app.get("/")
def home():
    return app.send_static_file("index.html")

def read_body(table):
    data = request.get_json(silent=True) or {}
    row = {}
    for f in FIELDS[table]:
        v = data.get(f)
        if v is None or str(v).strip() == "":
            return None
        if f in INT_FIELDS:
            try:
                v = int(v)
            except (TypeError, ValueError):
                return None
        else:
            v = str(v).strip()
        row[f] = v
    if table == "subjects" and not (1 <= row["per_week"] <= DAYS * PERIODS):
        return None
    if table == "lessons":  # teacher and class always come from the subject
        if not (0 <= row["day"] < DAYS and 0 <= row["period"] < PERIODS):
            return None
        s = db().execute("SELECT teacher_id, class_id FROM subjects WHERE id=?",
                         [row["subject_id"]]).fetchone()
        if not s:
            return None
        row.update(dict(s))
    return row

@app.route("/api/<any(teachers,rooms,classes,subjects,lessons):table>", methods=["GET", "POST"])
def collection(table):
    if request.method == "GET":
        return jsonify([dict(r) for r in db().execute(f"SELECT * FROM {table}")])
    row = read_body(table)
    if row is None:
        return jsonify(error="Fill in every field."), 400
    with db():
        cur = db().execute(f"INSERT INTO {table}({','.join(row)}) VALUES({','.join('?' * len(row))})",
                           list(row.values()))
    return jsonify(id=cur.lastrowid, **row), 201

@app.route("/api/<any(teachers,rooms,classes,subjects,lessons):table>/<int:key>", methods=["PUT", "DELETE"])
def item(table, key):
    if request.method == "DELETE":
        sql, values = f"DELETE FROM {table} WHERE id=?", [key]
    else:
        row = read_body(table)
        if row is None:
            return jsonify(error="Fill in every field."), 400
        sql = f"UPDATE {table} SET {','.join(k + '=?' for k in row)} WHERE id=?"
        values = [*row.values(), key]
    with db():
        cur = db().execute(sql, values)
    return (jsonify(ok=True), 200) if cur.rowcount else (jsonify(error="Not found."), 404)

def try_fill(con, subjects, rooms):
    con.execute("DELETE FROM lessons")
    # busiest subjects first
    for s in sorted(subjects, key=lambda s: -s["per_week"]):
        slots = [(d, p) for d in range(DAYS) for p in range(PERIODS)]
        random.shuffle(slots)
        used = [0] * DAYS  # spread a subject across the week
        for _ in range(s["per_week"]):
            for d, p in sorted(slots, key=lambda x: used[x[0]]):
                for room in random.sample(rooms, len(rooms)):
                    try:
                        con.execute("INSERT INTO lessons(subject_id,teacher_id,class_id,room_id,day,period) VALUES(?,?,?,?,?,?)",
                                    (s["id"], s["teacher_id"], s["class_id"], room, d, p))
                        break
                    except sqlite3.IntegrityError:
                        pass
                else:
                    continue
                used[d] += 1
                break
            else:
                return False
    return True

@app.post("/api/generate")
def generate():
    con = db()
    subjects = con.execute("SELECT * FROM subjects").fetchall()
    rooms = [r["id"] for r in con.execute("SELECT id FROM rooms")]
    if not subjects or not rooms:
        return jsonify(error="Add at least one room and one subject first."), 400
    for _ in range(200):
        if try_fill(con, subjects, rooms):
            con.commit()
            return jsonify(ok=True)
        con.rollback()  # keep the previous timetable
    return jsonify(error="No clash-free timetable found. Add a room or reduce lessons per week."), 409

if __name__ == "__main__":
    app.run()
