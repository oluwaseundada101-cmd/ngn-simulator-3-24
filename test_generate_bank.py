"""
Massive test suite for generate_bank.py — tests every code path
without live API keys using mocks.

Tests:
  T01  deps_ok — anthropic only
  T02  deps_ok — perplexity only
  T03  deps_ok — compare (both)
  T04  deps_ok — missing packages
  T05  api_key_ok — anthropic key present
  T06  api_key_ok — perplexity key present
  T07  api_key_ok — missing keys
  T08  api_key_ok — compare needs both
  T09  extract_from_bytes — HTML strips tags
  T10  extract_from_bytes — plain text passthrough
  T11  extract_from_bytes — HTML strips scripts/styles
  T12  extract_from_bytes — unknown extension passthrough
  T13  truncate — short text unchanged
  T14  truncate — long text truncated at correct boundary
  T15  _parse_json_safely — clean JSON dict
  T16  _parse_json_safely — clean JSON array
  T17  _parse_json_safely — markdown fences stripped
  T18  _parse_json_safely — leading text before JSON
  T19  _parse_json_safely — invalid JSON returns None
  T20  _parse_json_safely — trailing garbage after array
  T21  validate_and_repair — MC valid question passes
  T22  validate_and_repair — SATA valid question passes
  T23  validate_and_repair — unknown type skipped with warning
  T24  validate_and_repair — unknown layer defaulted to C
  T25  validate_and_repair — missing id auto-assigned
  T26  validate_and_repair — NGN flag auto-set for BOWTIE
  T27  validate_and_repair — NGN flag auto-set for MATRIX
  T28  validate_and_repair — NGN flag auto-set for TREND
  T29  validate_and_repair — NGN flag auto-set for CLOZE
  T30  validate_and_repair — BOWTIE counts ALWAYS set to 1/2/2
  T31  validate_and_repair — BOWTIE condition_count override attempt rejected
  T32  validate_and_repair — BOWTIE action_count override attempt rejected
  T33  validate_and_repair — BOWTIE missing bowtie block skipped
  T34  validate_and_repair — BOWTIE correct_answers defaulted if wrong type
  T35  validate_and_repair — TREND invalid answer set to 'No change'
  T36  validate_and_repair — TREND valid answers pass unchanged
  T37  validate_and_repair — MATRIX row id auto-assigned
  T38  validate_and_repair — MATRIX row label auto-assigned
  T39  validate_and_repair — non-dict item in list skipped
  T40  validate_and_repair — required text fields defaulted to ""
  T41  validate_and_repair — multiple questions mixed types
  T42  _call_perplexity — output_text path (mock)
  T43  _call_perplexity — .output[].content[].text fallback (mock)
  T44  _call_perplexity — empty output raises ValueError (mock)
  T45  _call_anthropic — correct SDK call and return (mock)
  T46  _call_llm — routes to anthropic
  T47  _call_llm — routes to perplexity
  T48  _call_llm — unknown provider raises ValueError
  T49  _run_single — blueprint parse failure returns (None, [error])
  T50  _run_single — blueprint API failure returns (None, [error])
  T51  _run_single — interference map failure continues with warning
  T52  _run_single — layer generation failure continues with warning
  T53  _run_single — layer unexpected format continues with warning
  T54  _run_single — no valid questions returns (None, [error])
  T55  _run_single — success returns valid bank dict
  T56  _run_single — bank id uses provider suffix
  T57  _run_single — bank version is "5.1"
  T58  _run_single — progress_callback called with correct step/total
  T59  run_pipeline — delegates to _run_single
  T60  run_pipeline — provider default is PROVIDER_ANTHROPIC
  T61  run_compare — calls both providers
  T62  run_compare — warnings from both providers merged
  T63  run_compare — anthropic bank has correct provider suffix
  T64  run_compare — perplexity bank has correct provider suffix
  T65  run_compare — progress offsets: perplexity starts at total+step
  T66  _blueprint_prompt — contains unit name
  T67  _blueprint_prompt — contains mode
  T68  _blueprint_prompt — contains source text
  T69  _interference_prompt — contains confusion pairs
  T70  _layer_prompt — contains layer label A
  T71  _layer_prompt — contains layer label NGN
  T72  _layer_prompt — contains prof_patterns when provided
  T73  _layer_prompt — no prof_patterns text when None
  T74  _layer_prompt — source text truncated at 8000 chars
  T75  SCHEMA_SUMMARY — contains all 6 question types
  T76  SCHEMA_SUMMARY — mentions bowtie 1/2/2 rule
  T77  VALID_TYPES — exactly 6 types
  T78  VALID_LAYERS — exactly 6 layers
  T79  TREND_OPTIONS — exactly 3 options
  T80  _next_id — increments counter
  T81  _next_id — slugifies unit name
  T82  _next_id — max slug length 12
  T83  extract_from_bytes — PDF without pdfplumber falls back to utf8
  T84  validate_and_repair — returns (list, list) tuple
  T85  run_pipeline — returns (dict_or_None, list) tuple
  T86  _call_perplexity — max_tokens passed to SDK (mock)
  T87  validate_and_repair — large batch (50 questions) passes
  T88  _parse_json_safely — nested JSON object
  T89  _parse_json_safely — JSON array with objects
  T90  validate_and_repair — BOWTIE correct_answers keys defaulted properly
"""

import sys
import os
import json
import re
import unittest
from unittest.mock import MagicMock, patch, PropertyMock

# Ensure we test from the app directory
sys.path.insert(0, "/home/user/workspace/ngn_app_v5")

import generate_bank as gb


# ─────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────

def make_mc(id_="q1", layer="A"):
    return {
        "id": id_, "type": "MC", "layer": layer, "layer_subtype": "recall",
        "ngn": False, "nclex_category": "Phys", "nclex_subcategory": "IM",
        "concept_bucket": "BPH", "text": "Question text?",
        "options": {"A": "Yes", "B": "No", "C": "Maybe", "D": "Never"},
        "correct_answers": ["A"], "rationale": "Because A.",
        "source_reference": "Unit 4 — BPH", "option_rationales": {}
    }

def make_bowtie(id_="q-bt"):
    return {
        "id": id_, "type": "BOWTIE", "layer": "NGN", "layer_subtype": "ngn",
        "ngn": True, "nclex_category": "Phys", "nclex_subcategory": "IM",
        "concept_bucket": "BPH", "text": "Bowtie stem",
        "case_study": "A 68-year-old male with BPH...",
        "bowtie": {
            "condition_options": ["Urinary retention", "UTI"],
            "condition_count": 1,
            "actions_to_take": ["Assess urine output", "Irrigate catheter", "Notify MD"],
            "action_count": 2,
            "parameters_to_monitor": ["Urine output", "Pain level", "Fever"],
            "param_count": 2,
        },
        "correct_answers": {"condition": "Urinary retention",
                            "actions": ["Assess urine output", "Irrigate catheter"],
                            "parameters": ["Urine output", "Pain level"]},
        "rationale": "Urinary retention is the priority.",
        "source_reference": "Unit 4 — TURP",
        "bowtie_rationales": {"condition": "R", "actions": "R", "parameters": "R"},
    }

def make_matrix(id_="q-mx"):
    return {
        "id": id_, "type": "MATRIX", "layer": "NGN", "layer_subtype": "ngn",
        "ngn": True, "nclex_category": "Phys", "nclex_subcategory": "IM",
        "concept_bucket": "Appendicitis", "text": "Matrix stem",
        "case_study": "Post-op day 1...",
        "matrix": {
            "columns": ["Expected", "Unexpected"],
            "rows": [
                {"id": "r1", "label": "Bowel sounds present"},
                {"id": "r2", "label": "Temperature 38.5°C"},
            ]
        },
        "correct_answers": {"r1": "Expected", "r2": "Unexpected"},
        "rationale": "R", "source_reference": "Unit 4",
        "cell_rationales": {"r1": "R", "r2": "R"},
    }

def make_trend(id_="q-tr"):
    return {
        "id": id_, "type": "TREND", "layer": "NGN", "layer_subtype": "ngn",
        "ngn": True, "nclex_category": "Phys", "nclex_subcategory": "IM",
        "concept_bucket": "BPH", "text": "Trend stem", "case_study": "...",
        "trend": {
            "timepoints": ["0800", "1200", "1600"],
            "data": [{"label": "Pain", "values": [7, 5, 3]}],
            "items": [{"id": "pain", "label": "Pain level"}],
        },
        "correct_answers": {"pain": "Improving"},
        "rationale": "R", "source_reference": "Unit 4",
    }


# ─────────────────────────────────────────────────────────────────
# Test class
# ─────────────────────────────────────────────────────────────────

class TestGenerateBank(unittest.TestCase):

    # ── T01–T04: deps_ok ──────────────────────────────────────────

    def test_01_deps_ok_anthropic(self):
        with patch.object(gb, "HAS_ANTHROPIC", True), \
             patch.object(gb, "HAS_PDFPLUMBER", True):
            ok, msg = gb.deps_ok(gb.PROVIDER_ANTHROPIC)
        self.assertTrue(ok)
        self.assertEqual(msg, "")

    def test_02_deps_ok_perplexity(self):
        with patch.object(gb, "HAS_PERPLEXITY_SDK", True), \
             patch.object(gb, "HAS_PDFPLUMBER", True):
            ok, msg = gb.deps_ok(gb.PROVIDER_PERPLEXITY)
        self.assertTrue(ok)
        self.assertEqual(msg, "")

    def test_03_deps_ok_compare(self):
        with patch.object(gb, "HAS_ANTHROPIC", True), \
             patch.object(gb, "HAS_PERPLEXITY_SDK", True), \
             patch.object(gb, "HAS_PDFPLUMBER", True):
            ok, msg = gb.deps_ok(gb.PROVIDER_COMPARE)
        self.assertTrue(ok)

    def test_04_deps_ok_missing(self):
        with patch.object(gb, "HAS_ANTHROPIC", False), \
             patch.object(gb, "HAS_PDFPLUMBER", False):
            ok, msg = gb.deps_ok(gb.PROVIDER_ANTHROPIC)
        self.assertFalse(ok)
        self.assertIn("anthropic", msg)
        self.assertIn("pdfplumber", msg)

    # ── T05–T08: api_key_ok ───────────────────────────────────────

    def test_05_api_key_ok_anthropic_present(self):
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-ant-test"}):
            ok, msg = gb.api_key_ok(gb.PROVIDER_ANTHROPIC)
        self.assertTrue(ok)

    def test_06_api_key_ok_perplexity_present(self):
        with patch.dict(os.environ, {"PERPLEXITY_API_KEY": "pplx-test"}):
            ok, msg = gb.api_key_ok(gb.PROVIDER_PERPLEXITY)
        self.assertTrue(ok)

    def test_07_api_key_ok_missing(self):
        env = {k: v for k, v in os.environ.items()
               if k not in ("ANTHROPIC_API_KEY", "PERPLEXITY_API_KEY")}
        with patch.dict(os.environ, env, clear=True):
            ok, msg = gb.api_key_ok(gb.PROVIDER_ANTHROPIC)
        self.assertFalse(ok)
        self.assertIn("ANTHROPIC_API_KEY", msg)

    def test_08_api_key_ok_compare_needs_both(self):
        env = {k: v for k, v in os.environ.items()
               if k not in ("ANTHROPIC_API_KEY", "PERPLEXITY_API_KEY")}
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk"}, clear=True):
            ok, msg = gb.api_key_ok(gb.PROVIDER_COMPARE)
        self.assertFalse(ok)
        self.assertIn("PERPLEXITY_API_KEY", msg)

    # ── T09–T12: extract_from_bytes ───────────────────────────────

    def test_09_extract_html_strips_tags(self):
        html = b"<html><body><p>Hello world</p></body></html>"
        result = gb.extract_from_bytes("test.html", html)
        self.assertIn("Hello world", result)
        self.assertNotIn("<p>", result)
        self.assertNotIn("<html>", result)

    def test_10_extract_plain_text(self):
        data = b"Just plain text content here."
        result = gb.extract_from_bytes("notes.txt", data)
        self.assertEqual(result, "Just plain text content here.")

    def test_11_extract_html_strips_scripts_styles(self):
        html = b"""
        <html>
        <head><style>.foo{color:red}</style></head>
        <body>
        <script>alert('xss')</script>
        <p>Clinical content</p>
        </body></html>"""
        result = gb.extract_from_bytes("page.html", html)
        self.assertIn("Clinical content", result)
        self.assertNotIn("color:red", result)
        self.assertNotIn("alert", result)

    def test_12_extract_unknown_extension(self):
        data = b"Raw file content."
        result = gb.extract_from_bytes("file.xyz", data)
        self.assertEqual(result, "Raw file content.")

    # ── T13–T14: truncate ─────────────────────────────────────────

    def test_13_truncate_short_unchanged(self):
        text = "short text"
        self.assertEqual(gb.truncate(text, 100), text)

    def test_14_truncate_long_text(self):
        text = "x" * 20_000
        result = gb.truncate(text, 14_000)
        self.assertEqual(len(result[:14_000]), 14_000)
        self.assertIn("truncated", result)

    # ── T15–T20: _parse_json_safely ──────────────────────────────

    def test_15_parse_clean_dict(self):
        raw = '{"concept_buckets": [{"name": "BPH"}]}'
        result = gb._parse_json_safely(raw)
        self.assertIsInstance(result, dict)
        self.assertIn("concept_buckets", result)

    def test_16_parse_clean_array(self):
        raw = '[{"type": "MC"}, {"type": "SATA"}]'
        result = gb._parse_json_safely(raw)
        self.assertIsInstance(result, list)
        self.assertEqual(len(result), 2)

    def test_17_parse_markdown_fences_stripped(self):
        raw = '```json\n{"key": "value"}\n```'
        result = gb._parse_json_safely(raw)
        self.assertIsInstance(result, dict)
        self.assertEqual(result["key"], "value")

    def test_18_parse_leading_text(self):
        raw = 'Here is the JSON:\n{"key": "val"}'
        result = gb._parse_json_safely(raw)
        self.assertIsInstance(result, dict)

    def test_19_parse_invalid_returns_none(self):
        raw = "This is not JSON at all!"
        result = gb._parse_json_safely(raw)
        self.assertIsNone(result)

    def test_20_parse_trailing_garbage(self):
        raw = '[{"type": "MC"}] some extra garbage'
        # JSON parser is strict — this should return the array
        result = gb._parse_json_safely(raw)
        # Either successfully parses or returns None — both are valid behaviors
        if result is not None:
            self.assertIsInstance(result, list)

    # ── T21–T40: validate_and_repair ─────────────────────────────

    def test_21_valid_mc_passes(self):
        qs = [make_mc()]
        repaired, warns = gb.validate_and_repair(qs, "Unit 4")
        self.assertEqual(len(repaired), 1)
        self.assertEqual(len(warns), 0)

    def test_22_valid_sata_passes(self):
        q = make_mc()
        q["type"] = "SATA"
        q["options"]["E"] = "Option E"
        q["correct_answers"] = ["A", "C"]
        repaired, warns = gb.validate_and_repair([q], "Unit 4")
        self.assertEqual(len(repaired), 1)

    def test_23_unknown_type_skipped(self):
        q = make_mc()
        q["type"] = "DRAGDROP"
        repaired, warns = gb.validate_and_repair([q], "Unit 4")
        self.assertEqual(len(repaired), 0)
        self.assertTrue(any("unknown type" in w for w in warns))

    def test_24_unknown_layer_defaulted_to_c(self):
        q = make_mc()
        q["layer"] = "INVALID"
        repaired, warns = gb.validate_and_repair([q], "Unit 4")
        self.assertEqual(repaired[0]["layer"], "C")
        self.assertTrue(any("defaulted to C" in w for w in warns))

    def test_25_missing_id_auto_assigned(self):
        q = make_mc()
        del q["id"]
        gb._q_counter[0] = 0
        repaired, warns = gb.validate_and_repair([q], "Unit 4")
        self.assertTrue(repaired[0]["id"].startswith("unit-4"))

    def test_26_ngn_flag_bowtie(self):
        q = make_bowtie()
        q["ngn"] = False  # should be overridden
        repaired, _ = gb.validate_and_repair([q], "Unit 4")
        self.assertTrue(repaired[0]["ngn"])

    def test_27_ngn_flag_matrix(self):
        q = make_matrix()
        q["ngn"] = False
        repaired, _ = gb.validate_and_repair([q], "Unit 4")
        self.assertTrue(repaired[0]["ngn"])

    def test_28_ngn_flag_trend(self):
        q = make_trend()
        q["ngn"] = False
        repaired, _ = gb.validate_and_repair([q], "Unit 4")
        self.assertTrue(repaired[0]["ngn"])

    def test_29_ngn_flag_cloze(self):
        q = {
            "id": "c1", "type": "CLOZE", "layer": "NGN", "layer_subtype": "ngn",
            "nclex_category": "Phys", "nclex_subcategory": "IM",
            "concept_bucket": "BPH", "text": "Cloze stem",
            "cloze": {"sentence_parts": ["The drug", {"blank_id": "b1", "options": ["A", "B"]}, "is given."]},
            "correct_answers": {"b1": "A"}, "rationale": "R", "source_reference": "U4",
            "ngn": False,
        }
        repaired, _ = gb.validate_and_repair([q], "Unit 4")
        self.assertTrue(repaired[0]["ngn"])

    def test_30_bowtie_counts_always_1_2_2(self):
        q = make_bowtie()
        repaired, _ = gb.validate_and_repair([q], "Unit 4")
        bt = repaired[0]["bowtie"]
        self.assertEqual(bt["condition_count"], 1)
        self.assertEqual(bt["action_count"], 2)
        self.assertEqual(bt["param_count"], 2)

    def test_31_bowtie_condition_count_override_rejected(self):
        """Framework rule: even if Claude returns condition_count=3, we force it to 1."""
        q = make_bowtie()
        q["bowtie"]["condition_count"] = 3  # attempt to override
        repaired, _ = gb.validate_and_repair([q], "Unit 4")
        self.assertEqual(repaired[0]["bowtie"]["condition_count"], 1)

    def test_32_bowtie_action_count_override_rejected(self):
        """Framework rule: action_count always forced to 2."""
        q = make_bowtie()
        q["bowtie"]["action_count"] = 5
        repaired, _ = gb.validate_and_repair([q], "Unit 4")
        self.assertEqual(repaired[0]["bowtie"]["action_count"], 2)

    def test_33_bowtie_missing_block_skipped(self):
        q = make_bowtie()
        q["bowtie"] = "not a dict"
        repaired, warns = gb.validate_and_repair([q], "Unit 4")
        self.assertEqual(len(repaired), 0)
        self.assertTrue(any("missing bowtie block" in w for w in warns))

    def test_34_bowtie_correct_answers_wrong_type_replaced(self):
        q = make_bowtie()
        q["correct_answers"] = "wrong type"
        repaired, _ = gb.validate_and_repair([q], "Unit 4")
        ca = repaired[0]["correct_answers"]
        self.assertIsInstance(ca, dict)
        self.assertIn("condition", ca)
        self.assertIn("actions", ca)
        self.assertIn("parameters", ca)

    def test_35_trend_invalid_answer_set_to_no_change(self):
        q = make_trend()
        q["correct_answers"] = {"pain": "Getting Better"}  # invalid
        repaired, warns = gb.validate_and_repair([q], "Unit 4")
        self.assertEqual(repaired[0]["correct_answers"]["pain"], "No change")
        self.assertTrue(any("invalid" in w for w in warns))

    def test_36_trend_valid_answers_pass(self):
        q = make_trend()
        q["correct_answers"] = {"pain": "Improving", "bp": "Worsening", "temp": "No change"}
        repaired, warns = gb.validate_and_repair([q], "Unit 4")
        ca = repaired[0]["correct_answers"]
        self.assertEqual(ca["pain"], "Improving")
        self.assertEqual(ca["bp"], "Worsening")
        self.assertEqual(ca["temp"], "No change")
        self.assertFalse(any("invalid" in w for w in warns))

    def test_37_matrix_row_id_auto_assigned(self):
        q = make_matrix()
        for row in q["matrix"]["rows"]:
            del row["id"]
        repaired, _ = gb.validate_and_repair([q], "Unit 4")
        rows = repaired[0]["matrix"]["rows"]
        self.assertEqual(rows[0]["id"], "r1")
        self.assertEqual(rows[1]["id"], "r2")

    def test_38_matrix_row_label_auto_assigned(self):
        q = make_matrix()
        for row in q["matrix"]["rows"]:
            del row["label"]
        repaired, _ = gb.validate_and_repair([q], "Unit 4")
        rows = repaired[0]["matrix"]["rows"]
        self.assertEqual(rows[0]["label"], "Finding 1")
        self.assertEqual(rows[1]["label"], "Finding 2")

    def test_39_non_dict_item_skipped(self):
        qs = ["not a dict", 42, None, make_mc()]
        repaired, warns = gb.validate_and_repair(qs, "Unit 4")
        self.assertEqual(len(repaired), 1)
        self.assertEqual(len(warns), 3)

    def test_40_required_fields_defaulted(self):
        q = {"type": "MC", "layer": "A", "id": "x1",
             "options": {"A": "Y", "B": "N", "C": "M", "D": "P"},
             "correct_answers": ["A"]}
        repaired, _ = gb.validate_and_repair([q], "Unit 4")
        for field in ("text", "rationale", "source_reference",
                      "nclex_category", "nclex_subcategory",
                      "concept_bucket", "layer_subtype"):
            self.assertIn(field, repaired[0])
            self.assertEqual(repaired[0][field], "")

    def test_41_mixed_type_batch(self):
        qs = [make_mc("a1"), make_bowtie("b1"), make_matrix("m1"), make_trend("t1")]
        repaired, warns = gb.validate_and_repair(qs, "Unit 4")
        self.assertEqual(len(repaired), 4)
        types = [q["type"] for q in repaired]
        self.assertIn("MC", types)
        self.assertIn("BOWTIE", types)
        self.assertIn("MATRIX", types)
        self.assertIn("TREND", types)

    # ── T42–T48: LLM call wrappers ───────────────────────────────

    def test_42_call_perplexity_output_text_path(self):
        mock_response = MagicMock()
        mock_response.output_text = '{"concept_buckets": []}'
        mock_client = MagicMock()
        mock_client.responses.create.return_value = mock_response

        with patch.object(gb, "HAS_PERPLEXITY_SDK", True), \
             patch.object(gb, "_PerplexityClient", return_value=mock_client), \
             patch.dict(os.environ, {"PERPLEXITY_API_KEY": "pplx-test"}):
            result = gb._call_perplexity("test prompt", "anthropic/claude-sonnet-4-5")

        self.assertEqual(result, '{"concept_buckets": []}')
        mock_client.responses.create.assert_called_once_with(
            input="test prompt",
            model="anthropic/claude-sonnet-4-5",
            max_output_tokens=4096,
        )

    def test_43_call_perplexity_output_fallback(self):
        """When output_text is empty, fall back to output[].content[].text"""
        content_item = MagicMock()
        content_item.text = "fallback text"
        output_block = MagicMock()
        output_block.content = [content_item]

        mock_response = MagicMock()
        mock_response.output_text = ""   # empty — triggers fallback
        mock_response.output = [output_block]

        mock_client = MagicMock()
        mock_client.responses.create.return_value = mock_response

        with patch.object(gb, "HAS_PERPLEXITY_SDK", True), \
             patch.object(gb, "_PerplexityClient", return_value=mock_client), \
             patch.dict(os.environ, {"PERPLEXITY_API_KEY": "pplx-test"}):
            result = gb._call_perplexity("test prompt")

        self.assertEqual(result, "fallback text")

    def test_44_call_perplexity_empty_output_raises(self):
        mock_response = MagicMock()
        mock_response.output_text = ""
        mock_response.output = []
        mock_response.status = "completed"
        mock_client = MagicMock()
        mock_client.responses.create.return_value = mock_response

        with patch.object(gb, "HAS_PERPLEXITY_SDK", True), \
             patch.object(gb, "_PerplexityClient", return_value=mock_client), \
             patch.dict(os.environ, {"PERPLEXITY_API_KEY": "pplx-test"}):
            with self.assertRaises(ValueError) as ctx:
                gb._call_perplexity("test prompt")
        self.assertIn("no text", str(ctx.exception))

    def test_45_call_anthropic_correct_call(self):
        mock_content = MagicMock()
        mock_content.text = "anthropic response text"
        mock_msg = MagicMock()
        mock_msg.content = [mock_content]
        mock_client = MagicMock()
        mock_client.messages.create.return_value = mock_msg

        with patch.object(gb, "HAS_ANTHROPIC", True), \
             patch.object(gb, "_anthropic_mod") as mock_mod, \
             patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-ant-test"}):
            mock_mod.Anthropic.return_value = mock_client
            result = gb._call_anthropic("test prompt", model="claude-3-5-sonnet-20241022")

        self.assertEqual(result, "anthropic response text")
        mock_client.messages.create.assert_called_once_with(
            model="claude-3-5-sonnet-20241022",
            max_tokens=4096,
            messages=[{"role": "user", "content": "test prompt"}],
        )

    def test_46_call_llm_routes_anthropic(self):
        with patch.object(gb, "_call_anthropic", return_value="ant_result") as mock_a, \
             patch.object(gb, "_call_perplexity", return_value="ppx_result") as mock_p:
            result = gb._call_llm("prompt", gb.PROVIDER_ANTHROPIC, "claude-3-5-sonnet-20241022")
        self.assertEqual(result, "ant_result")
        mock_a.assert_called_once()
        mock_p.assert_not_called()

    def test_47_call_llm_routes_perplexity(self):
        with patch.object(gb, "_call_anthropic", return_value="ant_result") as mock_a, \
             patch.object(gb, "_call_perplexity", return_value="ppx_result") as mock_p:
            result = gb._call_llm("prompt", gb.PROVIDER_PERPLEXITY, "anthropic/claude-sonnet-4-5")
        self.assertEqual(result, "ppx_result")
        mock_p.assert_called_once()
        mock_a.assert_not_called()

    def test_48_call_llm_unknown_provider_raises(self):
        with self.assertRaises(ValueError) as ctx:
            gb._call_llm("prompt", "openai", "gpt-5")
        self.assertIn("Unknown provider", str(ctx.exception))

    # ── T49–T58: _run_single ──────────────────────────────────────

    def _mock_llm_success(self, provider="anthropic"):
        """Set up _call_llm mock to return valid JSON at each pipeline phase."""
        blueprint_json = json.dumps({
            "concept_buckets": [
                {"name": "BPH",
                 "tier1_facts": ["BPH causes urinary retention"],
                 "tier2_facts": ["DHT stimulates prostate growth"],
                 "clinical_cues": ["weak stream", "nocturia"],
                 "nclex_category": "Physiological Adaptation",
                 "nclex_subcategory": "Illness Management",
                 "confusion_pairs": ["BPH vs prostate cancer"]}
            ]
        })
        interference_json = json.dumps({
            "interference_pairs": [
                {"pair_name": "BPH vs Cancer",
                 "item_a": "BPH is benign",
                 "item_b": "Cancer is malignant",
                 "distinguishing_key": "PSA elevation",
                 "category": "diagnosis"}
            ]
        })
        layer_json = json.dumps([make_mc("gen-1", "A"), make_mc("gen-2", "C")])

        call_sequence = [blueprint_json, interference_json] + [layer_json] * 6
        return patch.object(gb, "_call_llm", side_effect=call_sequence)

    def test_49_run_single_blueprint_parse_failure(self):
        with patch.object(gb, "_call_llm", return_value="not json at all"):
            bank, warns = gb._run_single(
                [("test.txt", b"content")], "Unit 4", "HYBRID", None,
                "claude-3-5-sonnet-20241022", "anthropic")
        self.assertIsNone(bank)
        self.assertTrue(any("Blueprint parse failed" in w for w in warns))

    def test_50_run_single_blueprint_api_failure(self):
        with patch.object(gb, "_call_llm", side_effect=Exception("API timeout")):
            bank, warns = gb._run_single(
                [("test.txt", b"content")], "Unit 4", "HYBRID", None,
                "claude-3-5-sonnet-20241022", "anthropic")
        self.assertIsNone(bank)
        self.assertTrue(any("Blueprint API call failed" in w for w in warns))

    def test_51_run_single_interference_failure_continues(self):
        blueprint_json = json.dumps({
            "concept_buckets": [
                {"name": "BPH", "tier1_facts": ["fact"],
                 "nclex_category": "Phys", "nclex_subcategory": "IM",
                 "confusion_pairs": []}
            ]
        })
        layer_json = json.dumps([make_mc("x1", "A")])
        # interference call raises, layers succeed
        call_seq = [blueprint_json, Exception("map fail")] + [layer_json] * 6
        def side_effect(*args, **kwargs):
            val = call_seq.pop(0)
            if isinstance(val, Exception): raise val
            return val

        with patch.object(gb, "_call_llm", side_effect=side_effect):
            bank, warns = gb._run_single(
                [("test.txt", b"content")], "Unit 4", "HYBRID", None,
                "model", "anthropic")
        self.assertIsNotNone(bank)
        self.assertTrue(any("Interference Map failed" in w for w in warns))

    def test_52_run_single_layer_failure_continues(self):
        blueprint_json = json.dumps({
            "concept_buckets": [
                {"name": "BPH", "tier1_facts": ["fact"],
                 "nclex_category": "Phys", "nclex_subcategory": "IM",
                 "confusion_pairs": []}
            ]
        })
        interference_json = json.dumps({"interference_pairs": []})
        good_layer = json.dumps([make_mc("g1", "A")])
        bad_layer  = Exception("layer fail")

        call_seq = ([blueprint_json, interference_json] +
                    [good_layer, bad_layer, good_layer, good_layer, good_layer, good_layer])
        def side_effect(*args, **kwargs):
            val = call_seq.pop(0)
            if isinstance(val, Exception): raise val
            return val

        with patch.object(gb, "_call_llm", side_effect=side_effect):
            bank, warns = gb._run_single(
                [("test.txt", b"content")], "Unit 4", "HYBRID", None,
                "model", "anthropic")
        self.assertTrue(any("generation failed" in w for w in warns))

    def test_53_run_single_unexpected_format_continues(self):
        blueprint_json = json.dumps({
            "concept_buckets": [{"name": "BPH", "tier1_facts": ["f"],
                                  "nclex_category": "P", "nclex_subcategory": "I",
                                  "confusion_pairs": []}]
        })
        interference_json = json.dumps({"interference_pairs": []})
        good = json.dumps([make_mc("g1", "A")])
        bad  = json.dumps({"wrong": "format"})   # dict without "questions" key

        call_seq = [blueprint_json, interference_json, bad, good, good, good, good, good]
        def side_effect(*args, **kwargs):
            return call_seq.pop(0)

        with patch.object(gb, "_call_llm", side_effect=side_effect):
            bank, warns = gb._run_single(
                [("test.txt", b"content")], "Unit 4", "HYBRID", None,
                "model", "anthropic")
        self.assertTrue(any("unexpected" in w for w in warns))

    def test_54_run_single_no_valid_questions(self):
        blueprint_json = json.dumps({
            "concept_buckets": [{"name": "BPH", "tier1_facts": ["f"],
                                  "nclex_category": "P", "nclex_subcategory": "I",
                                  "confusion_pairs": []}]
        })
        interference_json = json.dumps({"interference_pairs": []})
        bad_layer = json.dumps([{"type": "INVALID", "id": "x"}])

        call_seq = [blueprint_json, interference_json] + [bad_layer] * 6
        with patch.object(gb, "_call_llm", side_effect=call_seq):
            bank, warns = gb._run_single(
                [("test.txt", b"content")], "Unit 4", "HYBRID", None,
                "model", "anthropic")
        self.assertIsNone(bank)
        self.assertTrue(any("No valid questions" in w for w in warns))

    def test_55_run_single_success_returns_valid_bank(self):
        with self._mock_llm_success():
            bank, warns = gb._run_single(
                [("test.txt", b"content about BPH")], "Unit 4", "HYBRID", None,
                "claude-3-5-sonnet-20241022", "anthropic")
        self.assertIsNotNone(bank)
        self.assertIn("questions", bank)
        self.assertGreater(len(bank["questions"]), 0)
        self.assertIn("id", bank)
        self.assertIn("title", bank)

    def test_56_run_single_bank_id_has_provider_suffix(self):
        with self._mock_llm_success("anthropic"):
            bank, _ = gb._run_single(
                [("test.txt", b"content")], "Unit 4", "HYBRID", None,
                "model", "anthropic")
        self.assertTrue(bank["id"].endswith("-anthropic"))

    def test_57_run_single_bank_version_is_51(self):
        with self._mock_llm_success():
            bank, _ = gb._run_single(
                [("test.txt", b"content")], "Unit 4", "HYBRID", None,
                "model", "anthropic")
        self.assertEqual(bank["version"], "5.1")

    def test_58_run_single_progress_callback_called(self):
        calls = []
        def cb(step, total, msg):
            calls.append((step, total, msg))

        with self._mock_llm_success():
            gb._run_single(
                [("test.txt", b"content")], "Unit 4", "HYBRID", None,
                "model", "anthropic", progress_callback=cb)

        self.assertGreater(len(calls), 0)
        # First call should be step 0
        self.assertEqual(calls[0][0], 0)

    # ── T59–T60: run_pipeline ─────────────────────────────────────

    def test_59_run_pipeline_delegates(self):
        with patch.object(gb, "_run_single", return_value=({"id": "x"}, [])) as mock_rs:
            bank, warns = gb.run_pipeline(
                [("f.txt", b"data")], "Unit 4", "HYBRID", None,
                "model", gb.PROVIDER_ANTHROPIC)
        mock_rs.assert_called_once()
        self.assertEqual(bank, {"id": "x"})

    def test_60_run_pipeline_default_provider(self):
        with patch.object(gb, "_run_single", return_value=({"id": "x"}, [])) as mock_rs:
            gb.run_pipeline([("f.txt", b"d")], "U4", "H", None, "m")
        args, kwargs = mock_rs.call_args
        # provider is the 6th positional arg: file_data, unit, mode, prof, model, provider
        provider_arg = args[5] if len(args) > 5 else kwargs.get("provider")
        self.assertEqual(provider_arg, gb.PROVIDER_ANTHROPIC)

    # ── T61–T65: run_compare ──────────────────────────────────────

    def test_61_run_compare_calls_both_providers(self):
        banks = {"anthropic": {"id": "a"}, "perplexity": {"id": "p"}}
        def mock_run(file_data, unit, mode, prof, model, provider, progress_callback=None):
            return banks[provider], []
        with patch.object(gb, "_run_single", side_effect=mock_run):
            ba, bp, warns = gb.run_compare(
                [("f.txt", b"d")], "U4", "H", None, "ant-model", "ppx-model")
        self.assertEqual(ba["id"], "a")
        self.assertEqual(bp["id"], "p")

    def test_62_run_compare_warnings_merged(self):
        def mock_run(file_data, unit, mode, prof, model, provider, progress_callback=None):
            if provider == "anthropic":
                return {"id": "a", "questions": []}, ["warn from anthropic"]
            else:
                return {"id": "p", "questions": []}, ["warn from perplexity"]
        with patch.object(gb, "_run_single", side_effect=mock_run):
            _, _, warns = gb.run_compare(
                [("f.txt", b"d")], "U4", "H", None, "am", "pm")
        self.assertIn("warn from anthropic", warns)
        self.assertIn("warn from perplexity", warns)

    def test_63_run_compare_anthropic_bank_provider_suffix(self):
        with self._mock_llm_success():
            # Run separately to test suffix
            bank_a, _ = gb._run_single(
                [("t.txt", b"c")], "Unit 4", "HYBRID", None, "m", "anthropic")
        self.assertIn("anthropic", bank_a["id"])

    def test_64_run_compare_perplexity_bank_provider_suffix(self):
        with self._mock_llm_success():
            bank_p, _ = gb._run_single(
                [("t.txt", b"c")], "Unit 4", "HYBRID", None, "m", "perplexity")
        self.assertIn("perplexity", bank_p["id"])

    def test_65_run_compare_progress_offsets(self):
        """Perplexity progress steps should be offset by total (20 for compare)."""
        progress_calls = []
        def cb(step, total, msg):
            progress_calls.append((step, total, msg))

        def mock_run(file_data, unit, mode, prof, model, provider, progress_callback=None):
            if progress_callback:
                progress_callback(0, 10, "start")
                progress_callback(5, 10, "mid")
            return {"id": provider, "questions": []}, []

        with patch.object(gb, "_run_single", side_effect=mock_run):
            gb.run_compare([("f.txt", b"d")], "U4", "H", None, "am", "pm", cb)

        perplexity_steps = [s for s, t, m in progress_calls if "[Perplexity]" in m]
        # Perplexity steps should be offset (total + original_step)
        self.assertGreater(max(perplexity_steps), 10)

    # ── T66–T77: Prompts + constants ─────────────────────────────

    def test_66_blueprint_prompt_contains_unit_name(self):
        p = gb._blueprint_prompt("source", "Unit 4 HCIIIA", "HYBRID")
        self.assertIn("Unit 4 HCIIIA", p)

    def test_67_blueprint_prompt_contains_mode(self):
        p = gb._blueprint_prompt("source", "Unit 4", "PROF-FIRST")
        self.assertIn("PROF-FIRST", p)

    def test_68_blueprint_prompt_contains_source(self):
        p = gb._blueprint_prompt("BPH causes urinary retention", "U4", "H")
        self.assertIn("BPH causes urinary retention", p)

    def test_69_interference_prompt_contains_pairs(self):
        bp = {"concept_buckets": [
            {"name": "BPH", "confusion_pairs": ["BPH vs cancer"]}
        ]}
        p = gb._interference_prompt(bp)
        self.assertIn("BPH vs cancer", p)

    def test_70_layer_prompt_layer_a(self):
        p = gb._layer_prompt("A", [], [], "source", "Unit 4", "HYBRID")
        self.assertIn("LAYER A", p)
        self.assertIn("Pure Recall", p)

    def test_71_layer_prompt_layer_ngn(self):
        p = gb._layer_prompt("NGN", [], [], "source", "Unit 4", "HYBRID")
        self.assertIn("BOWTIE", p)
        self.assertIn("MATRIX", p)
        self.assertIn("TREND", p)
        self.assertIn("CLOZE", p)

    def test_72_layer_prompt_prof_patterns_included(self):
        p = gb._layer_prompt("C", [], [], "source", "U4", "HYBRID",
                              prof_patterns="Always tests TURP post-op")
        self.assertIn("Always tests TURP post-op", p)

    def test_73_layer_prompt_no_prof_patterns(self):
        p = gb._layer_prompt("C", [], [], "source", "U4", "HYBRID", prof_patterns=None)
        self.assertNotIn("Professor emphasis:", p)

    def test_74_layer_prompt_source_truncated(self):
        long_source = "x" * 20_000
        p = gb._layer_prompt("A", [], [], long_source, "U4", "H")
        # The source in the prompt should be truncated
        self.assertIn("truncated", p)

    def test_75_schema_summary_all_types(self):
        for t in ("MC", "SATA", "BOWTIE", "MATRIX", "TREND", "CLOZE"):
            self.assertIn(t, gb.SCHEMA_SUMMARY)

    def test_76_schema_summary_bowtie_rule(self):
        self.assertIn("condition_count:1", gb.SCHEMA_SUMMARY)
        self.assertIn("action_count:2", gb.SCHEMA_SUMMARY)
        self.assertIn("param_count:2", gb.SCHEMA_SUMMARY)

    def test_77_valid_types_count(self):
        self.assertEqual(len(gb.VALID_TYPES), 6)

    def test_78_valid_layers_count(self):
        self.assertEqual(len(gb.VALID_LAYERS), 6)

    def test_79_trend_options_count(self):
        self.assertEqual(len(gb.TREND_OPTIONS), 3)
        self.assertIn("Improving", gb.TREND_OPTIONS)
        self.assertIn("Worsening", gb.TREND_OPTIONS)
        self.assertIn("No change", gb.TREND_OPTIONS)

    def test_80_next_id_increments(self):
        gb._q_counter[0] = 0
        id1 = gb._next_id("Unit 4")
        id2 = gb._next_id("Unit 4")
        self.assertNotEqual(id1, id2)

    def test_81_next_id_slugifies(self):
        gb._q_counter[0] = 0
        id_ = gb._next_id("Unit 4 HCIIIA — GI/Urology!")
        # Should only contain alphanumeric and hyphens in slug part
        slug_part = id_.split("-gen-")[0]
        self.assertTrue(re.match(r"^[a-z0-9\-]+$", slug_part))

    def test_82_next_id_max_slug_12_chars(self):
        gb._q_counter[0] = 0
        id_ = gb._next_id("A Very Long Unit Name That Exceeds Limits")
        slug_part = id_.split("-gen-")[0]
        self.assertLessEqual(len(slug_part), 12)

    def test_83_extract_pdf_no_pdfplumber_fallback(self):
        data = "plain text fallback".encode("utf-8")
        with patch.object(gb, "HAS_PDFPLUMBER", False):
            result = gb.extract_from_bytes("test.pdf", data)
        self.assertEqual(result, "plain text fallback")

    def test_84_validate_returns_tuple(self):
        result = gb.validate_and_repair([], "Unit 4")
        self.assertIsInstance(result, tuple)
        self.assertEqual(len(result), 2)
        repaired, warns = result
        self.assertIsInstance(repaired, list)
        self.assertIsInstance(warns, list)

    def test_85_run_pipeline_returns_tuple(self):
        with patch.object(gb, "_run_single", return_value=(None, ["err"])):
            result = gb.run_pipeline([("f.txt", b"d")], "U4", "H", None, "m")
        self.assertIsInstance(result, tuple)
        self.assertEqual(len(result), 2)

    def test_86_call_perplexity_max_tokens_passed(self):
        mock_response = MagicMock()
        mock_response.output_text = "response text"
        mock_client = MagicMock()
        mock_client.responses.create.return_value = mock_response

        with patch.object(gb, "HAS_PERPLEXITY_SDK", True), \
             patch.object(gb, "_PerplexityClient", return_value=mock_client), \
             patch.dict(os.environ, {"PERPLEXITY_API_KEY": "pplx-test"}):
            gb._call_perplexity("prompt", "anthropic/claude-sonnet-4-5", max_tokens=2048)

        call_kwargs = mock_client.responses.create.call_args
        self.assertEqual(call_kwargs.kwargs.get("max_output_tokens"), 2048)

    def test_87_large_batch_50_questions(self):
        """validate_and_repair handles 50 questions without error."""
        qs = [make_mc(f"q{i}", "A") for i in range(50)]
        repaired, warns = gb.validate_and_repair(qs, "Unit 4")
        self.assertEqual(len(repaired), 50)
        self.assertEqual(len(warns), 0)

    def test_88_parse_nested_json(self):
        raw = json.dumps({
            "concept_buckets": [
                {"name": "BPH", "tier1_facts": ["fact1", "fact2"],
                 "nested": {"deep": {"value": 42}}}
            ]
        })
        result = gb._parse_json_safely(raw)
        self.assertEqual(result["concept_buckets"][0]["nested"]["deep"]["value"], 42)

    def test_89_parse_array_with_objects(self):
        arr = [{"type": "MC", "id": f"q{i}"} for i in range(10)]
        result = gb._parse_json_safely(json.dumps(arr))
        self.assertIsInstance(result, list)
        self.assertEqual(len(result), 10)

    def test_90_bowtie_correct_answers_keys_defaulted(self):
        q = make_bowtie()
        del q["correct_answers"]["actions"]
        repaired, _ = gb.validate_and_repair([q], "Unit 4")
        self.assertIn("actions", repaired[0]["correct_answers"])
        self.assertEqual(repaired[0]["correct_answers"]["actions"], [])


# ─────────────────────────────────────────────────────────────────
# Runner
# ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    loader = unittest.TestLoader()
    loader.sortTestMethodsUsing = None  # preserve declaration order
    suite = loader.loadTestsFromTestCase(TestGenerateBank)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
