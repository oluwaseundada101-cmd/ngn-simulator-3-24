"""
NGN NCLEX Simulator v5 — Framework-Driven Mastery Platform

Fixes vs v4:
  1. Multi-user auth with per-user isolated data
  2. Long-term session/progress storage (all attempts, full metadata)
  3. SATA uses checkboxes (not collapsing multiselect)
  4. Matrix renders as true horizontal grid
  5. Dynamic bank-driven titles (no hardcoded Unit 4)
  6. Clear answer-area separation from stem
  7. Mode shown in test/review headers
  8. Study schedule renders as HTML (not raw tags)
  9. Layer lock is visually clear (disabled, lock message)
  10. Question-count ceiling shows bank availability
  11. Framework-guided next-step recommendations on review
  12. Framework dashboard (mastery roadmap)
  13. Progress/mastery updated from mixed sessions
  14. Autorefresh timer that actually auto-submits
"""
import json
import os
import time
import html as _html
import random
import streamlit as st

st.set_page_config(
    page_title="NGN NCLEX Simulator",
    page_icon="🩺",
    layout="wide",
    initial_sidebar_state="expanded",
)

try:
    from streamlit_autorefresh import st_autorefresh
    HAS_AUTOREFRESH = True
except ImportError:
    HAS_AUTOREFRESH = False

from config import (LAYER_INFO, LAYER_ORDER, LAYER_STOP_RULES, PASSING_PCT,
                    TYPE_BADGE, MODES, MODE_LABELS, APP_VERSION, STUDY_SCHEDULE)
from grading import aggregate_results, check_layer_readiness, get_miss_explanation
from persistence import (
    init_db, create_user, authenticate,
    save_session, get_session_history, get_layer_mastery_summary,
    get_priority_pairs, get_weak_concepts, layer_is_unlocked,
    get_framework_progress, update_framework_progress,
)
from renderers import (
    render_qcard_top, render_mc, render_sata, render_bowtie,
    render_matrix, render_trend, render_cloze, is_answered, h,
)
from recommendation import generate_recommendation

init_db()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# BANKS_DIR: where generated bank files are stored.
# On Render: set BANKS_DIR=/data/banks so banks survive redeploys (mounted disk).
# Locally:   defaults to a "banks" subfolder next to app.py.
# The directory is created automatically on first save.
BANKS_DIR = os.environ.get("BANKS_DIR", os.path.join(BASE_DIR, "banks"))


# ══════════════════════════════════════════════════════════════════════════════
# DATA LOADING
# ══════════════════════════════════════════════════════════════════════════════

@st.cache_data(show_spinner=False, ttl=300)
def load_banks():
    banks, errors = [], []
    # Scan BASE_DIR for shipped banks (questions.json, etc.)
    # and BANKS_DIR for user-generated banks — kept separate for persistence.
    scan_dirs = [BASE_DIR]
    if BANKS_DIR != BASE_DIR and os.path.isdir(BANKS_DIR):
        scan_dirs.append(BANKS_DIR)
    seen_paths = set()
    for scan_dir in scan_dirs:
        for fname in sorted(os.listdir(scan_dir)):
            if not fname.endswith(".json"):
                continue
            path = os.path.join(scan_dir, fname)
            if path in seen_paths:
                continue
            seen_paths.add(path)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
            except (json.JSONDecodeError, Exception) as e:
                errors.append(f"**{fname}** — {e}")
                continue

            if isinstance(raw, list):
                for b in raw:
                    if "questions" in b:
                        banks.append(b)
            elif isinstance(raw, dict):
                if "banks" in raw:
                    banks.extend(raw["banks"])
                elif "questions" in raw:
                    banks.append(raw)
    return banks, errors


# ══════════════════════════════════════════════════════════════════════════════
# CSS
# ══════════════════════════════════════════════════════════════════════════════

def inject_css():
    st.markdown("""<style>
    .stApp { background: #F7F6F2; }
    .block-container { max-width: 960px; padding: 1.2rem 1.5rem; }
    [data-testid="stSidebar"] { background: #FFFFFF; }

    .badge {
        display:inline-block;border-radius:12px;padding:2px 10px;
        font-size:0.72rem;font-weight:700;letter-spacing:0.04em;
        white-space:nowrap;margin-right:4px;
    }
    .badge-mc      { background:#DBEAFE;color:#1E40AF; }
    .badge-sata    { background:#D1FAE5;color:#065F46; }
    .badge-bowtie  { background:#FEF3C7;color:#92400E; }
    .badge-matrix  { background:#EDE9FE;color:#4C1D95; }
    .badge-trend   { background:#FCE7F3;color:#9D174D; }
    .badge-cloze   { background:#FFEDD5;color:#9A3412; }
    .badge-ngn     { background:#F59E0B22;color:#92400E;border:1px solid #F59E0B; }
    .badge-layer-a   { background:#D1FAE5;color:#065F46; }
    .badge-layer-aa  { background:#A7F3D0;color:#064E3B; }
    .badge-layer-b   { background:#DBEAFE;color:#1E40AF; }
    .badge-layer-c   { background:#EDE9FE;color:#4C1D95; }
    .badge-layer-d   { background:#FEE2E2;color:#991B1B; }
    .badge-layer-ngn { background:#FEF3C7;color:#92400E; }

    .qcard {
        background:#FFFFFF;border:1px solid #E5E7EB;border-radius:12px;
        padding:20px 22px;margin-bottom:12px;box-shadow:0 1px 4px rgba(0,0,0,0.06);
    }
    .scenario-stripe {
        background:#F0FAFA;border-left:4px solid #01696F;border-radius:0 8px 8px 0;
        padding:12px 16px;margin-bottom:14px;font-size:0.88rem;color:#1E293B;line-height:1.6;
    }
    .scenario-label { font-size:0.74rem;font-weight:700;color:#01696F;
        text-transform:uppercase;letter-spacing:0.06em;margin-bottom:5px; }
    .qstem { margin-bottom:8px; }
    .qnum  { font-size:0.75rem;color:#9CA3AF;font-weight:600;margin-bottom:5px; }
    .badge-row { margin-bottom:9px; }
    .stem-text { font-size:0.97rem;font-weight:600;color:#111827;line-height:1.55; }
    .meta-stripe { font-size:0.75rem;color:#9CA3AF;margin-top:6px;
        padding-top:6px;border-top:1px solid #F3F4F6; }

    .type-banner { border-radius:6px;padding:8px 12px;font-size:0.82rem;font-weight:700;margin-bottom:12px; }
    .banner-bowtie  { background:#FEF9C3;color:#92400E; }
    .banner-matrix  { background:#EDE9FE;color:#4C1D95; }
    .banner-trend   { background:#FCE7F3;color:#9D174D; }
    .banner-cloze   { background:#FFEDD5;color:#9A3412; }

    .trend-tbl { border-collapse:collapse;width:100%;font-size:0.84rem;margin-bottom:12px; }
    .trend-tbl th, .trend-tbl td { padding:7px 10px;border:1px solid #E5E7EB;text-align:center; }
    .trend-tbl .row-header { font-weight:700;text-align:left;background:#F9FAFB; }
    .trend-tbl .row-label  { text-align:left;color:#374151;font-weight:600; }
    .trend-tbl thead th    { background:#F1F5F9;font-weight:700;color:#374151; }
    .trend-tbl .last-val   { background:#FFF7ED;font-weight:700;color:#C2410C; }

    .cloze-text { font-size:0.93rem;color:#1E293B;line-height:1.65;margin-bottom:8px; }
    .blank-placeholder { display:inline-block;background:#F0FAFA;border:1px solid #01696F;
        border-radius:4px;padding:1px 8px;color:#01696F;font-weight:700; }

    .timer-ok     { color:#059669;font-weight:800;font-size:1.15rem; }
    .timer-warn   { color:#D97706;font-weight:800;font-size:1.15rem; }
    .timer-danger { color:#DC2626;font-weight:800;font-size:1.15rem;animation:pulse 1s infinite; }
    @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:0.5} }

    .stButton > button { border-radius:8px !important; }
    div[data-testid="stRadio"] label { font-size:0.88rem !important; }
    div[data-testid="stCheckbox"] label { font-size:0.88rem !important; }

    /* Matrix grid: tighter spacing on interactive cell buttons */
    .matrix-grid .stButton > button {
        padding:4px 2px !important; min-height:36px !important;
        font-size:1.1rem !important; border-radius:6px !important;
    }

    .lock-msg { background:#FEF3C7;border:1px solid #FDE68A;border-radius:8px;
        padding:10px 14px;font-size:0.88rem;color:#92400E;margin:6px 0; }
    .rec-card { background:#F0FAFA;border:1px solid #01696F;border-radius:8px;
        padding:12px 16px;margin-bottom:8px; }
    </style>""", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# AUTH
# ══════════════════════════════════════════════════════════════════════════════

def render_auth():
    st.markdown(
        '<div style="max-width:400px;margin:60px auto;">'
        '<div style="text-align:center;font-size:1.6rem;font-weight:800;color:#01696F;'
        'margin-bottom:4px;">🩺 NGN NCLEX Simulator</div>'
        f'<div style="text-align:center;font-size:0.82rem;color:#9CA3AF;margin-bottom:24px;">v{APP_VERSION}</div>'
        '</div>', unsafe_allow_html=True)

    tab_login, tab_register = st.tabs(["Login", "Register"])

    with tab_login:
        with st.form("login_form"):
            u = st.text_input("Username")
            p = st.text_input("Password", type="password")
            if st.form_submit_button("Login", use_container_width=True):
                user = authenticate(u, p)
                if user:
                    st.session_state.user_id = user["id"]
                    st.session_state.display_name = user["display_name"]
                    st.session_state.is_admin = user.get("is_admin", False)
                    st.session_state.screen = "home"
                    st.rerun()
                else:
                    st.error("Invalid username or password.")

    with tab_register:
        with st.form("register_form"):
            nu = st.text_input("Choose a username")
            nd = st.text_input("Display name (optional)")
            np1 = st.text_input("Password", type="password", key="reg_pw")
            np2 = st.text_input("Confirm password", type="password", key="reg_pw2")
            if st.form_submit_button("Create Account", use_container_width=True):
                if not nu or not np1:
                    st.error("Username and password are required.")
                elif np1 != np2:
                    st.error("Passwords don't match.")
                elif len(np1) < 4:
                    st.error("Password must be at least 4 characters.")
                else:
                    uid = create_user(nu, np1, nd)
                    if uid:
                        st.session_state.user_id = uid
                        st.session_state.display_name = nd or nu
                        st.session_state.screen = "home"
                        st.rerun()
                    else:
                        st.error("Username already taken.")


# ══════════════════════════════════════════════════════════════════════════════
# SIDEBAR
# ══════════════════════════════════════════════════════════════════════════════

def render_sidebar(banks, errors):
    with st.sidebar:
        # Dynamic title from first bank, or generic
        app_title = "NGN Simulator"
        app_sub = f"v{APP_VERSION}"
        if banks:
            app_sub = banks[0].get("title", app_sub)

        st.markdown(
            f'<div style="font-weight:800;font-size:1.05rem;color:#01696F;margin-bottom:2px;">'
            f'🩺 {h(app_title)}</div>'
            f'<div style="font-size:0.78rem;color:#9CA3AF;margin-bottom:4px;">{h(app_sub)}</div>',
            unsafe_allow_html=True)

        name = st.session_state.get("display_name", "")
        if name:
            st.markdown(f'<div style="font-size:0.82rem;color:#374151;margin-bottom:12px;">👤 {h(name)}</div>',
                        unsafe_allow_html=True)

        screen = st.session_state.get("screen", "home")

        if screen != "home":
            if st.button("🏠 Home", key="nav_home"):
                st.session_state.screen = "home"
                st.rerun()

        if screen == "home":
            col1, col2 = st.columns(2)
            with col1:
                if st.button("📊 Progress", key="nav_prog"):
                    st.session_state.screen = "progress"
                    st.rerun()
            with col2:
                if st.button("🗺 Dashboard", key="nav_dash"):
                    st.session_state.screen = "dashboard"
                    st.rerun()

        st.markdown("---")
        if st.button("🔄 Reload Banks", key="btn_reload"):
            st.cache_data.clear()
            st.rerun()
        if st.button("🚪 Logout", key="btn_logout"):
            for k in list(st.session_state.keys()):
                del st.session_state[k]
            st.rerun()

        # Generate Bank — visible to all users; password gate is in the router
        _admin_pwd_set = bool(os.environ.get("ADMIN_PASSWORD", "").strip())
        if _admin_pwd_set:
            st.markdown("---")
            if st.button("⚙️ Generate Bank", key="nav_generate"):
                st.session_state.screen = "generate"
                st.session_state.pop("admin_authed", None)  # re-auth on each visit
                st.rerun()

        if errors:
            for e in errors:
                st.error(e)

        if banks:
            total_q = sum(len(b.get("questions", [])) for b in banks)
            st.caption(f"{len(banks)} bank{'s' if len(banks) != 1 else ''} · {total_q} questions")


# ══════════════════════════════════════════════════════════════════════════════
# HOME SCREEN
# ══════════════════════════════════════════════════════════════════════════════

def render_home(banks):
    uid = st.session_state.user_id

    # Dynamic welcome banner
    bank_title = banks[0].get("title", "Practice Bank") if banks else "Practice Bank"
    bank_desc = banks[0].get("description", "") if banks else ""

    st.markdown(f"""
    <div style="background:linear-gradient(135deg,#01696F 0%,#0C4E54 100%);
                border-radius:12px;padding:26px 30px;margin-bottom:20px;">
        <div style="color:#E0F5F5;font-size:0.8rem;font-weight:700;
                    letter-spacing:0.12em;text-transform:uppercase;margin-bottom:6px;">
            NGN NCLEX Simulator · Mastery Platform
        </div>
        <div style="color:#FFFFFF;font-size:1.45rem;font-weight:800;line-height:1.25;margin-bottom:8px;">
            {h(bank_title)}
        </div>
        <div style="color:#A7D8D8;font-size:0.9rem;line-height:1.6;max-width:680px;">
            {h(bank_desc) if bank_desc else
            "Framework-driven mastery practice with all 6 NGN question formats."}
        </div>
    </div>""", unsafe_allow_html=True)

    if not banks:
        st.warning("No question banks found. Place a .json bank file in the app folder, "
                   "or use the Generate Bank tab to create one.")
        return

    left, right = st.columns([6, 4])

    with left:
        # Layer system
        with st.expander("📚 The 6-Layer Mastery Framework", expanded=False):
            for lyr in LAYER_ORDER:
                info = LAYER_INFO[lyr]
                thr = LAYER_STOP_RULES.get(lyr, 68)
                st.markdown(
                    f'<div style="border-left:3px solid #01696F;padding:6px 12px;margin:4px 0;">'
                    f'<span class="badge {info["cls"]}">{info["long"]}</span>'
                    f'<span style="font-size:0.78rem;color:#6B7280;margin-left:8px;">'
                    f'Stop rule: {thr}%</span></div>',
                    unsafe_allow_html=True)

        # Study schedule (fixed: renders as HTML, not raw tags)
        with st.expander("📅 Phase 6 — Study Schedule", expanded=False):
            rows_html = ""
            for day, lyr, desc in STUDY_SCHEDULE:
                # LAYER_INFO has no 'All' key — use a safe fallback for Exam Eve row
                info = LAYER_INFO.get(lyr, {})
                badge_cls = info.get("cls", "badge-ngn") if info else "badge-ngn"
                badge_label = info.get("label", lyr) if info else lyr
                rows_html += (
                    f'<tr>'
                    f'<td style="font-weight:700;color:#374151;padding:7px 10px;white-space:nowrap;">{h(day)}</td>'
                    f'<td style="padding:7px 10px;"><span class="badge {badge_cls}">{h(badge_label)}</span></td>'
                    f'<td style="color:#6B7280;font-size:0.85rem;padding:7px 10px;">{h(desc)}</td>'
                    f'</tr>')

            st.markdown(f"""
            <table style="width:100%;border-collapse:collapse;border:1px solid #E5E7EB;">
                <thead><tr style="background:#F9FAFB;">
                    <th style="text-align:left;padding:8px 10px;font-size:0.8rem;color:#6B7280;border-bottom:1px solid #E5E7EB;">Day</th>
                    <th style="text-align:left;padding:8px 10px;font-size:0.8rem;color:#6B7280;border-bottom:1px solid #E5E7EB;">Focus</th>
                    <th style="text-align:left;padding:8px 10px;font-size:0.8rem;color:#6B7280;border-bottom:1px solid #E5E7EB;">Goal</th>
                </tr></thead>
                <tbody>{rows_html}</tbody>
            </table>""", unsafe_allow_html=True)

        # Recent progress summary
        bid = banks[0].get("id", "default")
        mastery = get_layer_mastery_summary(uid, bid)
        if mastery:
            st.markdown("#### Your Layer Mastery")
            cols = st.columns(len(LAYER_ORDER))
            for i, lyr in enumerate(LAYER_ORDER):
                d = mastery.get(lyr)
                info = LAYER_INFO[lyr]
                if not d:
                    cols[i].markdown(
                        f'<div style="text-align:center;padding:6px;border:1px solid #E5E7EB;border-radius:8px;">'
                        f'<div style="font-size:0.68rem;color:#9CA3AF;">{info["label"]}</div>'
                        f'<div style="color:#CBD5E1;font-size:0.9rem;">—</div></div>',
                        unsafe_allow_html=True)
                else:
                    color = "#059669" if d["is_mastered"] else "#EF4444"
                    thr = d["threshold"]
                    status_txt = "✓ Mastered" if d["is_mastered"] else f"Need {thr}%"
                    cols[i].markdown(
                        f'<div style="text-align:center;padding:6px;border:1px solid #E5E7EB;border-radius:8px;">'
                        f'<div style="font-size:0.68rem;color:#6B7280;">{info["label"]}</div>'
                        f'<div style="font-size:1.1rem;font-weight:800;color:{color};">{d["last_pct"]:.0f}%</div>'
                        f'<div style="font-size:0.62rem;color:{color};">{status_txt}</div>'
                        f'</div>', unsafe_allow_html=True)

    with right:
        st.markdown("#### Start a Session")

        # Bank picker
        bank_titles = [b.get("title", f"Bank {i + 1}") for i, b in enumerate(banks)]
        bank_idx = st.selectbox("Question Bank", range(len(banks)),
                                format_func=lambda i: bank_titles[i],
                                key="home_bank_idx")
        bank = banks[bank_idx]
        qs = bank.get("questions", [])
        bid = bank.get("id", "default")

        # Layer filter with lock status
        all_layers = sorted(
            set(q.get("layer", "?") for q in qs),
            key=lambda x: LAYER_ORDER.index(x) if x in LAYER_ORDER else 99)
        layer_options = ["All Layers"] + all_layers

        layer_display = []
        for lo in layer_options:
            if lo == "All Layers":
                layer_display.append("All Layers — full mixed practice")
            else:
                unlocked, reason = layer_is_unlocked(uid, bid, lo)
                lock_icon = "" if unlocked else "🔒 "
                info = LAYER_INFO.get(lo, {})
                layer_display.append(f"{lock_icon}{info.get('long', lo)}")

        layer_sel_idx = st.selectbox("Layer", range(len(layer_options)),
                                     format_func=lambda i: layer_display[i],
                                     key="home_layer_sel")
        layer_filter = layer_options[layer_sel_idx]

        # Show lock message if applicable
        if layer_filter != "All Layers":
            unlocked, reason = layer_is_unlocked(uid, bid, layer_filter)
            if not unlocked:
                st.markdown(f'<div class="lock-msg">🔒 {h(reason)}</div>', unsafe_allow_html=True)

        # Mode
        mode = st.selectbox("Study Mode", MODES,
                            format_func=lambda m: MODE_LABELS[m],
                            key="home_mode")

        # Question count with availability note
        filtered_qs = ([q for q in qs if q.get("layer") == layer_filter]
                       if layer_filter != "All Layers" else qs)
        n_avail = len(filtered_qs)

        q_count = st.slider("Questions", 1, max(1, n_avail), min(10, n_avail),
                            key="home_qcount")
        st.caption(f"{n_avail} available in this bank/filter (not a framework cap)")

        # Timer
        use_timer = st.toggle("Timer", value=True, key="home_timer")
        timer_min = 0
        if use_timer:
            timer_min = st.number_input("Minutes", 5, 180, q_count * 2, step=5,
                                        key="home_timer_min")

        # Start button
        st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)

        can_start = True
        if layer_filter != "All Layers":
            unlocked, _ = layer_is_unlocked(uid, bid, layer_filter)
            if not unlocked:
                can_start = False

        if st.button("▶  Start Practice Session", type="primary",
                     use_container_width=True, disabled=(not can_start or n_avail == 0)):
            selected = random.sample(filtered_qs, min(q_count, n_avail))
            st.session_state.update({
                "screen": "test",
                "active_bank": bank,
                "active_questions": selected,
                "active_layer": layer_filter,
                "active_mode": mode,
                "answers": {},
                "current_q": 0,
                "submitted": False,
                "start_time": time.time(),
                "session_saved": False,
                "use_timer": use_timer,
                "timer_minutes": timer_min,
            })
            st.rerun()


# ══════════════════════════════════════════════════════════════════════════════
# TEST SCREEN
# ══════════════════════════════════════════════════════════════════════════════

def render_test():
    # Autorefresh: prefer pip package, fall back to JS via st.components
    if st.session_state.get("use_timer"):
        if HAS_AUTOREFRESH:
            st_autorefresh(interval=5000, key="timer_tick")
        else:
            import streamlit.components.v1 as components
            components.html(
                '<script>setTimeout(function(){window.parent.location.reload();},10000);</script>',
                height=0)

    questions = st.session_state.get("active_questions", [])
    cur_idx = st.session_state.get("current_q", 0)
    bank = st.session_state.get("active_bank", {})
    layer = st.session_state.get("active_layer", "All Layers")
    mode = st.session_state.get("active_mode", "HYBRID")

    if not questions:
        st.warning("No questions loaded.")
        return

    # Header: bank / mode / layer / timer
    st.markdown(
        f'<div style="display:flex;justify-content:space-between;align-items:center;'
        f'margin-bottom:8px;flex-wrap:wrap;gap:4px;">'
        f'<div style="font-size:0.82rem;color:#6B7280;">'
        f'<b>{h(bank.get("title", ""))}</b> · {h(mode)} · Layer: {h(layer)}</div>'
        f'<div style="font-size:0.82rem;color:#6B7280;">'
        f'Q {cur_idx + 1}/{len(questions)}</div></div>',
        unsafe_allow_html=True)

    # Timer — st.empty() writes in-place so the display updates each 5-s
    # refresh cycle without stacking duplicate elements.
    auto_submit = False
    if st.session_state.get("use_timer"):
        timer_slot = st.empty()
        start = st.session_state.get("start_time", time.time())
        minutes = st.session_state.get("timer_minutes", 30)
        rem = max(0, minutes * 60 - (time.time() - start))
        mins, secs = int(rem) // 60, int(rem) % 60
        cls = "timer-ok" if rem > 120 else ("timer-warn" if rem > 30 else "timer-danger")
        if rem <= 0:
            timer_slot.markdown(
                '<div class="timer-danger">⏰ Time up — auto-submitting…</div>',
                unsafe_allow_html=True)
            auto_submit = True
        else:
            timer_slot.markdown(
                f'<div class="{cls}">⏱ {mins:02d}:{secs:02d}</div>',
                unsafe_allow_html=True)

    if auto_submit:
        time.sleep(0.3)
        st.session_state.screen = "review"
        st.rerun()

    st.markdown("---")

    q = questions[cur_idx]
    qid = f"{cur_idx}_{q.get('id', cur_idx)}"
    qt = q["type"]

    if qid not in st.session_state.answers:
        st.session_state.answers[qid] = {} if qt in ("BOWTIE", "MATRIX", "TREND", "CLOZE") else []

    render_qcard_top(q, cur_idx, len(questions))

    # Render answer widget
    {"MC": render_mc, "SATA": render_sata, "BOWTIE": render_bowtie,
     "MATRIX": render_matrix, "TREND": render_trend, "CLOZE": render_cloze
     }.get(qt, lambda *a: None)(q, qid, False)

    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    # Nav
    answered = is_answered(q, qid)
    is_last = cur_idx == len(questions) - 1

    _, nav_r = st.columns([5, 3])
    with nav_r:
        if is_last:
            if st.button("✅ Submit Session", type="primary",
                         use_container_width=True, disabled=not answered):
                st.session_state.screen = "review"
                st.rerun()
        else:
            if st.button("Next Question →", type="primary",
                         use_container_width=True, disabled=not answered):
                st.session_state.current_q += 1
                st.rerun()

    if not answered:
        st.caption("Answer all parts to continue.")


# ══════════════════════════════════════════════════════════════════════════════
# REVIEW SCREEN
# ══════════════════════════════════════════════════════════════════════════════

def render_review():
    uid = st.session_state.user_id
    questions = st.session_state.get("active_questions", [])
    answers = st.session_state.get("answers", {})
    bank = st.session_state.get("active_bank", {})
    layer = st.session_state.get("active_layer", "All Layers")
    mode = st.session_state.get("active_mode", "HYBRID")

    if not questions:
        st.warning("No session data.")
        return

    # Grade
    answers_keyed = {}
    for i, q in enumerate(questions):
        qid = f"{i}_{q.get('id', i)}"
        answers_keyed[qid] = answers.get(qid)

    total_e, total_m, details, layer_stats, type_stats, missed_pairs, missed_concepts = \
        aggregate_results(questions, answers_keyed)
    pct = (total_e / total_m * 100) if total_m else 0

    # Save once
    if not st.session_state.get("session_saved"):
        elapsed = int(time.time() - st.session_state.get("start_time", time.time()))
        bid = bank.get("id", "default")
        save_session(
            user_id=uid, bank_id=bid, bank_title=bank.get("title", ""),
            layer=layer, mode=mode, score_pct=pct,
            earned=total_e, max_pts=total_m, q_count=len(questions),
            elapsed_sec=elapsed,
            layer_breakdown=layer_stats,
            missed_concepts=list(set(missed_concepts)),
            missed_pairs_list=list(set(missed_pairs)),
            miss_details=details)
        st.session_state.session_saved = True

    # Score header with mode
    pass_color = "#059669" if pct >= PASSING_PCT else "#EF4444"
    pass_label = "PASS" if pct >= PASSING_PCT else "BELOW PASSING"

    st.markdown(f"""
    <div style="background:{'#D1FAE5' if pct >= PASSING_PCT else '#FEE2E2'};
                border-radius:12px;padding:20px 24px;margin-bottom:16px;">
        <div style="font-size:0.78rem;font-weight:700;color:{pass_color};
                    text-transform:uppercase;letter-spacing:0.1em;margin-bottom:4px;">{pass_label}</div>
        <div style="font-size:2.4rem;font-weight:900;color:{pass_color};line-height:1;">{pct:.1f}%</div>
        <div style="font-size:0.88rem;color:#374151;margin-top:4px;">
            {total_e}/{total_m} pts · {len(questions)} questions ·
            <b>{h(mode)}</b> · Layer: {h(layer)} · Bank: {h(bank.get('title', ''))}
        </div>
    </div>""", unsafe_allow_html=True)

    # Layer breakdown
    if layer_stats:
        st.markdown("**Layer breakdown:**")
        cols = st.columns(min(len(layer_stats), 6))
        for i, (lyr, (e, m)) in enumerate(layer_stats.items()):
            if i >= len(cols):
                break
            lp = (e / m * 100) if m else 0
            ready, needed = check_layer_readiness(lyr, lp)
            info = LAYER_INFO.get(lyr, {})
            color = "#059669" if ready else "#EF4444"
            cols[i].markdown(
                f'<div style="text-align:center;padding:8px;border:1px solid #E5E7EB;border-radius:8px;">'
                f'<div style="font-size:0.7rem;color:#6B7280;">{info.get("label", lyr)}</div>'
                f'<div style="font-size:1.1rem;font-weight:800;color:{color};">{lp:.0f}%</div>'
                f'<div style="font-size:0.68rem;color:{color};">{"✓ Ready" if ready else f"Need {needed}%"}</div></div>',
                unsafe_allow_html=True)

    # Missed pairs warning
    if missed_pairs:
        st.markdown(
            f'<div style="background:#FEF2F2;border:1px solid #FECACA;border-radius:8px;'
            f'padding:10px 14px;margin:10px 0;">'
            f'🔴 <b>Missed interference pairs:</b> {h(", ".join(set(missed_pairs)))}</div>',
            unsafe_allow_html=True)

    # ── NEXT-STEP RECOMMENDATIONS ──
    st.markdown("---")
    st.markdown("### 🧭 What to Do Next")

    bid = bank.get("id", "default")
    mastery = get_layer_mastery_summary(uid, bid)
    weak_all = get_weak_concepts(uid, bid, limit=5)
    fp = get_framework_progress(uid, bid)

    recs = generate_recommendation(
        uid, bid, layer, pct, layer_stats,
        missed_pairs, missed_concepts, mastery, weak_all,
        framework_progress=fp)

    for rec in recs:
        priority_icon = {1: "🔴", 2: "🟡", 3: "🟢"}.get(rec["priority"], "⚪")
        st.markdown(
            f'<div class="rec-card">'
            f'<div style="font-size:0.88rem;font-weight:700;color:#01696F;">'
            f'{priority_icon} {h(rec["action"])}</div>'
            f'<div style="font-size:0.82rem;color:#374151;margin-top:3px;">'
            f'{h(rec["detail"])}</div></div>',
            unsafe_allow_html=True)

    # ── QUESTION-BY-QUESTION REVIEW ──
    st.markdown("---")
    st.markdown("### Question Review & Rationales")

    for i, (q, earned, max_pts, detail) in enumerate(details):
        qid = f"{i}_{q.get('id', i)}"
        qt = q["type"]
        ratio = earned / max_pts if max_pts else 0
        label = ("✓ Correct" if ratio == 1
                 else f"Partial ({earned}/{max_pts})" if ratio > 0
                 else "✗ Incorrect")
        score_color = "#059669" if ratio == 1 else ("#D97706" if ratio > 0 else "#DC2626")

        with st.expander(
                f"Q{i + 1}. [{label}] {q['text'][:80]}{'…' if len(q['text']) > 80 else ''}",
                expanded=(ratio < 1)):

            render_qcard_top(q, i, len(questions))
            {"MC": render_mc, "SATA": render_sata, "BOWTIE": render_bowtie,
             "MATRIX": render_matrix, "TREND": render_trend, "CLOZE": render_cloze
             }.get(qt, lambda *a: None)(q, qid, True)

            st.markdown(
                f'<div style="font-size:0.88rem;font-weight:700;color:{score_color};'
                f'margin:8px 0;">{label} — {earned}/{max_pts} pts</div>',
                unsafe_allow_html=True)

            # Per-option rationales (MC/SATA)
            if qt in ("MC", "SATA") and q.get("option_rationales"):
                st.markdown('<div style="font-size:0.8rem;font-weight:700;color:#374151;margin-top:8px;">Per-Option:</div>',
                            unsafe_allow_html=True)
                correct = set(q.get("correct_answers", []))
                user = set(detail.get("user", []))
                for key in sorted(q["option_rationales"].keys()):
                    rat = q["option_rationales"][key]
                    is_c = key in correct
                    is_u = key in user
                    icon = "✓" if is_c else "✗"
                    color = "#059669" if is_c else "#EF4444"
                    you = " ← your answer" if is_u else ""
                    st.markdown(
                        f'<div style="font-size:0.82rem;padding:3px 0;">'
                        f'<span style="color:{color};font-weight:700;">{icon} {h(key)}.</span> '
                        f'{h(rat)}<em style="color:#9CA3AF;">{you}</em></div>',
                        unsafe_allow_html=True)

            # Cell rationales (MATRIX)
            if qt == "MATRIX" and q.get("cell_rationales"):
                row_map = {r["id"]: r["label"] for r in q.get("matrix", {}).get("rows", [])}
                for rid, rat in q["cell_rationales"].items():
                    lbl = row_map.get(rid, rid)
                    st.markdown(
                        f'<div style="font-size:0.82rem;padding:3px 0;border-bottom:1px solid #F3F4F6;">'
                        f'<b>{h(lbl)}:</b> {h(rat)}</div>',
                        unsafe_allow_html=True)

            # Bowtie rationales
            if qt == "BOWTIE" and q.get("bowtie_rationales"):
                for part in ("condition", "actions", "parameters"):
                    r = q["bowtie_rationales"].get(part, "")
                    if r:
                        st.markdown(
                            f'<div style="font-size:0.82rem;padding:2px 0;">'
                            f'<b>{part.title()}:</b> {h(r)}</div>',
                            unsafe_allow_html=True)

            # Overall rationale
            rationale = q.get("rationale", "")
            if rationale:
                src = q.get("source_reference", "")
                src_html = f' <span style="color:#9CA3AF;font-style:italic;">({h(src)})</span>' if src else ""
                st.markdown(
                    f'<div style="background:#F0FAFA;border-left:3px solid #01696F;'
                    f'border-radius:0 6px 6px 0;padding:10px 14px;margin-top:8px;">'
                    f'<div style="font-size:0.78rem;font-weight:700;color:#01696F;margin-bottom:4px;">'
                    f'📚 Rationale{src_html}</div>'
                    f'<div style="font-size:0.85rem;color:#1E293B;line-height:1.6;">{h(rationale)}</div></div>',
                    unsafe_allow_html=True)

            # Miss-type
            miss_type = detail.get("inferred_miss_type", "")
            if miss_type and earned < max_pts:
                explanation = get_miss_explanation(miss_type)
                st.markdown(
                    f'<div style="background:#FFFBEB;border:1px solid #FDE68A;border-radius:6px;'
                    f'padding:8px 12px;margin-top:8px;">'
                    f'<div style="font-size:0.78rem;font-weight:700;color:#92400E;">'
                    f'🔎 Miss Type: {h(miss_type)}</div>'
                    f'<div style="font-size:0.82rem;color:#78350F;margin-top:3px;">{h(explanation)}</div></div>',
                    unsafe_allow_html=True)

    st.markdown("---")
    if st.button("🏠 Back to Home", type="primary"):
        st.session_state.screen = "home"
        st.rerun()


# ══════════════════════════════════════════════════════════════════════════════
# PROGRESS SCREEN
# ══════════════════════════════════════════════════════════════════════════════

def render_progress(banks):
    uid = st.session_state.user_id
    st.markdown("## 📊 Progress History")

    sessions = get_session_history(uid, limit=100)
    if not sessions:
        st.info("No sessions yet. Complete your first practice to see progress.")
        return

    import pandas as pd
    rows = []
    for s in sessions:
        rows.append({
            "Date": s["ts"][:16] if s["ts"] else "",
            "Bank": s["bank_title"] or s["bank_id"],
            "Layer": s["layer"] or "All",
            "Mode": s.get("mode", "—"),
            "Score": f"{s['score_pct']:.1f}%",
            "Points": f"{s['earned']}/{s['max_pts']}",
            "Qs": s["q_count"],
            "Time": f"{s['elapsed_sec'] // 60}m" if s.get("elapsed_sec") else "—",
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    # Per-bank mastery
    for bank in banks:
        bid = bank.get("id", "")
        title = bank.get("title", bid)
        mastery = get_layer_mastery_summary(uid, bid)
        if not mastery:
            continue
        st.markdown(f"#### {h(title)} — Layer Mastery")
        cols = st.columns(len(LAYER_ORDER))
        for i, lyr in enumerate(LAYER_ORDER):
            d = mastery.get(lyr)
            info = LAYER_INFO[lyr]
            if not d:
                cols[i].markdown(
                    f'<div style="text-align:center;padding:6px;border:1px solid #E5E7EB;border-radius:8px;">'
                    f'<div style="font-size:0.68rem;color:#9CA3AF;">{info["label"]}</div>'
                    f'<div style="color:#CBD5E1;">—</div></div>',
                    unsafe_allow_html=True)
            else:
                color = "#059669" if d["is_mastered"] else "#EF4444"
                cols[i].markdown(
                    f'<div style="text-align:center;padding:6px;border:1px solid #E5E7EB;border-radius:8px;">'
                    f'<div style="font-size:0.68rem;color:#6B7280;">{info["label"]}</div>'
                    f'<div style="font-size:1.1rem;font-weight:800;color:{color};">{d["last_pct"]:.0f}%</div>'
                    f'<div style="font-size:0.62rem;color:{color};">'
                    f'{d["session_count"]} sessions · {"✓" if d["is_mastered"] else "✗"}</div></div>',
                    unsafe_allow_html=True)

        pairs = get_priority_pairs(uid, bid)
        if pairs:
            st.markdown("**High-miss interference pairs:**")
            for p in pairs[:5]:
                st.markdown(f'⚠ **{h(p["pair_name"])}** — missed {p["miss_count"]}×')


# ══════════════════════════════════════════════════════════════════════════════
# FRAMEWORK DASHBOARD
# ══════════════════════════════════════════════════════════════════════════════

def render_dashboard(banks):
    uid = st.session_state.user_id
    st.markdown("## 🗺 Framework Dashboard")

    if not banks:
        st.info("No banks loaded.")
        return

    for bank in banks:
        bid = bank.get("id", "default")
        title = bank.get("title", "Bank")
        mastery = get_layer_mastery_summary(uid, bid)
        weak = get_weak_concepts(uid, bid, limit=5)
        pairs = get_priority_pairs(uid, bid)
        sessions = get_session_history(uid, bid, limit=50)

        st.markdown(f"### {h(title)}")

        # ── Framework State Banner ──
        fp = get_framework_progress(uid, bid)
        if fp:
            day = fp.get("current_day", 1)
            rec_next = fp.get("recommended_next", "")
            rem_q = fp.get("remediation_queue", [])
            st.markdown(
                f'<div style="background:#F0FAFA;border:2px solid #01696F;border-radius:10px;'
                f'padding:14px 18px;margin-bottom:14px;">'
                f'<div style="font-size:0.82rem;font-weight:700;color:#01696F;">'
                f'📅 Framework Day {day}</div>'
                f'<div style="font-size:0.95rem;font-weight:600;color:#111827;margin-top:4px;">'
                f'Next: {h(rec_next) if rec_next else "Complete a session to get a recommendation"}</div>'
                + (f'<div style="font-size:0.82rem;color:#DC2626;margin-top:4px;">'
                   f'⚠ Remediation queue: {h(", ".join(rem_q[:3]))}</div>' if rem_q else '')
                + f'</div>',
                unsafe_allow_html=True)

        # Mastery roadmap
        st.markdown("#### Layer Progression")
        for lyr in LAYER_ORDER:
            info = LAYER_INFO[lyr]
            d = mastery.get(lyr)
            thr = LAYER_STOP_RULES.get(lyr, 68)
            unlocked, reason = layer_is_unlocked(uid, bid, lyr)

            if not d:
                status = "🔒 Locked" if not unlocked else "⬜ Not started"
                color = "#9CA3AF"
                pct_str = "—"
            else:
                if d["is_mastered"]:
                    status = "✅ Mastered"
                    color = "#059669"
                else:
                    status = f"🔄 In progress ({d['session_count']} sessions)"
                    color = "#D97706"
                pct_str = f"{d['last_pct']:.0f}%"

            bar_pct = min(100, d["last_pct"] / thr * 100) if d else 0
            st.markdown(
                f'<div style="border:1px solid #E5E7EB;border-radius:8px;padding:10px 14px;margin-bottom:6px;">'
                f'<div style="display:flex;justify-content:space-between;align-items:center;">'
                f'<div><span class="badge {info["cls"]}">{info["long"]}</span>'
                f'<span style="font-size:0.78rem;color:{color};margin-left:8px;">{status}</span></div>'
                f'<div style="font-size:1rem;font-weight:800;color:{color};">{pct_str}</div></div>'
                f'<div style="background:#E5E7EB;border-radius:4px;height:6px;margin-top:6px;">'
                f'<div style="background:{color};height:6px;border-radius:4px;width:{bar_pct:.0f}%;"></div></div>'
                f'<div style="font-size:0.72rem;color:#9CA3AF;margin-top:3px;">Stop rule: {thr}%</div>'
                f'</div>',
                unsafe_allow_html=True)

        # Weak concepts
        if weak:
            st.markdown("#### Weak Concepts")
            for w in weak:
                st.markdown(f'⚠ **{h(w["concept_bucket"])}** — {w["miss_count"]} misses')

        # High-miss pairs
        if pairs:
            st.markdown("#### Interference Pair Heatmap")
            for p in pairs[:8]:
                bar_w = min(100, p["miss_count"] * 20)
                st.markdown(
                    f'<div style="display:flex;align-items:center;gap:8px;margin:3px 0;">'
                    f'<div style="min-width:180px;font-size:0.82rem;font-weight:600;">{h(p["pair_name"])}</div>'
                    f'<div style="flex:1;background:#FEE2E2;border-radius:4px;height:8px;">'
                    f'<div style="background:#EF4444;height:8px;border-radius:4px;width:{bar_w}%;"></div></div>'
                    f'<div style="font-size:0.78rem;color:#EF4444;">{p["miss_count"]}×</div></div>',
                    unsafe_allow_html=True)

        # Trend by session
        if len(sessions) >= 2:
            st.markdown("#### Score Trend (last 20 sessions)")
            import pandas as pd
            trend_data = []
            for s in reversed(sessions[:20]):
                trend_data.append({
                    "Date": s["ts"][:10] if s["ts"] else "",
                    "Score %": s["score_pct"],
                    "Layer": s["layer"] or "All",
                })
            df = pd.DataFrame(trend_data)
            st.line_chart(df, x="Date", y="Score %")

        st.markdown("---")


# ══════════════════════════════════════════════════════════════════════════════
# GENERATE BANK (Admin)
# ══════════════════════════════════════════════════════════════════════════════

def _save_bank(bank, unit_name, provider_tag):
    """Save a generated bank to BANKS_DIR (persistent on Render, local subfolder otherwise)."""
    import re as _re
    slug = _re.sub(r"[^a-z0-9]+", "-", unit_name.lower()).strip("-")
    filename = f"bank-{slug}-{provider_tag}.json"
    # Ensure BANKS_DIR exists (auto-created on first save)
    try:
        os.makedirs(BANKS_DIR, exist_ok=True)
    except Exception as exc:
        st.error(f"Cannot create banks directory ({BANKS_DIR}): {exc}")
        return
    path = os.path.join(BANKS_DIR, filename)
    try:
        n = len(bank.get("questions", []))
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(bank, fh, indent=2, ensure_ascii=False)
        st.success(f"✅ **{filename}** — {n} questions saved to `{BANKS_DIR}`.")
    except Exception as exc:
        st.error(f"Failed to write {filename}: {exc}")


def _show_layer_dist(bank):
    """Show layer distribution for a bank."""
    from config import LAYER_INFO
    dist = {}
    for q in bank.get("questions", []):
        l = q.get("layer", "?")
        dist[l] = dist.get(l, 0) + 1
    for lyr, count in sorted(dist.items()):
        info = LAYER_INFO.get(lyr, {})
        label = info.get("label", lyr)
        st.caption(f"{label}: {count}")


def render_generate():
    """Admin screen: generate a question bank with configurable LLM provider."""
    esc = _html.escape

    st.markdown(
        '<h2 style="color:#01696F;margin-bottom:4px;">⚙️ Generate Question Bank</h2>'
        '<p style="color:#6B7280;font-size:0.88rem;margin-top:0;">Upload lecture PDFs — '
        'the framework pipeline builds a full layered bank (A → NGN). '
        'Choose between direct Anthropic, Perplexity Agent API, or compare both.</p>',
        unsafe_allow_html=True)

    # ── Import + dep check ────────────────────────────────────────────────────
    try:
        from generate_bank import (
            deps_ok, api_key_ok, run_pipeline, run_compare,
            PROVIDER_ANTHROPIC, PROVIDER_PERPLEXITY, PROVIDER_COMPARE,
            ANTHROPIC_MODELS, PERPLEXITY_MODELS,
        )
    except ImportError as e:
        st.error(f"generate_bank module error: {e}")
        return

    # ── Form ──────────────────────────────────────────────────────────────────
    with st.form("generate_form"):
        st.markdown("#### 1. Upload source files")
        uploaded = st.file_uploader(
            "Upload PDF or HTML files (Ctrl/Cmd for multiple)",
            type=["pdf", "html", "htm", "md", "txt"],
            accept_multiple_files=True)

        st.markdown("#### 2. Configure generation")
        col1, col2 = st.columns(2)
        with col1:
            unit_name = st.text_input(
                "Unit / Bank name",
                placeholder="e.g. Unit 4 HCIIIA — GI/Urology")
        with col2:
            mode = st.selectbox("Generation mode",
                                options=["HYBRID", "NCLEX-FIRST", "PROF-FIRST"])

        prof_patterns = st.text_area(
            "Professor emphasis (optional)",
            placeholder="e.g. Professor tests TURP nursing actions, CBI formula…",
            height=80)

        st.markdown("#### 3. LLM Provider")
        provider = st.selectbox(
            "Provider",
            options=[PROVIDER_ANTHROPIC, PROVIDER_PERPLEXITY, PROVIDER_COMPARE],
            format_func=lambda p: {
                PROVIDER_ANTHROPIC: "Direct Anthropic API",
                PROVIDER_PERPLEXITY: "Perplexity Agent API (Anthropic model)",
                PROVIDER_COMPARE: "Compare — run both, save both banks",
            }[p],
            help="Compare mode runs the same prompts through both providers "
                 "so you can evaluate output quality side by side.")

        pcol1, pcol2 = st.columns(2)
        with pcol1:
            anthropic_model = st.selectbox(
                "Anthropic model",
                options=ANTHROPIC_MODELS,
                help="Used when provider is Direct Anthropic or Compare.")
        with pcol2:
            perplexity_model = st.selectbox(
                "Perplexity model",
                options=PERPLEXITY_MODELS,
                help="Used when provider is Perplexity Agent or Compare.")

        run_btn = st.form_submit_button("🚀 Generate Bank", type="primary")

    if not run_btn:
        with st.expander("How the pipeline works", expanded=False):
            st.markdown("""
**Phase 1 — Extract** text from all uploaded files.

**Phase 2 — Blueprint** — concept buckets, Tier 1/2 facts, NCLEX categories.

**Phase 3 — Interference Map** — confusion pairs for Layer D.

**Phase 4 — Layer generation** (A → A-Applied → B → C → D → NGN).

**Phase 5 — Validate & repair** — schema enforcement.

**Phase 6 — Save** as `bank-{unit-name}.json` (separate file per bank).

**Providers:**
- **Direct Anthropic** — calls the Anthropic API directly via the `anthropic` SDK.
- **Perplexity Agent** — calls Perplexity's Agent API (`POST /v1/agent`) with an
  Anthropic model like `anthropic/claude-sonnet-4-5`. Uses the `perplexityai` SDK.
- **Compare** — runs both on the same prompts and saves two separate banks.
""")
        return

    # ── Validation ────────────────────────────────────────────────────────────
    if not uploaded:
        st.error("Upload at least one file.")
        return
    if not unit_name.strip():
        st.error("Enter a unit/bank name.")
        return

    # Check deps + keys for chosen provider
    actual_provider = provider
    ok, dep_msg = deps_ok(actual_provider)
    if not ok:
        st.error(dep_msg)
        st.info("Install missing packages: `pip install anthropic pdfplumber perplexityai`")
        return
    key_ok, key_msg = api_key_ok(actual_provider)
    if not key_ok:
        st.warning(f"**Missing API key(s):** {key_msg}\n\n"
                   "Set them in your environment or Render dashboard.")
        return

    file_data = [(f.name, f.read()) for f in uploaded]

    status_box = st.empty()
    progress_bar = st.progress(0)
    log_box = st.empty()
    log_lines = []

    def _progress(step, total, msg):
        pct = int(step / total * 100) if total else 0
        progress_bar.progress(min(pct, 100))
        log_lines.append(f"[{step}/{total}] {msg}")
        log_box.code("\n".join(log_lines[-12:]))
        status_box.info(msg)

    # ── Run ───────────────────────────────────────────────────────────────────
    unit = unit_name.strip()
    profs = prof_patterns.strip() or None

    if actual_provider == PROVIDER_COMPARE:
        with st.spinner("Running BOTH providers — this takes 4–8 minutes…"):
            try:
                bank_a, bank_p, warnings = run_compare(
                    file_data, unit, mode, profs,
                    anthropic_model, perplexity_model, _progress)
            except Exception as exc:
                st.error(f"Pipeline crashed: {exc}")
                import traceback
                st.code(traceback.format_exc())
                return

        progress_bar.progress(100)

        # Save both banks
        for label, bank_obj, prov_name in [
            ("Anthropic", bank_a, "anthropic"),
            ("Perplexity", bank_p, "perplexity"),
        ]:
            if bank_obj is None:
                st.warning(f"{label} pipeline did not produce a valid bank.")
                continue
            _save_bank(bank_obj, unit, prov_name)

        if warnings:
            with st.expander(f"{len(warnings)} warning(s)", expanded=False):
                for w in warnings:
                    st.warning(w)

        # Side-by-side comparison
        if bank_a and bank_p:
            st.markdown("### Side-by-Side Comparison")
            ca, cp = st.columns(2)
            with ca:
                na = len(bank_a.get("questions", []))
                st.metric("Anthropic", f"{na} questions")
                _show_layer_dist(bank_a)
            with cp:
                np_ = len(bank_p.get("questions", []))
                st.metric("Perplexity", f"{np_} questions")
                _show_layer_dist(bank_p)

    else:
        # Single provider
        chosen_model = (anthropic_model if actual_provider == PROVIDER_ANTHROPIC
                        else perplexity_model)

        with st.spinner(f"Running pipeline via {actual_provider} — 2–4 minutes…"):
            try:
                bank, warnings = run_pipeline(
                    file_data, unit, mode, profs,
                    model=chosen_model, provider=actual_provider,
                    progress_callback=_progress)
            except Exception as exc:
                st.error(f"Pipeline crashed: {exc}")
                import traceback
                st.code(traceback.format_exc())
                return

        progress_bar.progress(100)

        if bank is None:
            st.error("Pipeline did not produce a valid bank.")
            if warnings:
                for w in warnings:
                    st.warning(w)
            return

        _save_bank(bank, unit, actual_provider)

        if warnings:
            with st.expander(f"{len(warnings)} warning(s)", expanded=False):
                for w in warnings:
                    st.warning(w)

    st.cache_data.clear()
    st.markdown("**Next step:** go to **Home** — new bank(s) appear in the picker automatically.")


# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════
def main():
    inject_css()

    # Auth gate
    if "user_id" not in st.session_state:
        render_auth()
        return

    banks, errors = load_banks()
    render_sidebar(banks, errors)

    if "screen" not in st.session_state:
        st.session_state.screen = "home"

    screen = st.session_state.screen

    if screen == "home":
        render_home(banks)
    elif screen == "test":
        render_test()
    elif screen == "review":
        render_review()
    elif screen == "progress":
        render_progress(banks)
    elif screen == "dashboard":
        render_dashboard(banks)
    elif screen == "generate":
        # Admin gate: ADMIN_PASSWORD env var — set this in Render dashboard
        _admin_pwd = os.environ.get("ADMIN_PASSWORD", "").strip()
        if not _admin_pwd:
            st.error("Generate Bank is not configured.")
            st.info("To enable it: go to your Render dashboard → Environment → "
                    "add `ADMIN_PASSWORD` with any password you choose. "
                    "Then redeploy. The ⚙️ Generate Bank button will appear in the sidebar.")
        elif not st.session_state.get("admin_authed"):
            st.markdown("### 🔐 Generate Bank — Admin Access")
            with st.form("admin_auth_form"):
                entered = st.text_input("Enter admin password", type="password")
                if st.form_submit_button("Unlock", type="primary"):
                    if entered == _admin_pwd:
                        st.session_state.admin_authed = True
                        st.rerun()
                    else:
                        st.error("Incorrect password.")
        else:
            render_generate()
    else:
        st.session_state.screen = "home"
        st.rerun()


if __name__ == "__main__":
    main()
