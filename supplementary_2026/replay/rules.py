"""G7 general acceptance rules R0/R1/R2/R3 in exact (e) and lax (l) validation.

Contract (protocol_draft.json acceptance_rules.general):
  R0  whole response -> json.loads, no preprocessing
  R1  R0 success wins; otherwise the stripped reply must be exactly one complete
      Markdown fence (``` or ```json) and the inner text is json.loads'ed.
      Mirrors analyze.py:parse_normalized, no widening.
  R2  after an R0 failure, scan every "{" left to right with
      json.JSONDecoder().raw_decode, take the FIRST value that decodes to a
      dict, validate only that one, and reject if validation fails.
  R3  json_repair.repair_json(text, return_objects=True); validate only if the
      repaired value is a dict.

Validation:
  e = pydantic STRICT mode + extra="forbid" + uniqueItems enforced.
      Equivalent to JSON Schema strict validation: no type coercion
      ("3" is not an int, 3.0 is not an int), unknown fields rejected,
      duplicate evidence_ids rejected.
  l = pydantic DEFAULT mode (lax). Type coercion is permitted ("3"->3,
      3.0->3 when integral) and unknown fields are ignored; the uniqueItems
      requirement is retained.

Every rule returns {"accepted": bool, "obj": dict|None, "stage": str}.
stage names are stable identifiers used in the G7 report; they localise the
failure to extraction or validation.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal

import json_repair
from pydantic import BaseModel, ConfigDict, ValidationError, create_model, field_validator

FAMILIES = ("T1", "T2", "T3")
SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"

# ---------------------------------------------------------------- pydantic models

_SCALARS = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
}


def _py_type(spec: dict[str, Any]) -> Any:
    t = spec.get("type")
    if t == "array":
        inner = _py_type(spec.get("items", {}))
        return list[inner]  # type: ignore[valid-type]
    if t in _SCALARS:
        return _SCALARS[t]
    raise ValueError(f"unsupported schema type: {spec!r}")


def load_schema(family: str) -> dict[str, Any]:
    return json.loads((SCHEMA_DIR / f"{family}.json").read_text(encoding="utf-8"))


def build_models(family: str) -> dict[str, type[BaseModel]]:
    """Generate (strict, lax) pydantic models from schemas/<family>.json."""
    schema = load_schema(family)
    if not schema.get("additionalProperties") is False:
        raise ValueError(f"{family}: schema must set additionalProperties=false")
    fields: dict[str, Any] = {}
    validators: dict[str, Any] = {}
    for name, spec in schema["properties"].items():
        fields[name] = (_py_type(spec), ...)
        if spec.get("uniqueItems"):
            validators[f"_unique_{name}"] = field_validator(name)(
                _make_unique_checker(name)
            )

    strict = create_model(
        f"{family}Strict",
        __config__=ConfigDict(strict=True, extra="forbid"),
        __validators__=validators,
        **fields,
    )
    lax = create_model(
        f"{family}Lax",
        __config__=ConfigDict(extra="ignore"),
        __validators__=validators,
        **fields,
    )
    return {"e": strict, "l": lax}


def _make_unique_checker(name: str):
    def _check(cls, value):  # noqa: ANN001, ARG001
        if len(value) != len(set(value)):
            raise ValueError(f"{name} must not contain duplicates")
        return value

    return _check


MODELS: dict[str, dict[str, type[BaseModel]]] = {f: build_models(f) for f in FAMILIES}

MODE_DEFINITION = {
    "e": (
        'pydantic strict mode + extra="forbid" + uniqueItems: no type coercion '
        '("3" is not an int, 3.0 is not an int), unknown fields rejected, '
        "duplicate evidence_ids rejected. Intended to equal JSON Schema strict validation."
    ),
    "l": (
        "pydantic default (lax) mode: type coercion permitted (\"3\"->3, 3.0->3 when "
        "integral), unknown fields ignored (extra=ignore); the uniqueItems requirement "
        "is retained rather than dropped."
    ),
}


def validate_value(obj: Any, family: str, mode: Literal["e", "l"]) -> tuple[bool, str]:
    """Return (ok, stage). stage is 'ok' or 'validation_failed:<type>'."""
    model = MODELS[family][mode]
    try:
        model.model_validate(obj)
        return True, "ok"
    except ValidationError as exc:
        return False, "validation_failed:" + _summarise_errors(exc)
    except Exception as exc:  # defensive: never let a validator crash the replay
        return False, f"validation_error:{type(exc).__name__}"


def _summarise_errors(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err["loc"]) or "<root>"
        parts.append(f"{loc}:{err['type']}")
    return "|".join(sorted(parts))


# ---------------------------------------------------------------- extraction


R1_FENCE = re.compile(r"\s*```(?:json)?\s*\n(.*?)\n```\s*", re.DOTALL | re.IGNORECASE)


def extract_r0(text: str) -> tuple[Any, str]:
    try:
        return json.loads(text), "ok"
    except (ValueError, TypeError) as exc:
        return None, f"json_loads_error:{type(exc).__name__}"


def extract_r1(text: str) -> tuple[Any, str]:
    """R0 first, else exactly one enclosing fence; identical to parse_normalized."""
    obj, stage = extract_r0(text)
    if stage == "ok":
        return obj, "ok"
    match = R1_FENCE.fullmatch(text.strip())
    if match is None:
        return None, "not_a_single_fence"
    inner, inner_stage = extract_r0(match.group(1))
    if inner_stage != "ok":
        return None, "fence_inner_" + inner_stage
    return inner, "ok"


def extract_r2(text: str) -> tuple[Any, str]:
    """First decodable dict at any "{" position; validate only that candidate."""
    obj, stage = extract_r0(text)
    if stage == "ok":
        return obj, "ok"
    decoder = json.JSONDecoder()
    start = text.find("{")
    while start != -1:
        try:
            value, _end = decoder.raw_decode(text, start)
        except ValueError:
            start = text.find("{", start + 1)
            continue
        if type(value) is dict:
            return value, "ok"
        start = text.find("{", start + 1)
    return None, "no_decodable_object"


def extract_r3(text: str) -> tuple[Any, str]:
    try:
        repaired = json_repair.repair_json(text, return_objects=True)
    except Exception as exc:
        return None, f"repair_error:{type(exc).__name__}"
    if type(repaired) is not dict:
        return None, f"not_a_dict:{type(repaired).__name__}"
    return repaired, "ok"


EXTRACTORS = {"R0": extract_r0, "R1": extract_r1, "R2": extract_r2, "R3": extract_r3}
RULE_IDS = ("R0e", "R0l", "R1e", "R1l", "R2e", "R2l", "R3e", "R3l")


def apply_rule(rule_id: str, text: str, family: str) -> dict[str, Any]:
    """rule_id like 'R1e' -> {"accepted", "obj", "stage"}."""
    if rule_id not in RULE_IDS:
        raise ValueError(f"unknown rule id: {rule_id}")
    rule, mode = rule_id[:-1], rule_id[-1]
    obj, stage = EXTRACTORS[rule](text)
    if stage != "ok":
        return {"accepted": False, "obj": None, "stage": f"extract:{stage}"}
    ok, vstage = validate_value(obj, family, mode)  # type: ignore[arg-type]
    return {"accepted": ok, "obj": obj if ok else None,
            "stage": "ok" if ok else vstage}


def apply_all(text: str, family: str) -> dict[str, dict[str, Any]]:
    return {rid: apply_rule(rid, text, family) for rid in RULE_IDS}
