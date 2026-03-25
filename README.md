# NGN NCLEX Simulator v5.1 — Framework-Driven Mastery Platform

## What's in v5.1

### Core logic fixes (v5.1)
- **Unlock = mastery**: `layer_is_unlocked` checks `is_mastered` (same rule the UI shows). Layer A requires 3 passed dedicated sessions (≥95%) before A-Applied unlocks.
- **Mixed sessions don't advance mastery**: "All Layers" sessions are recorded in history but do not write checkpoints. Only dedicated single-layer sessions count toward mastery.
- **Generated banks are separate files**: Each generated bank saves as `bank-{slug}.json` — never merged into existing banks.
- **Role-based admin**: Generate Bank tab is gated on `is_admin` flag per user, not a shared env password.
- **Framework state is live**: `sync_framework_state()` runs after every session, updating current day, cleared layers, remediation queue, and recommended next action.
- **Deeper recommendations**: Uses framework day, long-term weak concepts, repeated interference pairs, and remediation queue — not just the current session score.
- **Env-driven deployment**: Dockerfile uses `$PORT` and `$DATABASE_PATH` — no hardcoded values.
- **Matrix visual**: Locked mode renders as a full aligned HTML table; interactive mode uses column-aligned buttons under matching headers.

### Features (v5.0)
- Multi-user auth with PBKDF2 password hashing
- Long-term session/progress storage (every attempt, full metadata)
- SATA uses checkboxes (real NCLEX behavior)
- Dynamic bank-driven titles (no hardcoded Unit 4)
- Framework dashboard with mastery roadmap, weak concepts, interference pair heatmap
- Score trend charts
- Auto-refresh timer with JS fallback

## Quick start

```bash
pip install -r requirements.txt
streamlit run app.py
```

See `HOW_TO_RUN.md` for Render, Docker, and HuggingFace deployment instructions.

## Admin setup (Generate Bank feature)

The Generate Bank tab is protected by the `ADMIN_PASSWORD` environment variable.
Set it in your Render dashboard (or as a local environment variable) and the
⚙️ Generate Bank button will appear in the sidebar after login.

```
# Render: set in dashboard → Environment
ADMIN_PASSWORD=your-chosen-password

# Local
set ADMIN_PASSWORD=your-chosen-password   # Windows
export ADMIN_PASSWORD=your-chosen-password  # Mac/Linux
```

**Advanced:** You can also grant per-user admin access via the database flag:
```bash
python -c "from persistence import create_user; create_user('admin','yourpass','Admin',is_admin=True)"
```
This is only needed if you want different users to have different admin levels.
For most users, setting `ADMIN_PASSWORD` is all that's required.

## File structure

```
app.py              — Main entry, routing, all screens
config.py           — Constants (layers, stop rules, modes, schedule)
grading.py          — Grading + miss-type inference
persistence.py      — SQLite (user-scoped, PBKDF2, framework state sync)
recommendation.py   — Framework-faithful next-step engine
renderers.py        — All 6 question-type renderers
generate_bank.py    — AI pipeline: PDF → standalone bank file
questions.json      — Default question bank
bank-*.json         — Generated banks (one per unit)
Dockerfile          — Env-driven container ($PORT, $DATABASE_PATH)
render.yaml         — Render deployment config
```
