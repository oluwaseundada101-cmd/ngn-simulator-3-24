# NGN NCLEX Simulator v5.1 — How to Run

---

## Quick Start Options

| Method | Best for | Time to launch |
|--------|----------|---------------|
| Render.com (Docker) | Hosted, shareable link, persistent data | ~5 min |
| Local (Windows) | Offline, study on laptop | ~5 min |
| HuggingFace Spaces | Free public hosting | ~10 min |

---

## Option 1 — Render.com (Recommended for hosted access)

### First-time deploy

1. Push this folder to a GitHub repo.
2. Go to [render.com](https://render.com) → New → Web Service → Connect your GitHub repo.
3. Render will auto-detect `render.yaml` and configure everything.
4. In **Environment** tab, add these variables:

   | Variable | Value | Required? |
   |----------|-------|-----------|
   | `DATABASE_PATH` | `/data/progress.db` | Yes (auto-set by render.yaml) |
   | `ANTHROPIC_API_KEY` | `sk-ant-...` | Only for Generate Bank feature |

5. Click **Deploy**. First build takes ~3 minutes.

### Re-deploy after changes

Push new commits to your GitHub repo — Render auto-deploys on push.

---

## Option 2 — Local (Windows)

### Requirements

- **Python 3.11** from [python.org](https://python.org/downloads)
- pip (comes with Python)

### Steps

1. Double-click **RUN_LOCAL.bat** — it installs dependencies and starts the app.
2. Your browser will open to `http://localhost:8501`.
3. Register an account on first use.

If RUN_LOCAL.bat fails, open a terminal in this folder and run:
```
pip install -r requirements.txt
streamlit run app.py
```

### To enable question generation locally

```
pip install anthropic pdfplumber perplexityai
set ANTHROPIC_API_KEY=sk-ant-YOUR_KEY_HERE
set PERPLEXITY_API_KEY=pplx-YOUR_KEY_HERE
streamlit run app.py
```

Then create an admin account (see "Admin Access" below).
You only need the key(s) for the provider(s) you plan to use.

---

## Option 3 — HuggingFace Spaces

1. Create a new Space → select **Docker** as the SDK.
2. Upload all files in this folder.
3. In Space Settings → Variables, add `ANTHROPIC_API_KEY`.

---

## Admin Access (Generate Bank Feature)

The **Generate Bank** tab is protected by the `ADMIN_PASSWORD` environment variable.
Set it once and the ⚙️ **Generate Bank** button will appear in the sidebar for all users.

### Setup (Render)

In your Render dashboard → Environment, add:

| Variable | Value |
|----------|-------|
| `ADMIN_PASSWORD` | any password you choose (e.g., `mysecurepass123`) |

Then redeploy. That's all.

### Setup (Local)

```
set ADMIN_PASSWORD=yourpassword        # Windows
export ADMIN_PASSWORD=yourpassword     # Mac / Linux
streamlit run app.py
```

### How to use Generate Bank

1. Log in to the app.
2. Click **⚙️ Generate Bank** in the sidebar.
3. Enter the admin password when prompted.
4. Upload 1–3 files: lecture PDF, mastery guide HTML, professor supplement.
5. Enter a **unit name** (e.g., `Unit 5 — Cardiovascular`).
6. Choose **HYBRID** mode (recommended) or PROF-FIRST / NCLEX-FIRST.
7. **Choose your LLM provider:**
   - **Direct Anthropic** — calls the Anthropic API directly (requires `ANTHROPIC_API_KEY`)
   - **Perplexity Agent API** — routes through Perplexity's Agent API using an Anthropic model
     (requires `PERPLEXITY_API_KEY`)
   - **Compare** — runs both providers and saves two separate banks for quality comparison
8. Optionally paste **professor emphasis** hints (recurring test themes, formulas, priorities).
9. Click **Generate Bank** — takes 2–4 minutes per provider.
10. Generated banks are saved to persistent storage and load automatically in the Home screen.

### Where generated banks are stored

Banks are saved to the directory set by the `BANKS_DIR` env var:
- **Render**: set `BANKS_DIR=/data/banks` (on the `/data` persistent disk) — banks survive redeploys.
- **Local**: defaults to a `banks/` subfolder next to `app.py` — created automatically.

### Advanced: per-user admin (optional)

If you want some users to have admin access without sharing a password, you can grant the
`is_admin` database flag to specific accounts:

```bash
python -c "from persistence import create_user; create_user('admin','yourpass','Admin',is_admin=True)"
```

For most users, `ADMIN_PASSWORD` is all that's needed.

---
