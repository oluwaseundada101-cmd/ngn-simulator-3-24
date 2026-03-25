"""
config.py — Layer definitions, badge maps, stop rules, mode labels.
No Streamlit imports — pure data.
"""

APP_VERSION = "5.1"

LAYER_INFO = {
    "A":         {"label": "Layer A",         "long": "Layer A — Recall Anchors",            "cls": "badge-layer-a"},
    "A-Applied": {"label": "Layer A-Applied", "long": "Layer A-Applied — Facts in Disguise", "cls": "badge-layer-aa"},
    "B":         {"label": "Layer B",         "long": "Layer B — Mechanism / Physiology",    "cls": "badge-layer-b"},
    "C":         {"label": "Layer C",         "long": "Layer C — Clinical Judgment",         "cls": "badge-layer-c"},
    "D":         {"label": "Layer D",         "long": "Layer D — Confusable Pairs",          "cls": "badge-layer-d"},
    "NGN":       {"label": "NGN",             "long": "NGN — Next Generation Formats",       "cls": "badge-layer-ngn"},
}

LAYER_ORDER = ["A", "A-Applied", "B", "C", "D", "NGN"]

# Framework Phase 8 stop-rule thresholds
LAYER_STOP_RULES = {
    "A":         95,
    "A-Applied": 90,
    "B":         68,
    "C":         90,
    "D":         85,
    "NGN":       68,
}

# Framework Phase 6 study schedule
STUDY_SCHEDULE = [
    ("Day 1",    "A",         "Drill raw recall facts until instant retrieval"),
    ("Day 2",    "A-Applied", "Same facts in clinical disguise — can you recognize them?"),
    ("Day 3",    "B",         "Understand the why behind every rule"),
    ("Days 4–5", "C",         "Clinical judgment — biggest section, needs the most reps"),
    ("Day 6",    "D",         "Confusable pairs — kill your most dangerous mix-ups"),
    ("Days 7–8", "NGN",       "All NGN formats: Bowtie, Matrix, Trend, Cloze"),
    ("Exam Eve", "All",       "Full mixed timed simulation — all layers"),
]

TYPE_BADGE = {
    "MC":     ("badge-mc",     "Multiple Choice"),
    "SATA":   ("badge-sata",   "Select All That Apply"),
    "BOWTIE": ("badge-bowtie", "Bowtie"),
    "MATRIX": ("badge-matrix", "Matrix Grid"),
    "TREND":  ("badge-trend",  "Trend"),
    "CLOZE":  ("badge-cloze",  "Drop-Down / Cloze"),
}

MODES = ["HYBRID", "PROF-FIRST", "NCLEX-FIRST"]
MODE_LABELS = {
    "HYBRID":     "HYBRID — Prof + NCLEX",
    "PROF-FIRST": "PROF-FIRST — Ace the course exam",
    "NCLEX-FIRST":"NCLEX-FIRST — National exam prep",
}

PASSING_PCT = 68

MISS_TYPE_LABELS = {
    "Fact gap":              "You don't yet know this fact — return to Layer A drills.",
    "Translation failure":   "You know the fact but missed it in disguised form — redo Layer A-Applied.",
    "Distractor trap":       "You chose a plausible-sounding wrong answer — read the rationale carefully.",
    "Wrong priority schema": "You picked a correct action but the wrong PRIORITY — review priority frameworks.",
    "Stem misread":          "Re-read the question stem — the answer changes based on what is actually being asked.",
    "Answer-change error":   "Your first instinct was likely correct — avoid second-guessing.",
}
