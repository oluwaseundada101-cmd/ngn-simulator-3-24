"""
generate_bank.py — Framework-driven question bank generator (v5.1).

Supports two LLM providers (configurable per run):
  1. Direct Anthropic API  — uses the `anthropic` SDK
  2. Perplexity Agent API  — calls POST /v1/agent with an Anthropic model
     (e.g. anthropic/claude-sonnet-4-5) via the `perplexityai` SDK

A "compare" mode runs both providers on the same prompts and returns
both banks so you can evaluate output quality side by side.

Pipeline (mirrors Master Framework):
  Phase 1 — Extract text from uploaded PDFs/HTML files
  Phase 2 — Blueprint: concept buckets, Tier 1/2 facts, cues, categories
  Phase 3 — Interference Map: confusion-pair catalog for Layer D
  Phase 4 — Layer-by-layer generation (A → A-Applied → B → C → D → NGN)
  Phase 5 — Schema validation + auto-repair
  Phase 6 — Return validated bank dict (app.py saves as bank-{slug}.json)

Env vars:
  ANTHROPIC_API_KEY   — for direct Anthropic provider
  PERPLEXITY_API_KEY  — for Perplexity Agent provider
"""

import json, os, re, textwrap, time, requests
from pathlib import Path
from typing import Optional, Callable

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ── Provider constants ────────────────────────────────────────────────────────

PROVIDER_ANTHROPIC  = "anthropic"
PROVIDER_PERPLEXITY = "perplexity"
PROVIDER_COMPARE    = "compare"

ANTHROPIC_MODELS = [
    "claude-sonnet-4-5-20250514",
    "claude-3-5-sonnet-20241022",
    "claude-3-opus-20240229",
    "claude-3-haiku-20240307",
]

PERPLEXITY_MODELS = [
    "anthropic/claude-sonnet-4-5",
    "anthropic/claude-3-5-sonnet",
    "anthropic/claude-3-opus",
]

# ── Optional deps ─────────────────────────────────────────────────────────────
# Placeholders are always defined so tests can patch them regardless of
# whether the SDKs are installed in the test environment.

_anthropic_mod     = None   # replaced below if anthropic is installed
_PerplexityClient  = None   # replaced below if perplexityai is installed

try:
    import anthropic as _anthropic_mod
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False

try:
    import pdfplumber
    HAS_PDFPLUMBER = True
except ImportError:
    HAS_PDFPLUMBER = False

try:
    # The package installs as "perplexityai" on PyPI but the module is named "perplexity"
    from perplexity import Perplexity as _PerplexityClient
    HAS_PERPLEXITY_SDK = True
except ImportError:
    HAS_PERPLEXITY_SDK = False


def deps_ok(provider: str = PROVIDER_ANTHROPIC) -> tuple[bool, str]:
    """Check that required packages are installed for the chosen provider."""
    missing = []
    if not HAS_PDFPLUMBER:
        missing.append("pdfplumber  (pip install pdfplumber)")
    if provider in (PROVIDER_ANTHROPIC, PROVIDER_COMPARE):
        if not HAS_ANTHROPIC:
            missing.append("anthropic  (pip install anthropic)")
    if provider in (PROVIDER_PERPLEXITY, PROVIDER_COMPARE):
        if not HAS_PERPLEXITY_SDK:
            missing.append("perplexityai  (pip install perplexityai)")
    if missing:
        return False, "Missing packages:\n• " + "\n• ".join(missing)
    return True, ""


def api_key_ok(provider: str = PROVIDER_ANTHROPIC) -> tuple[bool, str]:
    """Check that the required API key(s) are set."""
    missing = []
    if provider in (PROVIDER_ANTHROPIC, PROVIDER_COMPARE):
        if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
            missing.append("ANTHROPIC_API_KEY")
    if provider in (PROVIDER_PERPLEXITY, PROVIDER_COMPARE):
        if not os.environ.get("PERPLEXITY_API_KEY", "").strip():
            missing.append("PERPLEXITY_API_KEY")
    if missing:
        return False, f"Missing API key(s): {', '.join(missing)}"
    return True, ""


# ── LLM call wrappers ────────────────────────────────────────────────────────

def _call_anthropic(prompt: str, model: str = "claude-sonnet-4-5-20250514",
                    max_tokens: int = 4096) -> str:
    """Direct Anthropic API call via the anthropic SDK."""
    client = _anthropic_mod.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    msg = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
    )
    return msg.content[0].text


def _call_perplexity(prompt: str, model: str = "anthropic/claude-sonnet-4-5",
                     max_tokens: int = 4096) -> str:
    """
    Perplexity Agent API call.

    Tries the perplexityai SDK first (Perplexity().agent(...)).
    Falls back to raw HTTP POST /v1/agent if the SDK doesn't expose
    an agent method (version variance).
    """
    api_key = os.environ["PERPLEXITY_API_KEY"]

    # ── Try SDK path ──
    client = _PerplexityClient(api_key=api_key)

    # Correct SDK call: responses.create(input=str, model=str, max_output_tokens=int)
    response = client.responses.create(
        input=prompt,
        model=model,
        max_output_tokens=max_tokens,
    )

    # Primary path: output_text is a convenience property on ResponseCreateResponse
    text = response.output_text
    if text:
        return text

    # Fallback: walk output[].content[] manually (defensive)
    for block in response.output:
        if hasattr(block, "content"):
            for item in block.content:
                t = getattr(item, "text", None)
                if t:
                    return t

    raise ValueError(
        f"Perplexity response had no text. status={response.status!r} "
        f"output_count={len(response.output)}"
    )


def _call_llm(prompt: str, provider: str, model: str,
              max_tokens: int = 4096) -> str:
    """Unified LLM call — routes to the correct provider."""
    if provider == PROVIDER_ANTHROPIC:
        return _call_anthropic(prompt, model=model, max_tokens=max_tokens)
    elif provider == PROVIDER_PERPLEXITY:
        return _call_perplexity(prompt, model=model, max_tokens=max_tokens)
    else:
        raise ValueError(f"Unknown provider: {provider}")


# ── Text extraction ───────────────────────────────────────────────────────────

def extract_from_bytes(filename: str, data: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        if not HAS_PDFPLUMBER:
            return data.decode("utf-8", errors="replace")
        import io
        pages = []
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for pg in pdf.pages:
                t = pg.extract_text()
                if t:
                    pages.append(t)
        return "\n\n".join(pages)
    if suffix in (".html", ".htm"):
        raw = data.decode("utf-8", errors="replace")
        raw = re.sub(r"<script[^>]*>.*?</script>", "", raw, flags=re.DOTALL)
        raw = re.sub(r"<style[^>]*>.*?</style>", "", raw, flags=re.DOTALL)
        raw = re.sub(r"<[^>]+>", " ", raw)
        return re.sub(r"  +", " ", raw).strip()
    return data.decode("utf-8", errors="replace")


def truncate(text: str, max_chars: int = 14_000) -> str:
    return text if len(text) <= max_chars else text[:max_chars] + "\n\n[...truncated...]"


# ── Prompts ───────────────────────────────────────────────────────────────────

SCHEMA_SUMMARY = textwrap.dedent("""
QUESTION JSON SCHEMA (required fields for each type):

ALL types need: id, type, layer, layer_subtype, ngn (bool), nclex_category,
nclex_subcategory, concept_bucket, text, correct_answers, rationale, source_reference

MC:   options {A,B,C,D}, correct_answers ["B"], option_rationales {A,B,C,D}
SATA: options {A,B,C,D,E}, correct_answers ["A","C"], option_rationales {A,B,C,D,E}
BOWTIE: case_study (required), bowtie{condition_options[], condition_count:1,
        actions_to_take[], action_count:2, parameters_to_monitor[], param_count:2},
        correct_answers{condition:"", actions:[], parameters:[]},
        bowtie_rationales{condition:"", actions:"", parameters:""}
MATRIX: case_study, matrix{columns:[], rows:[{id:"r1",label:"..."}]},
        correct_answers{r1:"ColName"}, cell_rationales{r1:"..."}
TREND:  case_study, trend{timepoints:[], data:[{label,values:[]}], items:[{id,label}]},
        correct_answers{item_id: "Improving"|"Worsening"|"No change"}
CLOZE:  cloze{sentence_parts:["text", {blank_id,label,options:[]}, "text", ...]},
        correct_answers{b1:"option"}

Layer D items MUST have: interference_pair (string naming the confusable pair)
NGN items (BOWTIE/MATRIX/TREND/CLOZE) MUST have: ngn: true
""").strip()


def _blueprint_prompt(source_text, unit_name, mode):
    return textwrap.dedent(f"""
    You are an expert NCLEX NGN question architect following the Master Framework.

    TASK: Analyze the source material and produce a Blueprint JSON.

    SOURCE MATERIAL ({unit_name}, mode: {mode}):
    {source_text}

    Return ONLY valid JSON:
    {{
      "unit": "{unit_name}",
      "mode": "{mode}",
      "concept_buckets": [
        {{
          "name": "short bucket name",
          "tier1_facts": ["critical testable facts"],
          "tier2_facts": ["mechanism / deeper understanding facts"],
          "clinical_cues": ["key assessment findings"],
          "nclex_category": "Physiological Adaptation",
          "nclex_subcategory": "Illness Management",
          "confusion_pairs": ["fact1 vs fact2"]
        }}
      ]
    }}

    Include 4–8 concept buckets. Output ONLY JSON. No markdown. No explanation.
    """).strip()


def _interference_prompt(blueprint):
    buckets_summary = json.dumps(
        [{"name": b["name"], "confusion_pairs": b.get("confusion_pairs", [])}
         for b in blueprint.get("concept_buckets", [])], indent=2)
    return textwrap.dedent(f"""
    You are an expert NCLEX NGN question architect.

    TASK: Build an Interference Map from the Blueprint below.

    BLUEPRINT CONFUSION PAIRS:
    {buckets_summary}

    Return ONLY valid JSON:
    {{
      "interference_pairs": [
        {{
          "pair_name": "Short label",
          "item_a": "Fact A",
          "item_b": "Fact B",
          "distinguishing_key": "The ONE differentiator",
          "category": "drug | diagnosis | formula | teaching | priority"
        }}
      ]
    }}

    Include 3–8 pairs. Output ONLY JSON. No markdown.
    """).strip()


def _layer_prompt(layer, concept_buckets, interference_pairs,
                  source_text, unit_name, mode, prof_patterns=None):
    layer_instructions = {
        "A": "LAYER A — Pure Recall. 2 MC per major bucket, 1 per formula. Isolated facts only.",
        "A-Applied": "LAYER A-Applied — Facts in Disguise. Same facts as A embedded in a brief scenario. MC only.",
        "B": "LAYER B — Mechanism / Physiology. Why questions: drug mechanisms, patho cascades. MC. 1–2 per bucket.",
        "C": (f"LAYER C — Clinical Judgment (LARGEST — aim for 40–50% of total). "
              f"Priority-action MC, SATA for multi-select. "
              f"{'Professor emphasis: ' + prof_patterns if prof_patterns else ''}"),
        "D": "LAYER D — Confusable Pairs. 1 MC per interference pair. MUST include interference_pair field.",
        "NGN": ("LAYER NGN — One each: BOWTIE (1 condition, 2 actions, 2 parameters), "
                "MATRIX (4–6 rows, 2 columns), TREND (3–4 timepoints), CLOZE (2–3 blanks)."),
    }

    pairs_json = json.dumps(
        [{"pair_name": p["pair_name"], "item_a": p["item_a"],
          "item_b": p["item_b"], "distinguishing_key": p["distinguishing_key"]}
         for p in interference_pairs], indent=2) if interference_pairs else "None"

    buckets_json = json.dumps(
        [{"name": b["name"], "tier1_facts": b["tier1_facts"],
          "tier2_facts": b.get("tier2_facts", []),
          "clinical_cues": b.get("clinical_cues", []),
          "nclex_category": b.get("nclex_category", ""),
          "nclex_subcategory": b.get("nclex_subcategory", "")}
         for b in concept_buckets], indent=2)

    return textwrap.dedent(f"""
    You are an expert NCLEX NGN question writer following the Master Framework.
    Unit: {unit_name} | Mode: {mode} | Layer: {layer}

    {layer_instructions.get(layer, "")}

    CONCEPT BUCKETS:
    {buckets_json}

    INTERFERENCE PAIRS (Layer D):
    {pairs_json}

    SOURCE MATERIAL EXCERPT:
    {truncate(source_text, 8000)}

    {SCHEMA_SUMMARY}

    Return ONLY a valid JSON array of question objects for Layer {layer}.
    Every question must have ALL required fields. No markdown. No explanation.
    """).strip()


# ── JSON parsing ──────────────────────────────────────────────────────────────

def _parse_json_safely(raw: str) -> Optional[dict | list]:
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        for ch in ('{', '['):
            idx = raw.find(ch)
            if idx != -1:
                try:
                    return json.loads(raw[idx:])
                except Exception:
                    pass
        return None


# ── Schema validation ─────────────────────────────────────────────────────────

VALID_TYPES  = {"MC", "SATA", "BOWTIE", "MATRIX", "TREND", "CLOZE"}
VALID_LAYERS = {"A", "A-Applied", "B", "C", "D", "NGN"}
TREND_OPTIONS = {"Improving", "Worsening", "No change"}
_q_counter = [0]


def _next_id(unit_name: str) -> str:
    _q_counter[0] += 1
    slug = re.sub(r"[^a-z0-9]", "-", unit_name.lower())[:12]
    return f"{slug}-gen-{_q_counter[0]:03d}"


def validate_and_repair(questions: list, unit_name: str) -> tuple[list, list[str]]:
    warnings = []
    repaired = []
    for i, q in enumerate(questions):
        if not isinstance(q, dict):
            warnings.append(f"Item {i} is not a dict — skipped")
            continue
        qt = q.get("type", "")
        if qt not in VALID_TYPES:
            warnings.append(f"Q{i+1}: unknown type '{qt}' — skipped")
            continue
        lyr = q.get("layer", "")
        if lyr not in VALID_LAYERS:
            warnings.append(f"Q{i+1}: unknown layer '{lyr}' — defaulted to C")
            q["layer"] = "C"
        if qt in ("BOWTIE", "MATRIX", "TREND", "CLOZE"):
            q["ngn"] = True
        elif "ngn" not in q:
            q["ngn"] = False
        if not q.get("id"):
            q["id"] = _next_id(unit_name)
        for field in ("text", "rationale", "source_reference",
                      "nclex_category", "nclex_subcategory", "concept_bucket",
                      "layer_subtype"):
            q.setdefault(field, "")
        if qt == "BOWTIE":
            bt = q.get("bowtie", {})
            if not isinstance(bt, dict):
                warnings.append(f"Q{i+1} BOWTIE: missing bowtie block — skipped")
                continue
            bt["condition_count"] = 1  # always 1 — immutable framework rule
            bt["action_count"]    = 2  # always 2 — immutable framework rule
            bt["param_count"]     = 2  # always 2 — immutable framework rule
            q["bowtie"] = bt
            ca = q.get("correct_answers", {})
            if not isinstance(ca, dict):
                q["correct_answers"] = {"condition": "", "actions": [], "parameters": []}
            else:
                ca.setdefault("condition", "")
                ca.setdefault("actions", [])
                ca.setdefault("parameters", [])
        if qt == "TREND":
            ca = q.get("correct_answers", {})
            if isinstance(ca, dict):
                for k, v in list(ca.items()):
                    if v not in TREND_OPTIONS:
                        warnings.append(f"Q{i+1} TREND: '{v}' invalid — set to 'No change'")
                        ca[k] = "No change"
        if qt == "MATRIX":
            for j, row in enumerate(q.get("matrix", {}).get("rows", [])):
                if not row.get("id"):
                    row["id"] = f"r{j+1}"
                if not row.get("label"):
                    row["label"] = f"Finding {j+1}"
        repaired.append(q)
    return repaired, warnings


# ── Single-provider pipeline ──────────────────────────────────────────────────

def _run_single(file_data, unit_name, mode, prof_patterns, model, provider,
                progress_callback=None):
    """Run the full pipeline with one provider. Returns (bank_dict, warnings)."""
    def _p(step, total, msg):
        if progress_callback:
            progress_callback(step, total, f"[{provider}] {msg}")

    warnings = []
    total = 10

    # Phase 1: Extract
    _p(0, total, "Extracting text…")
    texts = [f"=== {fn} ===\n{extract_from_bytes(fn, d)}" for fn, d in file_data]
    source = truncate("\n\n".join(texts), 14_000)

    # Phase 2: Blueprint
    _p(1, total, "Building Blueprint…")
    try:
        raw = _call_llm(_blueprint_prompt(source, unit_name, mode),
                        provider=provider, model=model)
        blueprint = _parse_json_safely(raw)
        if not blueprint or "concept_buckets" not in blueprint:
            return None, [f"Blueprint parse failed: {raw[:500]}"]
    except Exception as e:
        return None, [f"Blueprint API call failed: {e}"]

    buckets = blueprint.get("concept_buckets", [])
    _p(2, total, f"Blueprint done — {len(buckets)} buckets")

    # Phase 3: Interference Map
    _p(3, total, "Building Interference Map…")
    try:
        raw = _call_llm(_interference_prompt(blueprint),
                        provider=provider, model=model, max_tokens=2048)
        imap = _parse_json_safely(raw)
        pairs = imap.get("interference_pairs", []) if imap else []
    except Exception as e:
        warnings.append(f"Interference Map failed: {e}")
        pairs = []
    _p(4, total, f"Map done — {len(pairs)} pairs")

    # Phase 4: Layer generation
    all_qs = []
    for si, layer in enumerate(["A", "A-Applied", "B", "C", "D", "NGN"], start=5):
        _p(si, total, f"Generating Layer {layer}…")
        try:
            prompt = _layer_prompt(layer, buckets, pairs, source,
                                   unit_name, mode, prof_patterns)
            raw = _call_llm(prompt, provider=provider, model=model, max_tokens=4096)
            qs = _parse_json_safely(raw)
            if isinstance(qs, list):
                all_qs.extend(qs)
            elif isinstance(qs, dict) and "questions" in qs:
                all_qs.extend(qs["questions"])
            else:
                warnings.append(f"Layer {layer}: unexpected format — skipped")
            time.sleep(0.5)
        except Exception as e:
            warnings.append(f"Layer {layer} generation failed: {e}")

    # Phase 5: Validate
    _p(9, total, f"Validating {len(all_qs)} questions…")
    _q_counter[0] = 0
    validated, vw = validate_and_repair(all_qs, unit_name)
    warnings.extend(vw)

    if not validated:
        return None, warnings + ["No valid questions produced."]

    # Phase 6: Assemble
    bid = re.sub(r"[^a-z0-9]+", "-", unit_name.lower()).strip("-")
    bank = {
        "id": f"{bid}-{provider}",
        "title": f"{unit_name} ({provider})",
        "description": f"Generated via {provider} — {mode} mode — {len(validated)} questions",
        "version": "5.1",
        "questions": validated,
    }
    _p(10, total, f"Done — {len(validated)} questions")
    return bank, warnings


# ── Public API ────────────────────────────────────────────────────────────────

def run_pipeline(
    file_data: list[tuple[str, bytes]],
    unit_name: str,
    mode: str,
    prof_patterns: Optional[str],
    model: str,
    provider: str = PROVIDER_ANTHROPIC,
    progress_callback: Optional[Callable] = None,
) -> tuple[Optional[dict], list[str]]:
    """
    Run the generation pipeline with one provider.
    Returns (bank_dict, warnings_list).
    """
    return _run_single(file_data, unit_name, mode, prof_patterns,
                       model, provider, progress_callback)


def run_compare(
    file_data: list[tuple[str, bytes]],
    unit_name: str,
    mode: str,
    prof_patterns: Optional[str],
    anthropic_model: str,
    perplexity_model: str,
    progress_callback: Optional[Callable] = None,
) -> tuple[Optional[dict], Optional[dict], list[str]]:
    """
    Run the pipeline with BOTH providers on the same source materials.
    Returns (anthropic_bank, perplexity_bank, combined_warnings).
    """
    all_warnings = []

    def _p_a(step, total, msg):
        if progress_callback:
            progress_callback(step, total * 2, f"[Anthropic] {msg}")

    def _p_p(step, total, msg):
        if progress_callback:
            progress_callback(total + step, total * 2, f"[Perplexity] {msg}")

    bank_a, w_a = _run_single(file_data, unit_name, mode, prof_patterns,
                               anthropic_model, PROVIDER_ANTHROPIC, _p_a)
    all_warnings.extend(w_a)

    bank_p, w_p = _run_single(file_data, unit_name, mode, prof_patterns,
                               perplexity_model, PROVIDER_PERPLEXITY, _p_p)
    all_warnings.extend(w_p)

    return bank_a, bank_p, all_warnings
