"""
persistence.py — User-scoped SQLite persistence layer (v5.1).

MASTERY RULES (final):
  - Layer A: 3 passed checkpoints (>=95%) across separate dedicated sessions
  - All other layers: last dedicated-session score >= threshold
  - layer_is_unlocked checks prev.is_mastered (unified with mastery logic)

MIXED-SESSION POLICY:
  Mixed "All Layers" sessions are recorded in session history but do NOT
  write layer_checkpoints. Only dedicated single-layer sessions count
  toward checkpoint/mastery progression.

GENERATE BANK STORAGE:
  Generated banks are written to separate files (bank-{slug}.json), never
  merged into existing banks. The app loads all .json files in its folder.
"""
import sqlite3, hashlib, json, os
from datetime import datetime
from pathlib import Path

DB_PATH = os.environ.get("DATABASE_PATH", str(Path(__file__).parent / "progress.db"))


def _conn():
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    return c


def init_db():
    with _conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
            pw_hash TEXT NOT NULL, display_name TEXT DEFAULT '', is_admin INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            bank_id TEXT NOT NULL, bank_title TEXT, layer TEXT,
            mode TEXT DEFAULT 'HYBRID', score_pct REAL, earned INTEGER,
            max_pts INTEGER, q_count INTEGER, elapsed_sec INTEGER,
            layer_breakdown TEXT, missed_concepts TEXT, missed_pairs TEXT,
            ts TEXT DEFAULT (datetime('now')), FOREIGN KEY (user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS layer_checkpoints (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            bank_id TEXT NOT NULL, layer TEXT NOT NULL, checkpoint INTEGER NOT NULL,
            score_pct REAL, passed INTEGER, source TEXT DEFAULT 'dedicated',
            ts TEXT DEFAULT (datetime('now')), FOREIGN KEY (user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS miss_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            bank_id TEXT, question_id TEXT, layer TEXT, layer_subtype TEXT,
            concept_bucket TEXT, miss_type TEXT, interference_pair TEXT,
            ts TEXT DEFAULT (datetime('now')), FOREIGN KEY (user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS interference_priority (
            user_id INTEGER NOT NULL, bank_id TEXT NOT NULL, pair_name TEXT NOT NULL,
            miss_count INTEGER DEFAULT 0, last_missed TEXT,
            PRIMARY KEY (user_id, bank_id, pair_name),
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS framework_progress (
            user_id INTEGER NOT NULL, bank_id TEXT NOT NULL,
            current_day INTEGER DEFAULT 1, completed_tasks TEXT DEFAULT '[]',
            cleared_layers TEXT DEFAULT '[]', remediation_queue TEXT DEFAULT '[]',
            recommended_next TEXT DEFAULT '', updated_at TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (user_id, bank_id), FOREIGN KEY (user_id) REFERENCES users(id)
        );
        CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
        CREATE INDEX IF NOT EXISTS idx_sessions_bank ON sessions(user_id, bank_id);
        CREATE INDEX IF NOT EXISTS idx_miss_user ON miss_log(user_id, bank_id);
        """)


# ── Auth ─────────────────────────────────────────────────────────────────────

def _hash_pw(pw, salt=None):
    if salt is None:
        salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 260_000)
    return f"{salt}${dk.hex()}"

def _verify_pw(pw, stored):
    if "$" not in stored:
        return hashlib.sha256(pw.encode()).hexdigest() == stored
    salt = stored.split("$")[0]
    return _hash_pw(pw, salt) == stored

def create_user(username, password, display_name="", is_admin=False):
    init_db()
    with _conn() as c:
        try:
            c.execute("INSERT INTO users (username,pw_hash,display_name,is_admin) VALUES (?,?,?,?)",
                      (username.strip().lower(), _hash_pw(password), display_name or username, int(is_admin)))
            return c.execute("SELECT last_insert_rowid()").fetchone()[0]
        except sqlite3.IntegrityError:
            return None

def authenticate(username, password):
    init_db()
    with _conn() as c:
        row = c.execute("SELECT id, display_name, pw_hash, is_admin FROM users WHERE username=?",
                        (username.strip().lower(),)).fetchone()
    if not row or not _verify_pw(password, row["pw_hash"]):
        return None
    return {"id": row["id"], "display_name": row["display_name"], "is_admin": bool(row["is_admin"])}


# ── Sessions ─────────────────────────────────────────────────────────────────

def save_session(user_id, bank_id, bank_title, layer, mode, score_pct,
                 earned, max_pts, q_count, elapsed_sec, layer_breakdown,
                 missed_concepts, missed_pairs_list, miss_details):
    init_db()
    with _conn() as c:
        c.execute("""INSERT INTO sessions
            (user_id,bank_id,bank_title,layer,mode,score_pct,earned,max_pts,
             q_count,elapsed_sec,layer_breakdown,missed_concepts,missed_pairs)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (user_id, bank_id, bank_title, layer, mode, score_pct,
             earned, max_pts, q_count, elapsed_sec,
             json.dumps(layer_breakdown), json.dumps(missed_concepts),
             json.dumps(missed_pairs_list)))

        now = datetime.utcnow().isoformat()
        for q, e, p, d in miss_details:
            if e < p:
                miss_type = d.get("inferred_miss_type", "")
                pair = q.get("interference_pair", "")
                c.execute("""INSERT INTO miss_log
                    (user_id,bank_id,question_id,layer,layer_subtype,
                     concept_bucket,miss_type,interference_pair)
                    VALUES (?,?,?,?,?,?,?,?)""",
                    (user_id, bank_id, q.get("id",""), q.get("layer",""),
                     q.get("layer_subtype",""), q.get("concept_bucket",""),
                     miss_type, pair))
                if pair:
                    c.execute("""INSERT INTO interference_priority
                        (user_id,bank_id,pair_name,miss_count,last_missed)
                        VALUES (?,?,?,1,?)
                        ON CONFLICT(user_id,bank_id,pair_name) DO UPDATE SET
                            miss_count=miss_count+1, last_missed=excluded.last_missed""",
                        (user_id, bank_id, pair, now))

        # CHECKPOINT POLICY: only dedicated single-layer sessions count
        if layer and layer != "All Layers":
            _record_checkpoint(c, user_id, bank_id, layer, score_pct)

    # Sync framework state after every session
    sync_framework_state(user_id, bank_id)


def _record_checkpoint(c, user_id, bank_id, layer, score_pct):
    from config import LAYER_STOP_RULES
    threshold = LAYER_STOP_RULES.get(layer, 68)
    passed = score_pct >= threshold
    existing = c.execute(
        "SELECT COUNT(*) FROM layer_checkpoints WHERE user_id=? AND bank_id=? AND layer=?",
        (user_id, bank_id, layer)).fetchone()[0]
    c.execute("""INSERT INTO layer_checkpoints
        (user_id,bank_id,layer,checkpoint,score_pct,passed,source)
        VALUES (?,?,?,?,?,?,?)""",
        (user_id, bank_id, layer, existing+1, score_pct, int(passed), "dedicated"))


# ── Queries ──────────────────────────────────────────────────────────────────

def get_session_history(user_id, bank_id=None, limit=100):
    init_db()
    with _conn() as c:
        if bank_id:
            rows = c.execute("SELECT * FROM sessions WHERE user_id=? AND bank_id=? ORDER BY ts DESC LIMIT ?",
                             (user_id, bank_id, limit)).fetchall()
        else:
            rows = c.execute("SELECT * FROM sessions WHERE user_id=? ORDER BY ts DESC LIMIT ?",
                             (user_id, limit)).fetchall()
    return [dict(r) for r in rows]

def get_priority_pairs(user_id, bank_id):
    init_db()
    with _conn() as c:
        rows = c.execute("SELECT pair_name,miss_count,last_missed FROM interference_priority WHERE user_id=? AND bank_id=? ORDER BY miss_count DESC",
                         (user_id, bank_id)).fetchall()
    return [dict(r) for r in rows]

def get_weak_concepts(user_id, bank_id, limit=5):
    init_db()
    with _conn() as c:
        rows = c.execute("""SELECT concept_bucket, COUNT(*) as miss_count FROM miss_log
            WHERE user_id=? AND bank_id=? AND concept_bucket!=''
            GROUP BY concept_bucket ORDER BY miss_count DESC LIMIT ?""",
            (user_id, bank_id, limit)).fetchall()
    return [dict(r) for r in rows]


# ── Mastery ──────────────────────────────────────────────────────────────────

def get_layer_mastery_summary(user_id, bank_id):
    from config import LAYER_STOP_RULES, LAYER_ORDER
    init_db()
    summary = {}
    with _conn() as c:
        for lyr in LAYER_ORDER:
            threshold = LAYER_STOP_RULES.get(lyr, 68)
            rows = c.execute("""SELECT checkpoint,score_pct,passed,ts FROM layer_checkpoints
                WHERE user_id=? AND bank_id=? AND layer=? ORDER BY ts ASC""",
                (user_id, bank_id, lyr)).fetchall()
            if not rows:
                continue
            scores = [r["score_pct"] for r in rows]
            passed_count = sum(1 for r in rows if r["passed"])
            if lyr == "A":
                is_mastered = passed_count >= 3
            else:
                is_mastered = scores[-1] >= threshold
            summary[lyr] = {
                "session_count": len(rows), "best_pct": max(scores),
                "last_pct": scores[-1], "threshold": threshold,
                "is_mastered": is_mastered, "checkpoints_passed": passed_count,
            }
    return summary


def layer_is_unlocked(user_id, bank_id, layer):
    """Uses prev.is_mastered — unified with mastery logic."""
    from config import LAYER_ORDER, LAYER_STOP_RULES
    if layer not in LAYER_ORDER:
        return True, ""
    idx = LAYER_ORDER.index(layer)
    if idx == 0:
        return True, ""

    prev_layer = LAYER_ORDER[idx - 1]
    summary = get_layer_mastery_summary(user_id, bank_id)
    prev = summary.get(prev_layer)
    if not prev:
        return False, f"Layer {layer} is locked. Complete at least one {prev_layer} session first."
    if not prev["is_mastered"]:
        thr = LAYER_STOP_RULES.get(prev_layer, 68)
        if prev_layer == "A":
            need = 3 - prev["checkpoints_passed"]
            return False, (f"Layer {layer} is locked. Layer A requires 3 passing sessions "
                           f"(>={thr}%). You have {prev['checkpoints_passed']} — {need} more needed.")
        return False, (f"Layer {layer} is locked. Reach {thr}% on {prev_layer} "
                       f"(your last: {prev['last_pct']:.0f}%).")
    return True, ""


# ── Framework progression ────────────────────────────────────────────────────

def get_framework_progress(user_id, bank_id):
    init_db()
    with _conn() as c:
        row = c.execute("SELECT * FROM framework_progress WHERE user_id=? AND bank_id=?",
                        (user_id, bank_id)).fetchone()
    if not row:
        return None
    d = dict(row)
    for k in ("completed_tasks", "cleared_layers", "remediation_queue"):
        if k in d and isinstance(d[k], str):
            d[k] = json.loads(d[k])
    return d

def update_framework_progress(user_id, bank_id, **kwargs):
    init_db()
    with _conn() as c:
        # Atomic upsert: INSERT OR IGNORE guarantees the row exists before
        # any UPDATE, eliminating the UNIQUE constraint race under concurrent calls.
        c.execute(
            "INSERT OR IGNORE INTO framework_progress (user_id, bank_id) VALUES (?, ?)",
            (user_id, bank_id))
        for key, val in kwargs.items():
            if key in ("completed_tasks", "cleared_layers", "remediation_queue"):
                val = json.dumps(val)
            c.execute(
                f"UPDATE framework_progress SET {key}=?, updated_at=datetime('now')"
                f" WHERE user_id=? AND bank_id=?",
                (val, user_id, bank_id))

def sync_framework_state(user_id, bank_id):
    """Auto-sync framework_progress from mastery + miss data after each session."""
    from config import LAYER_ORDER, LAYER_STOP_RULES
    mastery = get_layer_mastery_summary(user_id, bank_id)
    weak = get_weak_concepts(user_id, bank_id, limit=5)
    pairs = get_priority_pairs(user_id, bank_id)

    cleared = [l for l in LAYER_ORDER if mastery.get(l, {}).get("is_mastered")]
    day_map = {"A": 2, "A-Applied": 3, "B": 4, "C": 6, "D": 7, "NGN": 8}
    current_day = 1
    for lyr in LAYER_ORDER:
        if lyr in cleared:
            current_day = day_map.get(lyr, current_day)

    remediation = [w["concept_bucket"] for w in weak if w["miss_count"] >= 3]
    priority_pairs = [p["pair_name"] for p in pairs if p["miss_count"] >= 2]
    if priority_pairs:
        remediation.extend([f"Interference: {p}" for p in priority_pairs[:3]])

    recommended = ""
    if not cleared:
        recommended = "Start with Layer A — drill recall facts"
    elif "A" in cleared and "A-Applied" not in cleared:
        recommended = "Layer A-Applied — recognize facts in clinical disguise"
    elif "A-Applied" in cleared and "B" not in cleared:
        recommended = "Layer B — understand the mechanisms"
    elif "B" in cleared and "C" not in cleared:
        recommended = "Layer C — clinical judgment (largest section)"
    elif "C" in cleared and "D" not in cleared:
        recommended = "Layer D — confusable pair discrimination"
    elif "D" in cleared and "NGN" not in cleared:
        recommended = "NGN — all Next Gen formats"
    elif all(l in cleared for l in LAYER_ORDER):
        recommended = "All layers mastered — run a final timed simulation"

    if remediation:
        recommended = f"Remediation first: {', '.join(remediation[:3])}. Then: {recommended}"

    update_framework_progress(user_id, bank_id,
        current_day=current_day, cleared_layers=cleared,
        remediation_queue=remediation, recommended_next=recommended)
