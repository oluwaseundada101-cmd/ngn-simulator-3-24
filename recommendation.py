"""
recommendation.py — Framework-faithful next-step engine (v5.1).

Uses BOTH the current session AND long-term framework state:
  - stop-rule logic per layer
  - mastery summary (is_mastered, checkpoints_passed)
  - framework_progress (current_day, cleared_layers, remediation_queue)
  - repeated interference pairs across all sessions
  - cumulative weak concepts
  - anchor repair when base layers are weak
"""
from config import LAYER_ORDER, LAYER_STOP_RULES


def generate_recommendation(user_id, bank_id, session_layer, session_pct,
                            layer_stats, missed_pairs, missed_concepts,
                            mastery_summary, weak_concepts_all,
                            framework_progress=None):
    """
    Returns list of {priority, action, detail, layer}.
    priority: 1=do now, 2=do soon, 3=consider
    """
    recs = []
    fp = framework_progress or {}

    # ── 1. Framework remediation queue (highest priority) ──
    rem_queue = fp.get("remediation_queue", [])
    if rem_queue:
        recs.append({
            "priority": 1,
            "action": "Complete remediation before advancing",
            "detail": f"Outstanding remediation: {', '.join(rem_queue[:3])}. "
                      f"Clear these weak areas before moving to the next layer.",
            "layer": None,
        })

    # ── 2. Current session stop-rule check ──
    if session_layer and session_layer != "All Layers":
        threshold = LAYER_STOP_RULES.get(session_layer, 68)
        m = mastery_summary.get(session_layer, {})

        if session_pct >= threshold:
            if m.get("is_mastered"):
                next_lyr = _next_layer(session_layer)
                if next_lyr:
                    recs.append({
                        "priority": 1,
                        "action": f"Advance to {next_lyr}",
                        "detail": (f"{session_layer} is mastered. "
                                   f"Move to {next_lyr} per the framework schedule."),
                        "layer": next_lyr,
                    })
                else:
                    recs.append({
                        "priority": 1,
                        "action": "All layers cleared — run a full timed simulation",
                        "detail": "You've met every stop rule. Final readiness check.",
                        "layer": "All",
                    })
            elif session_layer == "A":
                need = 3 - m.get("checkpoints_passed", 0)
                recs.append({
                    "priority": 1,
                    "action": f"Layer A: {need} more passing session{'s' if need != 1 else ''} needed",
                    "detail": (f"You scored {session_pct:.0f}% (pass), but Layer A requires "
                               f"3 passing sessions total. Complete {need} more."),
                    "layer": "A",
                })
            else:
                recs.append({
                    "priority": 1,
                    "action": f"Advance to {_next_layer(session_layer) or 'next layer'}",
                    "detail": f"You scored {session_pct:.0f}% on {session_layer} (stop rule: {threshold}%).",
                    "layer": _next_layer(session_layer),
                })
        else:
            recs.append({
                "priority": 1,
                "action": f"Retake {session_layer}",
                "detail": (f"You scored {session_pct:.0f}% but need {threshold}%. "
                           f"Focus on missed concepts before retaking."),
                "layer": session_layer,
            })

    # ── 3. Anchor repair (long-term check) ──
    if session_layer in ("C", "D", "All Layers", None):
        for base in ("A", "A-Applied"):
            m = mastery_summary.get(base, {})
            if m and not m.get("is_mastered"):
                thr = LAYER_STOP_RULES.get(base, 90)
                recs.append({
                    "priority": 1,
                    "action": f"Anchor repair — return to {base}",
                    "detail": (f"Your {base} is not yet mastered "
                               f"(last: {m['last_pct']:.0f}%, need {thr}%). "
                               f"Weak anchors cause errors in higher layers."),
                    "layer": base,
                })

    # ── 4. Repeated interference pairs (long-term, not just this session) ──
    if missed_pairs:
        recs.append({
            "priority": 2,
            "action": "Drill missed interference pairs (Layer D)",
            "detail": f"Missed this session: {', '.join(list(set(missed_pairs))[:3])}.",
            "layer": "D",
        })

    # Cross-session repeated pairs from weak_concepts_all
    repeated_concepts = [w["concept_bucket"] for w in weak_concepts_all if w["miss_count"] >= 3]
    if repeated_concepts:
        recs.append({
            "priority": 2,
            "action": "Persistent weak concepts (missed 3+ times across sessions)",
            "detail": f"These keep recurring: {', '.join(repeated_concepts[:3])}. "
                      f"Return to Layer A/B for these specific concepts.",
            "layer": None,
        })

    # ── 5. Mixed-session layer breakdown ──
    if session_layer == "All Layers" and layer_stats:
        weak_layers = []
        for lyr in LAYER_ORDER:
            stats = layer_stats.get(lyr)
            if not stats:
                continue
            e, m = stats
            if m == 0:
                continue
            pct = e / m * 100
            thr = LAYER_STOP_RULES.get(lyr, 68)
            if pct < thr:
                weak_layers.append((lyr, pct, thr))
        if weak_layers:
            for lyr, pct, thr in weak_layers:
                recs.append({
                    "priority": 2,
                    "action": f"Focus session on {lyr}",
                    "detail": f"Mixed-test {lyr} score: {pct:.0f}% (need {thr}%).",
                    "layer": lyr,
                })

    # ── 6. Framework day guidance ──
    current_day = fp.get("current_day", 1)
    rec_next = fp.get("recommended_next", "")
    if rec_next:
        recs.append({
            "priority": 3,
            "action": f"Framework Day {current_day}: {rec_next}",
            "detail": "This is your next scheduled task per the 8-day framework.",
            "layer": None,
        })

    # ── 7. Overall readiness ──
    all_mastered = all(mastery_summary.get(l, {}).get("is_mastered") for l in LAYER_ORDER)
    if all_mastered and not rem_queue:
        recs.append({
            "priority": 3,
            "action": "Exam-ready — run a final full timed simulation",
            "detail": "All stop rules met, no remediation outstanding.",
            "layer": "All",
        })

    if not recs:
        recs.append({
            "priority": 3,
            "action": "Continue practicing",
            "detail": "Review rationales and try another session.",
            "layer": None,
        })

    recs.sort(key=lambda r: r["priority"])
    return recs


def _next_layer(current):
    if current not in LAYER_ORDER:
        return None
    idx = LAYER_ORDER.index(current)
    return LAYER_ORDER[idx + 1] if idx < len(LAYER_ORDER) - 1 else None
