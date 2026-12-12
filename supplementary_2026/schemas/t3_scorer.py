"""Provisional T3 scorer used by the G2 schema-to-scorer gate.

Status: provisional. Must be frozen together with the T3 generator before pilot.
Field semantics follow analyze.py:evaluate() with domain names substituted.
"""
import json


def parse(s):
    try:
        o = json.loads(s)
    except (ValueError, TypeError):
        return None
    fields = {"target_repo", "failure_count", "failed_test_ids"}
    valid = (
        type(o) is dict
        and set(o) == fields
        and type(o["target_repo"]) is str
        and type(o["failure_count"]) is int
        and type(o["failed_test_ids"]) is list
        and all(type(x) is str for x in o["failed_test_ids"])
    )
    return o if valid else None


def score(o, c):
    valid = o is not None
    route = bool(valid and o["target_repo"] == c["expected_repo"])
    value = bool(valid and o["failure_count"] == c["expected_count"])
    evidence = bool(valid and sorted(o["failed_test_ids"]) == c["expected_ids"])
    return {
        "schema_valid": valid,
        "route_correct": route,
        "value_correct": value,
        "evidence_correct": evidence,
        "joint_correct": route and value,
    }
