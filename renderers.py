"""
renderers.py — Question-type rendering.

Fixes vs v4:
  - SATA uses st.checkbox list (not collapsing multiselect)
  - Matrix uses st.radio horizontal per row, properly aligned under headers
  - html.escape() on ALL dynamic content
  - Clear visual separation between stem and answer areas
  - Schema-driven Bowtie counts
"""
import html as _html
import streamlit as st
from config import TYPE_BADGE, LAYER_INFO


def h(s):
    """Escape a dynamic string for safe HTML injection."""
    return _html.escape(str(s) if s is not None else "")


# ── Badges ───────────────────────────────────────────────────────────────────

def type_badge_html(qt):
    cls, label = TYPE_BADGE.get(qt, ("badge-ngn", "NGN"))
    return f'<span class="badge {cls}">{h(label)}</span>'


def layer_badge_html(q):
    lyr = q.get("layer", "")
    sub = q.get("layer_subtype", "")
    info = LAYER_INFO.get(lyr, {})
    out = ""
    if info:
        out = (f'<span class="badge {info.get("cls", "")}">'
               f'{h(info.get("long", lyr))}</span>')
    if sub:
        out += (f'<span class="badge" style="background:#F1F5F9;color:#64748B;'
                f'border:1px solid #CBD5E1;">{h(sub)}</span>')
    return out


def meta_html(q):
    parts = []
    if q.get("nclex_category"):
        parts.append(f'<b>Category:</b> {h(q["nclex_category"])}')
    if q.get("nclex_subcategory"):
        parts.append(f'<b>Sub:</b> {h(q["nclex_subcategory"])}')
    if q.get("concept_bucket"):
        parts.append(f'<b>Concept:</b> {h(q["concept_bucket"])}')
    if q.get("interference_pair"):
        parts.append(f'<b>Interference:</b> {h(q["interference_pair"])}')
    return " &nbsp;·&nbsp; ".join(parts)


# ── Question card top ────────────────────────────────────────────────────────

def render_qcard_top(q, idx, total):
    qt = q["type"]
    scenario = q.get("case_study", "")
    scenario_html = ""
    if scenario:
        scenario_html = (
            f'<div class="scenario-stripe">'
            f'<div class="scenario-label">📋 Clinical Scenario</div>'
            f'{h(scenario)}'
            f'</div>')

    ngn_badge = '<span class="badge badge-ngn">NGN</span>' if q.get("ngn") else ""

    stem_html = (
        f'<div class="qstem">'
        f'<div class="qnum">Question {idx + 1} of {total}</div>'
        f'<div class="badge-row">{type_badge_html(qt)}{ngn_badge}{layer_badge_html(q)}</div>'
        f'<div class="stem-text">{h(q["text"])}</div>'
        f'</div>')

    m = meta_html(q)
    meta_footer = f'<div class="meta-stripe">{m}</div>' if m else ""

    st.markdown(
        f'<div class="qcard">{scenario_html}{stem_html}{meta_footer}</div>',
        unsafe_allow_html=True)


# ── Answer area wrapper ──────────────────────────────────────────────────────

def _answer_area_start():
    """Visual separator between stem and answer controls."""
    st.markdown(
        '<div style="background:#FAFAFA;border:1px solid #E5E7EB;border-radius:10px;'
        'padding:16px 18px;margin-top:8px;">',
        unsafe_allow_html=True)


def _answer_area_end():
    st.markdown('</div>', unsafe_allow_html=True)


# ── MC ───────────────────────────────────────────────────────────────────────

def render_mc(q, qid, locked):
    opts = q["options"]
    keys = sorted(opts.keys())
    cur = st.session_state.answers.get(qid, [])
    cur_val = cur[0] if cur else None

    _answer_area_start()
    if locked:
        for k in keys:
            sel = k == cur_val
            icon = "◉" if sel else "○"
            color = "#01696F" if sel else "#6B7280"
            st.markdown(
                f'<div style="padding:5px 0;color:{color};">'
                f'{icon} <b>{h(k)}.</b> {h(opts[k])}</div>',
                unsafe_allow_html=True)
    else:
        idx_d = keys.index(cur_val) if cur_val in keys else None
        choice = st.radio(
            "", keys, index=idx_d,
            format_func=lambda k: f"{k}.  {opts[k]}",
            key=f"mc_{qid}", label_visibility="collapsed")
        st.session_state.answers[qid] = [choice] if choice else []
    _answer_area_end()


# ── SATA (checkbox list — not collapsing multiselect) ────────────────────────

def render_sata(q, qid, locked):
    opts = q["options"]
    keys = sorted(opts.keys())
    cur = st.session_state.answers.get(qid, [])

    _answer_area_start()
    st.markdown(
        '<div style="color:#065F46;font-size:0.82rem;font-weight:700;'
        'margin-bottom:8px;">Select ALL that apply</div>',
        unsafe_allow_html=True)

    if locked:
        for k in keys:
            icon = "☑" if k in cur else "☐"
            color = "#01696F" if k in cur else "#6B7280"
            st.markdown(
                f'<div style="padding:4px 0;color:{color};">'
                f'{icon} <b>{h(k)}.</b> {h(opts[k])}</div>',
                unsafe_allow_html=True)
    else:
        selected = []
        for k in keys:
            checked = st.checkbox(
                f"{k}.  {opts[k]}",
                value=(k in cur),
                key=f"sata_{qid}_{k}")
            if checked:
                selected.append(k)
        st.session_state.answers[qid] = selected
    _answer_area_end()


# ── BOWTIE ───────────────────────────────────────────────────────────────────

def render_bowtie(q, qid, locked):
    bt = q["bowtie"]
    c_opts = bt.get("condition_options") or bt.get("causes", [])
    a_opts = bt.get("actions_to_take") or bt.get("actions", [])
    p_opts = bt.get("parameters_to_monitor") or bt.get("outcomes", [])
    c_count = bt.get("condition_count", 1)
    a_count = bt.get("action_count", 2)
    p_count = bt.get("param_count", 2)
    cur = st.session_state.answers.get(qid, {})

    _answer_area_start()
    st.markdown(
        f'<div class="type-banner banner-bowtie">Bowtie — Select the '
        f'<strong>condition</strong> (center), '
        f'<strong>{a_count} action{"s" if a_count > 1 else ""}</strong> (left), '
        f'<strong>{p_count} parameter{"s" if p_count > 1 else ""}</strong> (right).</div>',
        unsafe_allow_html=True)

    col_a, col_arr1, col_c, col_arr2, col_p = st.columns([5, 1, 4, 1, 5])

    # Left: Actions
    with col_a:
        st.markdown(
            '<div style="background:#F0F9FF;border:1px solid #BAE6FD;border-radius:8px;padding:10px;">'
            f'<div style="font-weight:700;font-size:0.82rem;color:#0369A1;">Actions to Take</div>'
            f'<div style="font-size:0.75rem;color:#7DD3FC;">Select {a_count}</div></div>',
            unsafe_allow_html=True)
        if locked:
            chosen_a = cur.get("actions", [])
            for opt in a_opts:
                sel = opt in chosen_a
                icon = "☑" if sel else "☐"
                color = "#0369A1" if sel else "#6B7280"
                st.markdown(f'<div style="padding:3px 0;font-size:0.87rem;color:{color};">{icon} {h(opt)}</div>',
                            unsafe_allow_html=True)
        else:
            chosen_a = st.multiselect("", a_opts, default=cur.get("actions", []),
                                      key=f"bt_a_{qid}", label_visibility="collapsed",
                                      max_selections=a_count)
            cur["actions"] = chosen_a
            st.session_state.answers[qid] = cur

    with col_arr1:
        st.markdown('<div style="text-align:center;padding-top:50px;font-size:1.5rem;color:#94A3B8;">→</div>',
                    unsafe_allow_html=True)

    # Center: Condition
    with col_c:
        st.markdown(
            '<div style="background:#FFFBEB;border:2px solid #F59E0B;border-radius:8px;padding:10px;text-align:center;">'
            '<div style="font-weight:700;font-size:0.82rem;color:#92400E;">Condition</div>'
            '<div style="font-size:0.75rem;color:#B45309;">Select 1</div></div>',
            unsafe_allow_html=True)
        if locked:
            chosen_c = cur.get("condition", "")
            for opt in c_opts:
                icon = "◉" if opt == chosen_c else "○"
                color = "#92400E" if opt == chosen_c else "#6B7280"
                st.markdown(f'<div style="padding:3px 0;font-size:0.87rem;color:{color};">{icon} {h(opt)}</div>',
                            unsafe_allow_html=True)
        else:
            idx_d = c_opts.index(cur["condition"]) if cur.get("condition") in c_opts else None
            chosen_c = st.radio("", c_opts, index=idx_d,
                                key=f"bt_c_{qid}", label_visibility="collapsed")
            cur["condition"] = chosen_c
            st.session_state.answers[qid] = cur

    with col_arr2:
        st.markdown('<div style="text-align:center;padding-top:50px;font-size:1.5rem;color:#94A3B8;">→</div>',
                    unsafe_allow_html=True)

    # Right: Parameters
    with col_p:
        st.markdown(
            '<div style="background:#F0FDF4;border:1px solid #BBF7D0;border-radius:8px;padding:10px;">'
            f'<div style="font-weight:700;font-size:0.82rem;color:#166534;">Parameters to Monitor</div>'
            f'<div style="font-size:0.75rem;color:#86EFAC;">Select {p_count}</div></div>',
            unsafe_allow_html=True)
        if locked:
            chosen_p = cur.get("parameters", [])
            for opt in p_opts:
                sel = opt in chosen_p
                icon = "☑" if sel else "☐"
                color = "#166534" if sel else "#6B7280"
                st.markdown(f'<div style="padding:3px 0;font-size:0.87rem;color:{color};">{icon} {h(opt)}</div>',
                            unsafe_allow_html=True)
        else:
            chosen_p = st.multiselect("", p_opts, default=cur.get("parameters", []),
                                      key=f"bt_p_{qid}", label_visibility="collapsed",
                                      max_selections=p_count)
            cur["parameters"] = chosen_p
            st.session_state.answers[qid] = cur
    _answer_area_end()


# ── MATRIX (true aligned grid) ───────────────────────────────────────────────

def render_matrix(q, qid, locked):
    rows = q["matrix"]["rows"]
    columns = q["matrix"]["columns"]
    cur = st.session_state.answers.get(qid, {})
    ncols = len(columns)

    _answer_area_start()
    st.markdown(
        '<div class="type-banner banner-matrix">'
        'Matrix Grid — For each row, select the correct column.</div>',
        unsafe_allow_html=True)

    # Unified HTML table for both locked and interactive states
    # Locked: radio circles rendered as HTML
    # Interactive: header is HTML, then st.columns + st.radio per row below

    # Always render a full HTML header
    hdr_cells = "".join(
        f'<th style="text-align:center;padding:8px 10px;background:#F1F5F9;'
        f'font-weight:700;font-size:0.82rem;color:#374151;'
        f'border:1px solid #CBD5E1;width:{int(60/ncols)}%;">{h(c)}</th>'
        for c in columns)

    if locked:
        # Full HTML table with radio dots
        body = ""
        for row in rows:
            rid, rlabel = row["id"], row["label"]
            chosen = cur.get(rid, "")
            cells = ""
            for cn in columns:
                sel = chosen == cn
                icon = "◉" if sel else "○"
                color = "#01696F" if sel else "#D1D5DB"
                cells += (f'<td style="text-align:center;padding:8px;'
                          f'border:1px solid #E5E7EB;font-size:1.15rem;'
                          f'color:{color};">{icon}</td>')
            body += (f'<tr><td style="padding:8px 12px;border:1px solid #E5E7EB;'
                     f'font-size:0.88rem;color:#1E293B;">{h(rlabel)}</td>{cells}</tr>')

        st.markdown(
            f'<table style="width:100%;border-collapse:collapse;">'
            f'<thead><tr>'
            f'<th style="text-align:left;padding:8px 12px;background:#F1F5F9;'
            f'font-weight:700;font-size:0.82rem;color:#374151;'
            f'border:1px solid #CBD5E1;width:40%;">Assessment Finding</th>'
            f'{hdr_cells}</tr></thead><tbody>{body}</tbody></table>',
            unsafe_allow_html=True)
    else:
        # Interactive grid with column-aligned buttons
        # Column label row using same st.columns widths as data rows
        col_widths = [4] + [max(1, int(6 / ncols))] * ncols
        label_cols = st.columns(col_widths)
        label_cols[0].markdown(
            '<div style="font-weight:700;font-size:0.82rem;color:#374151;'
            'background:#F1F5F9;border:1px solid #CBD5E1;border-radius:6px;'
            'padding:6px 8px;text-align:left;">Assessment Finding</div>',
            unsafe_allow_html=True)
        for ci, cn in enumerate(columns):
            label_cols[ci + 1].markdown(
                f'<div style="font-weight:700;font-size:0.82rem;color:#374151;'
                f'background:#F1F5F9;border:1px solid #CBD5E1;border-radius:6px;'
                f'padding:6px 4px;text-align:center;">{h(cn)}</div>',
                unsafe_allow_html=True)

        # Data rows — buttons under each column header
        for row in rows:
            rid, rlabel = row["id"], row["label"]
            rcols = st.columns(col_widths)
            rcols[0].markdown(
                f'<div style="font-size:0.88rem;color:#1E293B;padding:6px 0;'
                f'border-bottom:1px solid #E5E7EB;">{h(rlabel)}</div>',
                unsafe_allow_html=True)
            for ci, cn in enumerate(columns):
                is_selected = cur.get(rid) == cn
                if rcols[ci + 1].button(
                    "◉" if is_selected else "○",
                    key=f"mat_{qid}_{rid}_{cn}",
                    use_container_width=True,
                    type="primary" if is_selected else "secondary"):
                    cur[rid] = cn
                    st.session_state.answers[qid] = cur
                    st.rerun()

    _answer_area_end()


# ── TREND ────────────────────────────────────────────────────────────────────

def render_trend(q, qid, locked):
    tdata = q["trend"]["data"]
    tpts = q["trend"]["timepoints"]
    items = q["trend"]["items"]
    cur = st.session_state.answers.get(qid, {})
    opts = ["Improving", "Worsening", "No change"]

    _answer_area_start()
    st.markdown(
        '<div class="type-banner banner-trend">'
        'Trend — Review the data, then classify each parameter.</div>',
        unsafe_allow_html=True)

    # Data table
    th = "".join(f"<th>{h(tp)}</th>" for tp in tpts)
    rows_html = ""
    for row in tdata:
        cells = ""
        for i, val in enumerate(row["values"]):
            cls = ' class="last-val"' if i == len(row["values"]) - 1 else ""
            cells += f"<td{cls}>{h(str(val))}</td>"
        rows_html += f"<tr><td class='row-label'>{h(row['label'])}</td>{cells}</tr>"

    st.markdown(
        f'<div style="overflow-x:auto;"><table class="trend-tbl">'
        f'<thead><tr><th class="row-header">Parameter</th>{th}</tr></thead>'
        f'<tbody>{rows_html}</tbody></table></div>',
        unsafe_allow_html=True)

    st.markdown(
        '<div style="font-size:0.82rem;font-weight:700;color:#065F46;'
        'margin-bottom:6px;">For each item, select the trend:</div>',
        unsafe_allow_html=True)

    for item in items:
        iid = item["id"]
        label = item["label"]
        c1, c2 = st.columns([3, 2])
        c1.markdown(
            f'<div style="font-size:0.9rem;font-weight:600;color:#1E293B;'
            f'padding-top:6px;">{h(label)}</div>',
            unsafe_allow_html=True)
        if locked:
            val = cur.get(iid, "—")
            color = ("#059669" if val == "Improving"
                     else "#DC2626" if val == "Worsening" else "#6B7280")
            c2.markdown(
                f'<div style="font-size:0.9rem;font-weight:700;color:{color};'
                f'padding-top:6px;">{h(val)}</div>',
                unsafe_allow_html=True)
        else:
            idx_d = opts.index(cur[iid]) if cur.get(iid) in opts else None
            choice = c2.selectbox("", opts, index=idx_d,
                                  key=f"tr_{qid}_{iid}", label_visibility="collapsed")
            cur[iid] = choice
            st.session_state.answers[qid] = cur
    _answer_area_end()


# ── CLOZE ────────────────────────────────────────────────────────────────────

def render_cloze(q, qid, locked):
    parts = q["cloze"]["sentence_parts"]
    cur = st.session_state.answers.get(qid, {})

    _answer_area_start()
    st.markdown(
        '<div class="type-banner banner-cloze">'
        'Drop-Down — Select the best answer for each blank.</div>',
        unsafe_allow_html=True)

    text_buffer = ""
    for part in parts:
        if isinstance(part, str):
            text_buffer += part
        elif isinstance(part, dict):
            bid = part["blank_id"]
            bopts = part["options"]
            blabel = part.get("label", bid)

            if text_buffer.strip():
                st.markdown(f'<div class="cloze-text">{h(text_buffer)}</div>',
                            unsafe_allow_html=True)
                text_buffer = ""

            if locked:
                val = cur.get(bid, "___")
                st.markdown(
                    f'<div style="margin:4px 0 8px 0;">'
                    f'<span style="font-size:0.78rem;font-weight:700;color:#6B7280;'
                    f'text-transform:uppercase;">{h(blabel)}: </span>'
                    f'<span class="blank-placeholder">{h(val)}</span></div>',
                    unsafe_allow_html=True)
            else:
                idx_d = bopts.index(cur[bid]) if cur.get(bid) in bopts else None
                c1, c2 = st.columns([1, 3])
                c1.markdown(
                    f'<div style="font-size:0.82rem;font-weight:700;color:#374151;'
                    f'padding-top:8px;">{h(blabel)}:</div>',
                    unsafe_allow_html=True)
                choice = c2.selectbox("", bopts, index=idx_d,
                                      key=f"cz_{qid}_{bid}", label_visibility="collapsed")
                cur[bid] = choice
                st.session_state.answers[qid] = cur

    if text_buffer.strip():
        st.markdown(f'<div class="cloze-text">{h(text_buffer)}</div>',
                    unsafe_allow_html=True)
    _answer_area_end()


# ── Answer completeness ──────────────────────────────────────────────────────

def is_answered(q, qid):
    ans = st.session_state.answers.get(qid)
    qt = q["type"]
    if qt in ("MC", "SATA"):
        return bool(ans)
    if qt == "BOWTIE":
        bt = q["bowtie"]
        a_count = bt.get("action_count", 2)
        p_count = bt.get("param_count", 2)
        return (ans
                and bool(ans.get("condition"))
                and len(ans.get("actions", [])) == a_count
                and len(ans.get("parameters", [])) == p_count)
    if qt == "MATRIX":
        return ans and len(ans) >= len(q["matrix"]["rows"])
    if qt == "TREND":
        return ans and len(ans) >= len(q["trend"]["items"])
    if qt == "CLOZE":
        blanks = [p for p in q["cloze"]["sentence_parts"] if isinstance(p, dict)]
        return ans and len(ans) >= len(blanks)
    return False
