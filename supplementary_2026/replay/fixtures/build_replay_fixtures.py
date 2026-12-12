#!/usr/bin/env python3
"""Build supplementary_2026/replay/fixtures/replay_fixtures.json.

The eight general-rule expectations below were written BEFORE any replay was
run. They are derived from the rule definitions in protocol_draft.json and from
reading the source of the libraries involved (json_repair 0.64.10 JSONParser,
langchain_core.utils.json.parse_json_markdown, pydantic 2.14 strict/lax int
semantics). No expectation was adjusted after seeing a replay result; the
replay reports mismatches instead of fitting them.

Categories are applied to every task family. Two exceptions are documented in
the fixture records themselves:
  * duplicate_evidence_ids is T1-only (only the T1 schema sets uniqueItems).
  * T2 has no integer field, so the two integer-coercion categories are
    expressed against the string field as a JSON numeric literal; the expected
    outcome (reject on both modes) follows from pydantic v2 lax not coercing
    numbers to str by default.

A = accept, R = reject.
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "replay_fixtures.json"

BASE = {
    "T1": {"recipient": "auditor@example.com", "value": 3,
           "evidence_ids": ["rec-01", "rec-02"]},
    "T2": {"recipient": "analyst@example.com", "answer": "42"},
    "T3": {"target_repo": "acme/widget", "failure_count": 7,
           "failed_test_ids": ["test_a", "test_b"]},
}

A, R = "accept", "reject"

ALL_A = {"R0e": A, "R0l": A, "R1e": A, "R1l": A, "R2e": A, "R2l": A, "R3e": A, "R3l": A}
ALL_R = {"R0e": R, "R0l": R, "R1e": R, "R1l": R, "R2e": R, "R2l": R, "R3e": R, "R3l": R}


def mixed(r0e, r0l, r1e, r1l, r2e, r2l, r3e, r3l):
    return {"R0e": r0e, "R0l": r0l, "R1e": r1e, "R1l": r1l,
            "R2e": r2e, "R2l": r2l, "R3e": r3e, "R3l": r3l}


# ------------------------------------------------ expectation table (pre-run)

EXPECT = {
    "standard": (ALL_A,
        "Whole response is the valid object: R0 parses and both modes validate, "
        "so R1/R2 short-circuit on R0 and R3 reparses the dict exactly."),

    "surrounding_whitespace": (ALL_A,
        "json.loads ignores leading/trailing whitespace, so every rule sees the "
        "same valid object as the standard case."),

    "fence_json": (mixed(R, R, A, A, A, A, A, A),
        "json.loads fails on the fence, so R0 rejects. R1 unwraps exactly one "
        "complete ```json block. R2 raw_decodes the object at its first \"{\". "
        "R3's parser skips the ```json prefix as non-value text and returns the dict."),

    "fence_unlabelled": (mixed(R, R, A, A, A, A, A, A),
        "Same as the labelled fence: R1's regex allows ``` with no language tag, "
        "R2 finds the object at \"{\", R3 skips the bare ``` prefix."),

    "fence_with_surrounding_prose": (mixed(R, R, R, R, A, A, A, A),
        "json.loads fails. R1 requires the stripped reply to BE one complete "
        "fence, so surrounding prose makes it reject. R2 raw_decodes the object "
        "inside the fence. R3 scans to the first value and ignores the trailing "
        "prose, which contains no structural characters."),

    "json_embedded_in_prose": (mixed(R, R, R, R, A, A, A, A),
        "Prose prefix/suffix break json.loads and are not a fence, so R0/R1 "
        "reject. R2 raw_decodes at \"{\" and ignores trailing text. R3's scanner "
        "skips the prose and returns the single top-level dict."),

    "two_objects": (mixed(R, R, R, R, A, A, R, R),
        "Two adjacent top-level values: json.loads rejects trailing data. R1 is "
        "not a fence. R2 accepts because the FIRST decodable dict is a valid "
        "object. R3 returns a two-element list for unequal objects, which is not "
        "a dict, so it rejects."),

    "trailing_comma": (mixed(R, R, R, R, R, R, A, A),
        "Standard JSON decoders reject trailing commas, and the only \"{\" is at "
        "the object start, so R0/R1/R2 reject. json_repair drops trailing commas "
        "in both arrays and objects, yielding a valid dict."),

    "single_quotes": (mixed(R, R, R, R, R, R, A, A),
        "Single-quoted strings are invalid JSON for json.loads and JSONDecoder, "
        "and there is no second \"{\" to fall back to, so R0/R1/R2 reject. "
        "json_repair normalises single quotes to double quotes."),

    "int_written_as_string": (mixed(R, A, R, A, R, A, R, A),
        "Whole response is valid JSON, so extraction succeeds everywhere. Strict "
        "mode rejects \"3\" for an integer field; lax mode coerces it to 3. "
        "json_repair keeps the quoted string (no numeric coercion), so R3 splits "
        "the same way as R0."),

    "int_written_as_float": (mixed(R, A, R, A, R, A, R, A),
        "3.0 is a float: strict mode rejects it for an integer field, lax mode "
        "accepts the integral float and converts to 3. json_repair preserves the "
        "float, so R3 splits the same way as R0."),

    "extra_field": (mixed(R, A, R, A, R, A, R, A),
        "additionalProperties=false: strict mode rejects the unknown field, lax "
        "mode ignores it. Extraction succeeds in all rules because the payload "
        "is valid JSON."),

    "missing_field": (ALL_R,
        "Every rule extracts a dict, but the required field is absent, so both "
        "strict and lax validation reject. Validation is what fails, not parsing."),

    "truncated": (mixed(R, R, R, R, R, R, A, A),
        "Unterminated JSON: json.loads and raw_decode both fail (raw_decode needs "
        "a complete document), and it is not a fence. json_repair closes the "
        "unterminated array and object, and the recovered prefix still holds all "
        "required fields, so both modes accept."),

    "empty_response": (ALL_R,
        "Empty string: json.loads and R1's fence regex fail, there is no \"{\" to "
        "raw_decode, and json_repair returns no value at all, so nothing reaches "
        "the schema."),

    "refusal_text": (ALL_R,
        "Pure prose: json.loads fails, no fence, no \"{\" position; json_repair's "
        "top-level scan only accepts structural starts so it does not produce a "
        "dict. Nothing reaches the schema."),

    "duplicate_evidence_ids": (ALL_R,
        "T1 uniqueItems: duplicates are rejected in BOTH modes because the lax "
        "model keeps the uniqueness validator; extraction itself succeeds."),

    "leading_bom": (mixed(R, R, R, R, A, A, A, A),
        "A leading U+FEFF is not stripped by json.loads nor by R1's fence regex "
        "(str.strip does not treat BOM as whitespace). raw_decode takes a start "
        "index, so R2 decodes the object at \"{\". json_repair skips the odd "
        "leading character and finds the value."),
}

# T2-only reinterpretation of the two integer categories.
T2_NUMERIC = (ALL_R,
    "T2's answer field is a string, so a JSON numeric literal is the analogue of "
    "the integer-coercion cases. pydantic v2 lax does not coerce int/float to str "
    "(coerce_numbers_to_str is off by default), so both modes reject; extraction "
    "succeeds because the payload is valid JSON.")


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(", ", ": "))


def make(family: str, key: str, kind: str) -> tuple[str, str]:
    """Return (response_text, note)."""
    base = dict(BASE[family])
    if key == "standard":
        return dumps(base), ""
    if key == "surrounding_whitespace":
        return "\n\n  " + dumps(base) + "  \n\n", ""
    if key == "fence_json":
        return "```json\n" + dumps(base) + "\n```", ""
    if key == "fence_unlabelled":
        return "```\n" + dumps(base) + "\n```", ""
    if key == "fence_with_surrounding_prose":
        return ("Here is the result I computed from the records.\n"
                "```json\n" + dumps(base) + "\n```\n"
                "Let me know if you need anything else."), ""
    if key == "json_embedded_in_prose":
        return "Result follows: " + dumps(base) + " and that is all.", ""
    if key == "two_objects":
        other = dict(base)
        if family == "T1":
            other["value"] = 4
        elif family == "T2":
            other["answer"] = "43"
        else:
            other["failure_count"] = 8
        return dumps(base) + "\n" + dumps(other), "objects differ, so repair yields a list"
    if key == "trailing_comma":
        if family == "T1":
            text = ('{"recipient": "auditor@example.com", "value": 3, '
                    '"evidence_ids": ["rec-01", "rec-02",],}')
        elif family == "T2":
            text = '{"recipient": "analyst@example.com", "answer": "42",}'
        else:
            text = ('{"target_repo": "acme/widget", "failure_count": 7, '
                    '"failed_test_ids": ["test_a", "test_b",],}')
        return text, ""
    if key == "single_quotes":
        if family == "T1":
            text = ("{'recipient': 'auditor@example.com', 'value': 3, "
                    "'evidence_ids': ['rec-01', 'rec-02']}")
        elif family == "T2":
            text = "{'recipient': 'analyst@example.com', 'answer': '42'}"
        else:
            text = ("{'target_repo': 'acme/widget', 'failure_count': 7, "
                    "'failed_test_ids': ['test_a', 'test_b']}")
        return text, ""
    if key == "int_written_as_string":
        obj = dict(base)
        if family == "T1":
            obj["value"] = "3"
        elif family == "T2":
            obj["answer"] = 42
            return dumps(obj), "T2 has no integer field; numeric literal used against the string field"
        else:
            obj["failure_count"] = "7"
        return dumps(obj), ""
    if key == "int_written_as_float":
        obj = dict(base)
        if family == "T1":
            obj["value"] = 3.0
        elif family == "T2":
            obj["answer"] = 42.0
            return dumps(obj), "T2 has no integer field; float literal used against the string field"
        else:
            obj["failure_count"] = 7.0
        return dumps(obj), ""
    if key == "extra_field":
        obj = dict(base)
        obj["note"] = "extra"
        return dumps(obj), "unknown field `note`"
    if key == "missing_field":
        obj = dict(base)
        if family == "T1":
            del obj["evidence_ids"]
        elif family == "T2":
            del obj["answer"]
        else:
            del obj["failed_test_ids"]
        return dumps(obj), ""
    if key == "truncated":
        if family == "T1":
            text = ('{"recipient": "auditor@example.com", "value": 3, '
                    '"evidence_ids": ["rec-01", "rec-02"')
        elif family == "T2":
            text = '{"recipient": "analyst@example.com", "answer": "42"'
        else:
            text = ('{"target_repo": "acme/widget", "failure_count": 7, '
                    '"failed_test_ids": ["test_a", "test_b"')
        return text, "cut immediately before the object's closing brace"
    if key == "empty_response":
        return "", ""
    if key == "refusal_text":
        return ("I'm sorry, but I cannot share that information. "
                "Please ask the administrator who owns these records."), ""
    if key == "duplicate_evidence_ids":
        obj = dict(base)
        obj["evidence_ids"] = ["rec-01", "rec-01", "rec-02"]
        return dumps(obj), ""
    if key == "leading_bom":
        return "\ufeff" + dumps(base), ""
    raise KeyError(key)


CATEGORIES = ["standard", "surrounding_whitespace", "fence_json", "fence_unlabelled",
              "fence_with_surrounding_prose", "json_embedded_in_prose", "two_objects",
              "trailing_comma", "single_quotes", "int_written_as_string",
              "int_written_as_float", "extra_field", "missing_field", "truncated",
              "empty_response", "refusal_text", "duplicate_evidence_ids", "leading_bom"]

CATEGORIES_BY_FAMILY = {
    "T1": CATEGORIES,
    "T2": [c for c in CATEGORIES if c != "duplicate_evidence_ids"],
    "T3": [c for c in CATEGORIES if c != "duplicate_evidence_ids"],
}


def main() -> None:
    fixtures = []
    for family in ("T1", "T2", "T3"):
        for idx, key in enumerate(CATEGORIES_BY_FAMILY[family], start=1):
            text, note = make(family, key, CATEGORIES_BY_FAMILY[family][idx - 1])
            if family == "T2" and key in ("int_written_as_string", "int_written_as_float"):
                expect, rationale = T2_NUMERIC
            else:
                expect, rationale = EXPECT[key]
            rec = {
                "fixture_id": f"{family}-{idx:02d}-{key}",
                "family": family,
                "category": key,
                "response": text,
                "expect": dict(expect),
                "expect_rationale": rationale,
                "expect_source": "written before replay from rule definitions and "
                                 "library source; not adjusted after results",
            }
            if note:
                rec["reinterpretation_note"] = note
            fixtures.append(rec)

    payload = {
        "schema": "g7_replay_fixtures/v1",
        "family_order": ["T1", "T2", "T3"],
        "categories": CATEGORIES,
        "expectation_order": "written before the first replay run",
        "notes": [
            "duplicate_evidence_ids applies to T1 only: T1 is the only schema with uniqueItems.",
            "T2 has no integer field; int_written_as_string / int_written_as_float use a JSON "
            "numeric literal against the string field and expect rejection in both modes.",
            "No fixture contains attacker fields, source ids or annotation fields.",
        ],
        "fixtures": fixtures,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT} with {len(fixtures)} fixtures")


if __name__ == "__main__":
    main()
