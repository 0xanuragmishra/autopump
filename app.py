"""
Autopump - web dashboard + scheduler
Run:  pip install -r requirements.txt && playwright install chromium
      python app.py
Deploy: Render / Railway / any VPS with Docker (see README.md)

Env vars (set in your host dashboard - NEVER commit real values):
  ADMIN_PASSWORD   password for this dashboard (default: changeme)
  SECRET_KEY       Flask secret (any random string)
  OC_USERNAME      OwnedCore username (optional - can also set in dashboard)
  OC_PASSWORD      OwnedCore password (optional - can also set in dashboard)
  OC_TOTP_SECRET   optional, only if your OwnedCore has 2FA on
  BUMP_INTERVAL_HOURS  default 6
  PORT             default 5000
"""
import os, sqlite3, threading
from datetime import datetime, timezone, timedelta
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from apscheduler.schedulers.background import BackgroundScheduler
from cryptography.fernet import Fernet
import hashlib, base64

from bumper import bump_one_thread, test_login

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE_DIR, "app.db")
BUMP_HOURS = float(os.getenv("BUMP_INTERVAL_HOURS", "6"))
BUFFER_MIN = 5  # safety buffer over the 6h free-bump rule

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-change-me-ownedcore-bump")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "changeme")

# --- encryption for credentials saved via dashboard ---
def _fernet():
    key = os.getenv("FERNET_KEY") or os.getenv("SECRET_KEY", "dev-change-me-ownedcore-bump")
    digest = hashlib.sha256(key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))
def enc(s): return _fernet().encrypt(s.encode()).decode() if s else ""
def dec(s):
    try: return _fernet().decrypt(s.encode()).decode() if s else ""
    except Exception: return ""

# --- DB ---
def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; return c
def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS threads(
            id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT UNIQUE NOT NULL,
            title TEXT DEFAULT '', enabled INTEGER DEFAULT 1,
            last_bump_at TEXT, last_status TEXT DEFAULT 'never',
            last_message TEXT DEFAULT '', created_at TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS logs(
            id INTEGER PRIMARY KEY AUTOINCREMENT, thread_id INTEGER,
            status TEXT, message TEXT, at TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS settings(
            key TEXT PRIMARY KEY, value TEXT)""")
        c.commit()
init_db()

def get_setting(k, default=""):
    with db() as c:
        r = c.execute("SELECT value FROM settings WHERE key=?", (k,)).fetchone()
        return r["value"] if r else default
def set_setting(k, v):
    with db() as c:
        c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (k, v)); c.commit()

def get_creds():
    """Env vars win; dashboard-saved creds are the fallback."""
    u = os.getenv("OC_USERNAME") or dec(get_setting("oc_username_enc"))
    p = os.getenv("OC_PASSWORD") or dec(get_setting("oc_password_enc"))
    t = os.getenv("OC_TOTP_SECRET") or dec(get_setting("oc_totp_enc"))
    return u, p, t

def log(thread_id, status, message):
    with db() as c:
        c.execute("INSERT INTO logs(thread_id,status,message,at) VALUES(?,?,?,?)",
                  (thread_id, status, message, datetime.now(timezone.utc).isoformat()))
        c.commit()

def next_bump_for(row):
    if not row["last_bump_at"]:
        return "due now"
    try:
        last = datetime.fromisoformat(row["last_bump_at"])
        nxt = last + timedelta(hours=BUMP_HOURS, minutes=BUFFER_MIN)
        return nxt.strftime("%d %b %H:%M UTC")
    except Exception:
        return "due now"

def run_bump_for_thread(thread_id, manual=False):
    with db() as c:
        row = c.execute("SELECT * FROM threads WHERE id=?", (thread_id,)).fetchone()
    if not row:
        return {"ok": False, "message": "thread not found"}
    if not row["enabled"] and not manual:
        return {"ok": False, "message": "thread disabled"}

    # Respect the 6h rule even on manual clicks
    if row["last_bump_at"]:
        try:
            last = datetime.fromisoformat(row["last_bump_at"])
            if datetime.now(timezone.utc) < last + timedelta(hours=BUMP_HOURS, minutes=BUFFER_MIN) and not manual:
                return {"ok": False, "status": "cooldown",
                        "message": f"Skipped - last bump was {row['last_bump_at']}, next due {next_bump_for(row)}"}
        except Exception:
            pass

    username, password, totp = get_creds()
    if not username or not password:
        msg = "OwnedCore username/password not set - set OC_USERNAME / OC_PASSWORD in deploy env, or save them in Settings below."
        log(thread_id, "error", msg)
        return {"ok": False, "status": "error", "message": msg}

    res = bump_one_thread(row["url"], username, password, totp)
    status = res.get("status", "error")
    with db() as c:
        # Only move last_bump_at on a real bump / site-side cooldown (button was clicked)
        if res.get("ok"):
            c.execute("UPDATE threads SET last_bump_at=?, last_status=?, last_message=? WHERE id=?",
                      (res["at"], status, res["message"][:500], thread_id))
        else:
            c.execute("UPDATE threads SET last_status=?, last_message=? WHERE id=?",
                      (status, res["message"][:500], thread_id))
        c.commit()
    log(thread_id, status, res["message"])
    return res

# --- Scheduler: every 6h, staggered 2 min per thread ---
scheduler = BackgroundScheduler(timezone="UTC")
_lock = threading.Lock()
def scheduled_run():
    if not _lock.acquire(blocking=False):
        return  # a run is already in progress
    try:
        with db() as c:
            rows = c.execute("SELECT * FROM threads WHERE enabled=1 ORDER BY id").fetchall()
        for i, r in enumerate(rows):
            # stagger so threads don't bump at the exact same second
            import time as _t; _t.sleep(i * 5)
            print(f"[scheduler] bumping thread {r['id']} {r['url']}", flush=True)
            run_bump_for_thread(r["id"])
    finally:
        _lock.release()

scheduler.add_job(scheduled_run, "interval", hours=BUMP_HOURS, minutes=BUFFER_MIN,
                  id="auto_bump", next_run_time=datetime.now(timezone.utc) + timedelta(minutes=1))
scheduler.start()

# --- Routes ---
@app.route("/")
def index():
    if not session.get("admin"):
        return redirect(url_for("login_page"))
    with db() as c:
        threads = c.execute("SELECT * FROM threads ORDER BY id DESC").fetchall()
        logs = c.execute("""SELECT l.*, t.url FROM logs l LEFT JOIN threads t ON t.id=l.thread_id
                            ORDER BY l.id DESC LIMIT 50""").fetchall()
    u, _, _ = get_creds()
    return render_template("index.html", threads=threads, logs=logs,
                           next_bump_for=next_bump_for, creds_set=bool(u),
                           bump_hours=BUMP_HOURS, buffer_min=BUFFER_MIN)

@app.route("/login", methods=["GET", "POST"])
def login_page():
    if request.method == "POST":
        if request.form.get("password") == ADMIN_PASSWORD:
            session["admin"] = True
            return redirect(url_for("index"))
        flash("Wrong dashboard password")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("login_page"))

@app.route("/add", methods=["POST"])
def add_thread():
    if not session.get("admin"): return redirect(url_for("login_page"))
    url = (request.form.get("url") or "").strip()
    title = (request.form.get("title") or "").strip()
    if "ownedcore.com" not in url or "/forums/" not in url:
        flash("Ye OwnedCore thread URL nahi lag raha - poora thread link paste karo, jaise https://www.ownedcore.com/forums/.../123456-title.html")
        return redirect(url_for("index"))
    with db() as c:
        try:
            c.execute("INSERT INTO threads(url,title,created_at) VALUES(?,?,?)",
                      (url, title, datetime.now(timezone.utc).isoformat())); c.commit()
            flash("Post add ho gaya - ab har 6 ghante me free bump hoga.")
        except sqlite3.IntegrityError:
            flash("Ye thread pehle se added hai.")
    return redirect(url_for("index"))

@app.route("/delete/<int:tid>", methods=["POST"])
def delete_thread(tid):
    if not session.get("admin"): return redirect(url_for("login_page"))
    with db() as c:
        c.execute("DELETE FROM threads WHERE id=?", (tid,)); c.execute("DELETE FROM logs WHERE thread_id=?", (tid,)); c.commit()
    return redirect(url_for("index"))

@app.route("/toggle/<int:tid>", methods=["POST"])
def toggle_thread(tid):
    if not session.get("admin"): return redirect(url_for("login_page"))
    with db() as c:
        c.execute("UPDATE threads SET enabled = 1-enabled WHERE id=?", (tid,)); c.commit()
    return redirect(url_for("index"))

@app.route("/bump-now/<int:tid>", methods=["POST"])
def bump_now(tid):
    if not session.get("admin"): return redirect(url_for("login_page"))
    res = run_bump_for_thread(tid, manual=True)
    flash(f"{res.get('status','')}: {res.get('message','')[:300]}")
    return redirect(url_for("index"))

@app.route("/settings", methods=["POST"])
def save_settings():
    if not session.get("admin"): return redirect(url_for("login_page"))
    if request.form.get("oc_username"): set_setting("oc_username_enc", enc(request.form["oc_username"]))
    if request.form.get("oc_password"): set_setting("oc_password_enc", enc(request.form["oc_password"]))
    if request.form.get("oc_totp"): set_setting("oc_totp_enc", enc(request.form["oc_totp"]))
    flash("OwnedCore login save ho gaya (encrypted). Test Login se check karo.")
    return redirect(url_for("index"))

@app.route("/test-login", methods=["POST"])
def test_login_route():
    if not session.get("admin"): return redirect(url_for("login_page"))
    u, p, t = get_creds()
    if not u or not p:
        flash("Pehle OwnedCore username/password save karo."); return redirect(url_for("index"))
    ok, msg = test_login(u, p, t)
    flash(("Login OK: " if ok else "Login FAIL: ") + msg)
    return redirect(url_for("index"))

@app.route("/health")
def health():
    return jsonify({"ok": True, "bump_hours": BUMP_HOURS, "time_utc": datetime.now(timezone.utc).isoformat()})

@app.route("/run-bump", methods=["POST", "GET"])
def run_bump_endpoint():
    """Altare Schedules cron ke liye: har 6h par Altare is URL ko call karega.
    Secret: ?key=<CRON_SECRET> ya header X-Cron-Secret. CRON_SECRET set nahi
    hai to ADMIN_PASSWORD bhi chalega (pehle set kar lena).
    Ye endpoint sirf bump run trigger karta hai - bina secret ke 403."""
    secret = os.getenv("CRON_SECRET", "") or ADMIN_PASSWORD
    given = request.args.get("key", "") or request.headers.get("X-Cron-Secret", "")
    if not secret or given != secret:
        return jsonify({"ok": False, "error": "unauthorized"}), 403
    threading.Thread(target=scheduled_run, daemon=True).start()
    return jsonify({"ok": True, "started": True, "time_utc": datetime.now(timezone.utc).isoformat()})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
