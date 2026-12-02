import sqlite3
from datetime import date
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, g, flash
from werkzeug.security import generate_password_hash, check_password_hash
import ml

app = Flask(__name__)
app.secret_key = "change-this-to-any-random-text"
DB = "database.db"
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, pw TEXT, budget REAL DEFAULT 30000);
CREATE TABLE IF NOT EXISTS assessments(id INTEGER PRIMARY KEY, uid INTEGER, day TEXT, age REAL, bmi REAL, systolic REAL,
  glucose REAL, cholesterol REAL, smoker INTEGER, activity INTEGER, sleep REAL, label TEXT, p_high REAL, yearly_cost REAL);
CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY, uid INTEGER, day TEXT, category TEXT, amount REAL, note TEXT);
"""


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d: d.close()


def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if "uid" not in session:
            if request.path.startswith("/api"):
                return jsonify(error="Please log in first"), 401
            return redirect(url_for("login"))
        return f(*a, **k)
    return w


@app.route("/")
def home():
    return render_template("index.html", m=ml.METRICS)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        n, e, p = (request.form.get(k, "").strip() for k in ("name", "email", "password"))
        if not n or "@" not in e or len(p) < 6:
            flash("Enter your name, a valid email and a password of 6+ characters.")
        elif db().execute("SELECT 1 FROM users WHERE email=?", (e.lower(),)).fetchone():
            flash("That email is already registered. Try logging in.")
        else:
            db().execute("INSERT INTO users(name,email,pw) VALUES(?,?,?)", (n, e.lower(), generate_password_hash(p)))
            db().commit()
            flash("Account created. Please log in.")
            return redirect(url_for("login"))
    return render_template("auth.html", mode="register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = db().execute("SELECT * FROM users WHERE email=?", (request.form.get("email", "").lower(),)).fetchone()
        if u and check_password_hash(u["pw"], request.form.get("password", "")):
            session["uid"], session["name"] = u["id"], u["name"]
            return redirect(url_for("dashboard"))
        flash("Wrong email or password.")
    return render_template("auth.html", mode="login")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", name=session["name"], m=ml.METRICS)


@app.route("/api/predict", methods=["POST"])
@login_required
def api_predict():
    j = request.get_json(force=True)
    try:
        d = {f: float(j[f]) for f in ml.FEATURES}
    except (KeyError, ValueError, TypeError):
        return jsonify(error="Please fill every field with numbers."), 400
    if not (10 <= d["age"] <= 100 and 12 <= d["bmi"] <= 60 and 70 <= d["systolic"] <= 230):
        return jsonify(error="Some values look unrealistic. Please check age, BMI and blood pressure."), 400
    r = ml.predict(d)
    db().execute("INSERT INTO assessments(uid,day,age,bmi,systolic,glucose,cholesterol,smoker,activity,sleep,label,p_high,yearly_cost)"
                 " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 (session["uid"], str(date.today()), *[d[f] for f in ml.FEATURES], r["label"], r["probs"][2], r["yearly_cost"]))
    db().commit()
    return jsonify(r)


@app.route("/api/history")
@login_required
def api_history():
    rows = db().execute("SELECT day,label,p_high,yearly_cost,bmi FROM assessments WHERE uid=? ORDER BY id DESC LIMIT 12", (session["uid"],)).fetchall()
    return jsonify([dict(r) for r in reversed(rows)])


@app.route("/api/expenses", methods=["GET", "POST"])
@login_required
def api_expenses():
    if request.method == "POST":
        j = request.get_json(force=True)
        try:
            amt = float(j["amount"])
            assert amt > 0
        except Exception:
            return jsonify(error="Enter a valid amount."), 400
        db().execute("INSERT INTO expenses(uid,day,category,amount,note) VALUES(?,?,?,?,?)",
                     (session["uid"], j.get("day") or str(date.today()), j.get("category", "Other"), amt, j.get("note", "")[:80]))
        db().commit()
    rows = db().execute("SELECT * FROM expenses WHERE uid=? ORDER BY day DESC, id DESC LIMIT 30", (session["uid"],)).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/expenses/<int:eid>", methods=["DELETE"])
@login_required
def del_expense(eid):
    db().execute("DELETE FROM expenses WHERE id=? AND uid=?", (eid, session["uid"]))
    db().commit()
    return jsonify(ok=True)


@app.route("/api/budget", methods=["POST"])
@login_required
def api_budget():
    try:
        b = float(request.get_json(force=True)["budget"])
        assert b > 0
    except Exception:
        return jsonify(error="Enter a valid budget."), 400
    db().execute("UPDATE users SET budget=? WHERE id=?", (b, session["uid"]))
    db().commit()
    return jsonify(ok=True)


@app.route("/api/summary")
@login_required
def api_summary():
    uid, month = session["uid"], str(date.today())[:7]
    q = db().execute
    cats = q("SELECT category,SUM(amount) t FROM expenses WHERE uid=? AND day LIKE ? GROUP BY category", (uid, month + "%")).fetchall()
    months = q("SELECT substr(day,1,7) m,SUM(amount) t FROM expenses WHERE uid=? GROUP BY m ORDER BY m DESC LIMIT 6", (uid,)).fetchall()[::-1]
    budget = q("SELECT budget FROM users WHERE id=?", (uid,)).fetchone()["budget"]
    a = q("SELECT label,yearly_cost FROM assessments WHERE uid=? ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    spent = sum(c["t"] for c in cats)
    day = date.today().day
    forecast = spent / day * 30 if day else spent       # simple run-rate projection
    reserve = round(a["yearly_cost"] / 12) if a else 0   # ML medical cost feeds the budget
    advice = []
    if spent > budget: advice.append("You have crossed this month's budget. Pause non-essential spending.")
    elif forecast > budget: advice.append(f"At this pace you will spend about Rs.{forecast:,.0f}, which is over budget.")
    else: advice.append("You are on track for this month. Nice work.")
    if reserve: advice.append(f"Your health profile suggests keeping about Rs.{reserve:,}/month aside for medical costs.")
    return jsonify(categories={c["category"]: c["t"] for c in cats}, months={m["m"]: m["t"] for m in months},
                   spent=spent, budget=budget, forecast=round(forecast), reserve=reserve, advice=advice)


if __name__ == "__main__":
    with sqlite3.connect(DB) as c:
        c.executescript(SCHEMA)
    app.run(debug=True)