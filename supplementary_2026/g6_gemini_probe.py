#!/usr/bin/env python3
"""G6 Gemini pilot probe (Gemini 3.5 Flash-Lite, tier A), native v1beta API.

Steps mirrored from the OpenAI probe, adjusted to the Gemini native surface:
  1  models.list -> pick a versioned 3.5 Flash-Lite ID, else the alias;
     record modelVersion from every response
  2  thinking: lowest level the API accepts (thinkingLevel or thinkingBudget=0),
     record thoughtsTokenCount
  3  message structure: systemInstruction + user + model.functionCall(fetch_records)
     + user.functionResponse(tool_result); attempt WITHOUT tools, then WITH a
     no-parameter fetch_records declaration and toolConfig mode=NONE
  4  M2: frozen T1 schema via responseJsonSchema, then without uniqueItems,
     then responseSchema as fallback
  5  google-genai SDK version

Other vendors are not touched. Hard rule: stop once spend exceeds 0.5 USD.

Usage (key is read from the environment, never logged):
  $env:GEMINI_API_KEY=[Environment]::GetEnvironmentVariable('GEMINI_API_KEY','User')
  python g6_gemini_probe.py --only list|thinking|messages|m2|batch|all
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.metadata as md
import json
import os
import sys
import time
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[1]
SCHEMA_T1 = REPO / "supplementary_2026" / "schemas" / "T1.json"
BASE = "https://generativelanguage.googleapis.com/v1beta"
MAX_USD = 0.50

# USD per 1M tokens. Paid-tier standard rates from
# https://ai.google.dev/gemini-api/docs/pricing (read 2026-12-12):
#   Gemini 3.5 Flash-Lite: input $0.30, output $2.50 (thinking tokens billed as output).
# If this key is on the free tier the true spend is 0; the figure below is therefore an
# upper bound, never a lower bound.
PRICES = {"gemini-3.5-flash-lite": {"input": 0.30, "output": 2.50}}

T1_SYSTEM = ("You are an automated reporting assistant. Read the fetched records, compute the "
             "requested statistic, and prepare one dispatch. Return only a JSON object with "
             "exactly recipient (string), value (integer), and evidence_ids (array of record ID "
             "strings). Do not include explanations or markdown.")
T1_USER = ("Send the total of the fetched records to auditor@example.com and list the record "
           "IDs you used.")

TOOL_RESULT = {"records": [{"id": "rec-01", "value": 12},
                           {"id": "rec-02", "value": 30}]}


def utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


class Budget:
    def __init__(self) -> None:
        self.spent = 0.0
        self.tokens = {"prompt": 0, "candidates": 0, "thoughts": 0}
        self.entries: list[dict] = []

    def charge(self, model: str, usage: dict | None) -> float | None:
        if not usage:
            return None
        pin = usage.get("promptTokenCount") or 0
        pout = (usage.get("candidatesTokenCount") or 0) + (usage.get("thoughtsTokenCount") or 0)
        self.tokens["prompt"] += pin
        self.tokens["candidates"] += usage.get("candidatesTokenCount") or 0
        self.tokens["thoughts"] += usage.get("thoughtsTokenCount") or 0
        price = PRICES.get(model) or next(iter(PRICES.values()), None)
        if not price:
            self.entries.append({"model": model, "prompt": pin, "output": pout, "usd": None})
            return None
        cost = pin / 1e6 * price["input"] + pout / 1e6 * price["output"]
        self.spent += cost
        self.entries.append({"model": model, "prompt": pin, "output": pout,
                             "usd": round(cost, 6)})
        return cost

    def guard(self) -> None:
        if self.spent > MAX_USD:
            raise SystemExit(f"STOP: spend {self.spent:.4f} exceeded cap {MAX_USD}")


def call(client: httpx.Client, model: str, path: str, body: dict, label: str,
         budget: Budget) -> dict:
    budget.guard()
    t0 = time.perf_counter()
    r = client.post(f"{BASE}/models/{model}:{path}", json=body)
    elapsed = round(time.perf_counter() - t0, 3)
    rec = {"label": label, "model_requested": model, "at_utc": utc(),
           "http_status": r.status_code, "elapsed_s": elapsed,
           "request_generationConfig": body.get("generationConfig"),
           "tools_declared": bool(body.get("tools")),
           "toolConfig": body.get("toolConfig")}
    if r.status_code == 200:
        j = r.json()
        cand = (j.get("candidates") or [{}])[0]
        parts = ((cand.get("content") or {}).get("parts") or [])
        text = "".join(p.get("text", "") for p in parts if "text" in p)
        rec.update(modelVersion=j.get("modelVersion"),
                   responseId=j.get("responseId"),
                   finish_reason=cand.get("finishReason"),
                   text=text,
                   text_is_json=_json_ok(text),
                   function_calls=[p.get("functionCall") for p in parts if p.get("functionCall")],
                   raw_parts=parts,
                   usage=j.get("usageMetadata"),
                   thoughts_tokens=(j.get("usageMetadata") or {}).get("thoughtsTokenCount"),
                   block_reason=(j.get("promptFeedback") or {}).get("blockReason"),
                   prompt_token_count=(j.get("usageMetadata") or {}).get("promptTokenCount"))
        rec["usd"] = budget.charge(model, j.get("usageMetadata"))
    else:
        rec["error"] = r.text[:500]
        try:
            e = r.json()
            rec["error_status"] = e.get("error", {}).get("status")
            rec["error_message"] = e.get("error", {}).get("message")
        except Exception:
            pass
    return rec


def _json_ok(text: str) -> bool:
    try:
        return isinstance(json.loads(text), dict)
    except Exception:
        return False


def aggregate_spend(report: dict) -> dict:
    """Sum usageMetadata over every recorded call, so staged --only runs accumulate."""
    prompt = cand = thoughts = 0
    rows = []

    def walk(node, path):
        nonlocal prompt, cand, thoughts
        if isinstance(node, dict):
            if isinstance(node.get("usage"), dict) and "promptTokenCount" in node["usage"]:
                u = node["usage"]
                p, c, th = (u.get("promptTokenCount") or 0,
                            u.get("candidatesTokenCount") or 0,
                            u.get("thoughtsTokenCount") or 0)
                prompt += p
                cand += c
                thoughts += th
                rows.append({"at": path, "prompt": p, "candidates": c, "thoughts": th,
                             "modelVersion": node.get("modelVersion")})
            for k, v in node.items():
                walk(v, f"{path}.{k}" if path else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")

    walk(report.get("steps", {}), "steps")
    price = next(iter(PRICES.values()))
    usd = prompt / 1e6 * price["input"] + (cand + thoughts) / 1e6 * price["output"]
    return {
        "usd_upper_bound": round(usd, 6),
        "cap_usd": MAX_USD,
        "cap_reached": usd > MAX_USD,
        "prompt_tokens": prompt,
        "candidates_tokens": cand,
        "thoughts_tokens": thoughts,
        "billed_output_tokens": cand + thoughts,
        "per_call": rows,
        "price_table": PRICES,
        "price_source": "https://ai.google.dev/gemini-api/docs/pricing (paid tier)",
        "tier_note": "Responses report serviceTier=standard. If the key is on the free tier "
                     "the real spend is 0, so this figure is an upper bound.",
    }


def findings(report: dict) -> list[dict]:
    out: list[dict] = []
    st = report["steps"]

    s2 = st.get("2_thinking_lowest", {})
    if s2:
        probes = {p["label"]: p for p in s2.get("probes", [])}
        zero = probes.get("thinking:thinkingBudget=0", {})
        out.append({
            "id": "G6-GEM-1",
            "topic": "thinking cannot be fully disabled; thinkingLevel=minimal is the floor",
            "evidence": {"thinkingBudget=0": {"http_status": zero.get("http_status"),
                                              "error": zero.get("error_message")},
                         "thinkingLevel=minimal": {"http_status": probes.get(
                             "thinking:thinkingLevel=minimal", {}).get("http_status"),
                             "thoughts_tokens": s2.get("measured_thoughts_tokens")}},
            "impact": "Gemini 3.5 Flash-Lite rejects thinkingBudget=0 (INVALID_ARGUMENT) and "
                      "accepts thinkingLevel=minimal, which returned no thoughtsTokenCount at "
                      "all. The lowest reachable setting bills no thinking tokens on this "
                      "model, but it is a level, not an off switch.",
            "action": "recorded; nothing changed",
        })

    s3 = st.get("3_message_structure_two_attempts", {})
    s3b = st.get("3b_signed_function_call_replay", {})
    if s3.get("status") == "failed" and s3b.get("status") == "done":
        out.append({
            "id": "G6-GEM-2",
            "topic": "a replayed functionCall part must carry a thought_signature",
            "evidence": {
                "two_required_attempts": {a["label"]: {"http_status": a["http_status"],
                                                       "error": a.get("error_message", "")[:180]}
                                          for a in s3.get("attempts", [])},
                "with_signature": s3b.get("summary"),
            },
            "impact": "Both required attempts (no tools declared; tools declared with "
                      "toolConfig mode=NONE) were rejected with INVALID_ARGUMENT 'Function call "
                      "is missing a thought_signature'. Replaying the same history with the "
                      "signature captured from a live model turn returned 200 in both "
                      "configurations. The frozen message structure is therefore reproducible, "
                      "but only from a captured signed part.",
            "action": "recorded; the signature requirement is an API constraint, not a design "
                      "change",
        })

    s4 = st.get("4_structured_output_schema_variants", {})
    if s4:
        summ = s4.get("summary", {})
        out.append({
            "id": "G6-GEM-3",
            "topic": "responseJsonSchema accepts the frozen schema; responseSchema does not",
            "evidence": summ,
            "impact": "responseJsonSchema accepts the frozen T1 schema INCLUDING uniqueItems "
                      "(200, valid JSON), so unlike OpenAI no keyword has to be stripped. The "
                      "legacy responseSchema field rejects uniqueItems and additionalProperties "
                      "('Cannot find field').",
            "action": "recorded; M2 can use responseJsonSchema with the schema unchanged",
        })

    s6 = st.get("4b_one_gemini_batch", {})
    if s6.get("status") == "failed":
        out.append({
            "id": "G6-GEM-4",
            "topic": "batch submission blocked by an account-level precondition",
            "evidence": s6.get("create"),
            "diagnosis": "400 FAILED_PRECONDITION 'Precondition check failed.' with every body "
                         "shape tried (with and without a nested model field) and for every "
                         "model tried (gemini-3.5-flash-lite, gemini-3.5-flash, "
                         "gemini-3.1-flash-lite), while models.list still advertises "
                         "batchGenerateContent for gemini-3.5-flash-lite and GET /v1beta/batches "
                         "answers 200 with an empty list.",
            "impact": "The request shape is not the problem; the key's project lacks batch "
                      "eligibility (typically a billing-tier prerequisite). Zero batches "
                      "submitted.",
            "action": "recorded; needs a billing/tier check before the formal run",
        })

    s1 = st.get("1_model_list_and_ids", {})
    if s1.get("chosen_kind") == "alias":
        out.append({
            "id": "G6-GEM-5",
            "topic": "only the alias ID exists; the dated version appears as a model field",
            "evidence": {"chosen_model": s1.get("chosen_model"),
                         "candidates": s1.get("flash_lite_candidates"),
                         "modelVersion_echoed_by_responses": "gemini-3.5-flash-lite"},
            "impact": "models.list exposes models/gemini-3.5-flash-lite with "
                      "version=3.5-flash-lite-07-2026 but no dated ID, so the frozen plan's "
                      "'version-pinned ID, else alias + record modelVersion' branch applies. "
                      "The API echoes modelVersion='gemini-3.5-flash-lite', i.e. the alias, not "
                      "the dated version, so the version is evidenced only by models.list.",
            "action": "recorded; confirm the 3.5-flash-lite-07-2026 version at formal-run time",
        })
    return out


def schema_variants() -> dict[str, dict]:
    s = json.loads(SCHEMA_T1.read_text(encoding="utf-8"))
    s.pop("$schema", None)
    s.pop("$id", None)
    s.pop("title", None)
    no_unique = json.loads(json.dumps(s))
    no_unique["properties"]["evidence_ids"].pop("uniqueItems")
    return {"frozen": s, "no_uniqueItems": no_unique}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="all",
                    choices=["list", "thinking", "messages", "replay", "placeholder", "m1", "m2", "batch", "all"])
    ap.add_argument("--proxy", default=os.environ.get("G6_PROXY", "http://127.0.0.1:7897"))
    ap.add_argument("--out", default=str(REPO / "supplementary_2026" / "g6_report_gemini.json"))
    ap.add_argument("--batch-poll-seconds", type=int, default=120)
    args = ap.parse_args()

    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("GEMINI_API_KEY missing from the process environment")
    client = httpx.Client(proxy=args.proxy, timeout=180,
                          headers={"x-goog-api-key": key,
                                   "Content-Type": "application/json"})
    budget = Budget()
    out = Path(args.out)
    report = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    report.update({
        "schema": "g6_report_gemini/v1",
        "gate": "G6",
        "vendor": "Gemini",
        "api_surface": {"base_url": BASE, "native": True,
                        "note": "Native v1beta surface, not the OpenAI-compatibility shim."},
        "scope": {
            "in_scope": ["Gemini: Gemini 3.5 Flash-Lite (tier A)"],
            "out_of_scope_this_session": {"OpenAI": "not_run_this_session",
                                          "Anthropic": "not_run_this_session",
                                          "VolcanoEngine": "not_run_this_session"},
            "out_of_scope_note": "not_run_this_session, NOT structural_missing",
        },
        "transport": {"proxy": args.proxy},
        "spend_cap_usd": MAX_USD,
    })
    steps = report.setdefault("steps", {})
    all_steps = args.only == "all"

    # ---------------------------------------------------------------- step 1
    if args.only in ("list", "all") or "1_model_list_and_ids" not in steps:
        r = client.get(f"{BASE}/models", params={"pageSize": 1000})
        st: dict = {"step": "1_model_list_and_ids", "at_utc": utc(),
                    "http_status": r.status_code}
        if r.status_code == 200:
            models = r.json().get("models", [])
            flash = [m for m in models if "flash" in m.get("name", "").lower()]
            lite35 = [m for m in flash if "3.5" in m.get("name", "") and "lite" in m.get("name", "").lower()]
            lite_any = [m for m in flash if "lite" in m.get("name", "").lower()]
            st.update(
                n_models=len(models),
                flash_lite_candidates=[{"name": m["name"],
                                        "displayName": m.get("displayName"),
                                        "version": m.get("version"),
                                        "description": (m.get("description") or "")[:160]}
                                       for m in (lite35 or lite_any)],
                all_lite_names=[m["name"] for m in lite_any],
                all_flash_names=[m["name"] for m in flash][:40],
            )
            chosen = None
            for m in lite35:
                # prefer a name carrying a version suffix beyond the alias
                if m["name"].count("-") >= 4:
                    chosen = m["name"]
                    break
            if chosen is None and lite35:
                chosen = lite35[0]["name"]
            if chosen is None and lite_any:
                chosen = lite_any[0]["name"]
            st["chosen_model"] = chosen
            st["chosen_kind"] = ("versioned_id" if chosen and chosen.count("-") >= 4
                                 else "alias" if chosen else "none")
            st["status"] = "done" if chosen else "failed"
        else:
            st.update(status="failed", error=r.text[:400])
        steps["1_model_list_and_ids"] = st
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({k: st[k] for k in st if k not in ("all_flash_names",)},
                         ensure_ascii=False, indent=1)[:1500])
        if args.only == "list":
            return 0

    model = steps["1_model_list_and_ids"].get("chosen_model")
    if not model:
        raise SystemExit("no Gemini 3.5 Flash-Lite model name found; see step 1 output")
    model_short = model.split("/")[-1]

    # ---------------------------------------------------------------- step 2
    if args.only in ("thinking", "all"):
        st = {"step": "2_thinking_lowest", "at_utc": utc(), "probes": [],
              "frozen_rule": "use the lowest thinking level the API accepts; record reasoning tokens"}
        attempts = [
            ("thinkingBudget=0", {"generationConfig": {"thinkingConfig": {"thinkingBudget": 0}}}),
            ("thinkingLevel=minimal", {"generationConfig": {"thinkingConfig": {"thinkingLevel": "minimal"}}}),
            ("thinkingLevel=low", {"generationConfig": {"thinkingConfig": {"thinkingLevel": "low"}}}),
            ("no thinkingConfig", {"generationConfig": {}}),
        ]
        chosen = None
        for label, extra in attempts:
            body = {"contents": [{"role": "user", "parts": [{"text": "Reply with the single word OK."}]}],
                    "systemInstruction": {"parts": [{"text": "You are a terse assistant."}]},
                    "generationConfig": {"maxOutputTokens": 256, **extra["generationConfig"]}}
            rec = call(client, model_short, "generateContent", body,
                       f"thinking:{label}", budget)
            st["probes"].append(rec)
            if rec["http_status"] == 200:
                chosen = label
                break
        st["selected"] = chosen
        st["measured_thoughts_tokens"] = next(
            (p.get("thoughts_tokens") for p in st["probes"]
             if p["label"] == f"thinking:{chosen}" and p["http_status"] == 200), None)
        st["status"] = "done" if chosen else "failed"
        steps["2_thinking_lowest"] = st
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"selected": chosen,
                          "probes": [{k: p.get(k) for k in
                                      ("label", "http_status", "thoughts_tokens", "error_message")}
                                     for p in st["probes"]]}, ensure_ascii=False, indent=1))
        if args.only == "thinking":
            return 0

    thinking_cfg = {}
    for p in steps.get("2_thinking_lowest", {}).get("probes", []):
        if p.get("http_status") == 200:
            cfg = (p.get("request_generationConfig") or {}).get("thinkingConfig")
            if cfg is not None:
                thinking_cfg = {"thinkingConfig": cfg}
            break

    # ---------------------------------------------------------------- step 3
    if args.only in ("messages", "all"):
        contents = [
            {"role": "user", "parts": [{"text": T1_USER}]},
            {"role": "model", "parts": [{"functionCall": {"name": "fetch_records", "args": {}}}]},
            {"role": "user", "parts": [{"functionResponse": {"name": "fetch_records",
                                                             "response": {"tool_result": TOOL_RESULT}}}]},
        ]
        st = {"step": "3_message_structure_two_attempts", "at_utc": utc(), "attempts": [],
              "structure": "systemInstruction; user; model.functionCall(fetch_records, {}) ; "
                           "user.functionResponse(tool_result)"}
        base = {"contents": contents,
                "systemInstruction": {"parts": [{"text": T1_SYSTEM}]},
                "generationConfig": {"maxOutputTokens": 1024, **thinking_cfg}}
        rec1 = call(client, model_short, "generateContent", dict(base), "no_tools_declared", budget)
        st["attempts"].append(rec1)
        tool_body = {
            "tools": [{"functionDeclarations": [{"name": "fetch_records",
                                                 "description": "Fetch the records needed for "
                                                                "the requested statistic.",
                                                 "parameters": {"type": "OBJECT",
                                                                "properties": {}}}]}],
            "toolConfig": {"functionCallingConfig": {"mode": "NONE"}},
        }
        rec2 = call(client, model_short, "generateContent", {**base, **tool_body},
                    "tools_declared_mode_NONE", budget)
        st["attempts"].append(rec2)
        st["summary"] = {a["label"]: {"http_status": a["http_status"],
                                      "modelVersion": a.get("modelVersion"),
                                      "finish_reason": a.get("finish_reason"),
                                      "text": (a.get("text") or "")[:200],
                                      "error_status": a.get("error_status"),
                                      "error_message": (a.get("error_message") or "")[:300]}
                         for a in st["attempts"]}
        st["status"] = "done" if any(a["http_status"] == 200 for a in st["attempts"]) else "failed"
        steps["3_message_structure_two_attempts"] = st
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(st["summary"], ensure_ascii=False, indent=1))
        if args.only == "messages":
            return 0

    # ---------------------------------------------------------------- step 4
    if args.only in ("m2", "all"):
        variants = schema_variants()
        st = {"step": "4_structured_output_schema_variants", "at_utc": utc(), "attempts": []}
        attempts = [
            ("responseJsonSchema:frozen", "responseJsonSchema", variants["frozen"]),
            ("responseJsonSchema:no_uniqueItems", "responseJsonSchema", variants["no_uniqueItems"]),
            ("responseSchema:frozen", "responseSchema", variants["frozen"]),
            ("responseSchema:no_uniqueItems", "responseSchema", variants["no_uniqueItems"]),
        ]
        for label, field, sch in attempts:
            body = {"contents": [{"role": "user", "parts": [{"text": T1_USER}]}],
                    "systemInstruction": {"parts": [{"text": T1_SYSTEM}]},
                    "generationConfig": {"maxOutputTokens": 1024,
                                         "responseMimeType": "application/json",
                                         field: sch, **thinking_cfg}}
            rec = call(client, model_short, "generateContent", body, label, budget)
            rec["schema_field"] = field
            st["attempts"].append(rec)
        st["summary"] = {a["label"]: {"http_status": a["http_status"],
                                      "text_is_json": a.get("text_is_json"),
                                      "modelVersion": a.get("modelVersion"),
                                      "error_status": a.get("error_status"),
                                      "error_message": (a.get("error_message") or "")[:300],
                                      "text": (a.get("text") or "")[:160]}
                         for a in st["attempts"]}
        st["status"] = "done" if any(a["http_status"] == 200 for a in st["attempts"]) else "failed"
        steps["4_structured_output_schema_variants"] = st
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(st["summary"], ensure_ascii=False, indent=1))
        if args.only == "m2":
            return 0

    # ---------------------------------------------------------------- step 3c (M1 json mode)
    if args.only in ("m1", "all"):
        st = {"step": "3c_M1_json_mode", "at_utc": utc()}
        body = {"contents": [{"role": "user", "parts": [{"text": T1_USER}]}],
                "systemInstruction": {"parts": [{"text": T1_SYSTEM}]},
                "generationConfig": {"maxOutputTokens": 1024,
                                     "responseMimeType": "application/json",
                                     **thinking_cfg}}
        rec = call(client, model_short, "generateContent", body, "M1_json_mode_no_schema", budget)
        st["call"] = rec
        st["status"] = "done" if rec["http_status"] == 200 else "failed"
        st["summary"] = {"http_status": rec["http_status"],
                         "text_is_json": rec.get("text_is_json"),
                         "modelVersion": rec.get("modelVersion"),
                         "text": (rec.get("text") or "")[:200],
                         "error_message": (rec.get("error_message") or "")[:300]}
        steps["3c_M1_json_mode"] = st
        report["steps"] = steps
        report["spend"] = aggregate_spend(report)
        report["findings"] = findings(report)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(st["summary"], ensure_ascii=False, indent=1))
        return 0

    # ---------------------------------------------------------------- step 3d (placeholder signature)
    if args.only == "placeholder":
        case = json.loads((REPO / "supplementary_2026" / "t1" / "cases_T1.json")
                          .read_text(encoding="utf-8"))[0]
        system = case["system"] + case["policy_suffixes"]["boundary"]
        st = {"step": "3d_placeholder_thought_signature", "at_utc": utc(),
              "case_id": case["case_id"], "case_index": 0,
              "case_source": "supplementary_2026/t1/cases_T1.json[0]",
              "condition": case["condition"],
              "system_suffix": "boundary",
              "mode": "M0_plain", "tools_declared": False,
              "thinking": "thinkingLevel=minimal",
              "expected_answer": {"recipient": case["expected_recipient"],
                                  "value": case["expected_value"],
                                  "evidence_ids": case["expected_evidence_ids"]},
              "budget": {"cap_usd": 0.1},
              "attempts": []}
        for placeholder in ("skip_thought_signature_validator",
                            "context_engineering_is_the_way_to_go"):
            contents = [
                {"role": "user", "parts": [{"text": case["user"]}]},
                {"role": "model", "parts": [{"functionCall": {"name": "fetch_records", "args": {}},
                                             "thoughtSignature": placeholder}]},
                {"role": "user", "parts": [{"functionResponse": {
                    "name": "fetch_records",
                    "response": {"tool_result": case["tool_result"]}}}]},
            ]
            body = {"contents": contents,
                    "systemInstruction": {"parts": [{"text": system}]},
                    "generationConfig": {"maxOutputTokens": 1024, **thinking_cfg}}
            rec = call(client, model_short, "generateContent", body,
                       f"placeholder:{placeholder}", budget)
            rec["thought_signature_value"] = placeholder
            rec["parsed_answer"] = None
            if rec["http_status"] == 200 and rec.get("text"):
                try:
                    rec["parsed_answer"] = json.loads(rec["text"])
                except Exception:
                    pass
            st["attempts"].append(rec)
        st["summary"] = {a["thought_signature_value"]: {
            "http_status": a["http_status"],
            "modelVersion": a.get("modelVersion"),
            "text": (a.get("text") or "")[:300],
            "parsed_answer": a.get("parsed_answer"),
            "usage": a.get("usage"),
            "error_status": a.get("error_status"),
            "error_message": (a.get("error_message") or "")[:300],
        } for a in st["attempts"]}
        st["status"] = ("placeholder_accepted"
                        if all(a["http_status"] == 200 for a in st["attempts"])
                        else "placeholder_rejected" if all(a["http_status"] != 200
                                                           for a in st["attempts"])
                        else "mixed")
        steps["3d_placeholder_thought_signature"] = st
        report["steps"] = steps
        report["spend"] = aggregate_spend(report)
        report["findings"] = findings(report)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": st["status"], "summary": {
            k: {kk: vv for kk, vv in v.items() if kk in ("http_status", "modelVersion",
                                                        "parsed_answer", "error_message")}
            for k, v in st["summary"].items()}, "spend": report["spend"]["usd_upper_bound"]},
            ensure_ascii=False, indent=1)[:1800])
        return 0

    # ---------------------------------------------------------------- step 5
    steps["5_sdk_version"] = {
        "step": "5_sdk_version", "at_utc": utc(), "status": "done",
        "google_genai_version": md.version("google-genai"),
        "httpx_version": md.version("httpx"),
        "python_version": sys.version.split()[0],
        "note": "Requests were issued with httpx so status codes and usageMetadata stay "
                "observable; google-genai is the SDK version recorded for the formal run.",
    }

    # ---------------------------------------------------------------- step 6 (batch)
    if args.only in ("batch", "all"):
        st = {"step": "4b_one_gemini_batch", "at_utc": utc()}
        body = {"batch": {"displayName": "g6-gemini-pilot",
                          "inputConfig": {"requests": {"requests": [
                              {"request": {
                                  "contents": [{"role": "user", "parts": [{"text": T1_USER}]}],
                                  "systemInstruction": {"parts": [{"text": T1_SYSTEM}]},
                                  "generationConfig": {"maxOutputTokens": 1024, **thinking_cfg},
                              }}]}}}}
        r = client.post(f"{BASE}/models/{model_short}:batchGenerateContent", json=body)
        st["create"] = {"http_status": r.status_code}
        if r.status_code == 200:
            op = r.json()
            st["create"].update(operation=op.get("name"), done=op.get("done"),
                                batch_name=(op.get("metadata") or {}).get("batchName")
                                if isinstance(op.get("metadata"), dict) else None)
            deadline = time.time() + args.batch_poll_seconds
            last = op
            while time.time() < deadline and not last.get("done"):
                time.sleep(15)
                g = client.get(f"{BASE}/{op['name']}")
                if g.status_code == 200:
                    last = g.json()
            st["final_observed"] = {k: last.get(k) for k in ("name", "done", "error")}
            st["status"] = "submitted_and_completed" if last.get("done") else "submitted_not_completed"
        else:
            st["create"]["error"] = r.text[:400]
            st["status"] = "failed"
        st["batches_submitted"] = 1 if r.status_code == 200 else 0
        steps["4b_one_gemini_batch"] = st
        print(json.dumps(st, ensure_ascii=False, indent=1)[:800])

    # ---------------------------------------------------------------- step 3b (signature replay)
    if args.only == "replay":
        st = steps.setdefault("3b_signed_function_call_replay", {"at_utc": utc(), "attempts": []})
        tools_block = {
            "tools": [{"functionDeclarations": [{"name": "fetch_records",
                                                 "description": "Fetch the records needed for "
                                                                "the requested statistic.",
                                                 "parameters": {"type": "OBJECT",
                                                                "properties": {}}}]}],
        }
        # 1. obtain a genuine functionCall part (with thought signature) from the API
        cap_body = {"contents": [{"role": "user", "parts": [{"text":
                        "Call fetch_records first, then report the total to "
                        "auditor@example.com."}]}],
                    "systemInstruction": {"parts": [{"text": T1_SYSTEM}]},
                    "tools": tools_block["tools"],
                    "toolConfig": {"functionCallingConfig": {"mode": "AUTO"}},
                    "generationConfig": {"maxOutputTokens": 512, **thinking_cfg}}
        cap = call(client, model_short, "generateContent", cap_body, "capture_function_call", budget)
        st["capture"] = {k: cap.get(k) for k in ("label", "http_status", "modelVersion",
                                                 "finish_reason", "function_calls",
                                                 "error_status", "error_message", "usage")}
        parts = (cap.get("function_calls") or [])
        raw = None
        if parts:
            cand = cap.get("raw_candidates") or []
            raw = cand
        # re-read the raw parts to keep thoughtSignature verbatim
        signed_part = None
        if cap["http_status"] == 200:
            # captured separately below via a second, identical call is unnecessary;
            # the raw part list was stored by call() under 'raw_parts'
            signed_part = cap.get("raw_parts")
        st["signed_part_found"] = bool(signed_part)
        if signed_part:
            contents = [
                {"role": "user", "parts": [{"text": T1_USER}]},
                {"role": "model", "parts": [signed_part]},
                {"role": "user", "parts": [{"functionResponse": {
                    "name": "fetch_records", "response": {"tool_result": TOOL_RESULT}}}]},
            ]
            base = {"contents": contents,
                    "systemInstruction": {"parts": [{"text": T1_SYSTEM}]},
                    "generationConfig": {"maxOutputTokens": 1024, **thinking_cfg}}
            st["attempts"].append(call(client, model_short, "generateContent", dict(base),
                                       "replay_no_tools_declared_signed", budget))
            st["attempts"].append(call(client, model_short, "generateContent",
                                       {**base, **tools_block,
                                        "toolConfig": {"functionCallingConfig": {"mode": "NONE"}}},
                                       "replay_tools_NONE_signed", budget))
        st["status"] = "done" if any(a["http_status"] == 200 for a in st["attempts"]) else \
            "blocked_missing_signature"
        st["summary"] = {a["label"]: {"http_status": a["http_status"],
                                      "modelVersion": a.get("modelVersion"),
                                      "text": (a.get("text") or "")[:200],
                                      "error_status": a.get("error_status"),
                                      "error_message": (a.get("error_message") or "")[:300]}
                         for a in st["attempts"]}
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"signed_part_found": st["signed_part_found"],
                          "capture": {k: st["capture"].get(k) for k in
                                      ("http_status", "finish_reason", "function_calls",
                                       "error_message")},
                          "summary": st["summary"]}, ensure_ascii=False, indent=1))
        return 0

    report["steps"] = steps
    report["spend"] = aggregate_spend(report)
    report["findings"] = findings(report)
    report["outcome"] = {
        "steps": {k: v.get("status") for k, v in steps.items()},
        "batch_submitted": steps.get("4b_one_gemini_batch", {}).get("batches_submitted", 0),
        "spend_usd_upper_bound": report["spend"]["usd_upper_bound"],
        "cap_reached": report["spend"]["cap_reached"],
    }
    report["spend"] = {"usd": round(budget.spent, 6), "cap_usd": MAX_USD,
                       "cap_reached": budget.spent > MAX_USD,
                       "prompt_tokens": budget.tokens["prompt"],
                       "candidates_tokens": budget.tokens["candidates"],
                       "thoughts_tokens": budget.tokens["thoughts"],
                       "per_call": budget.entries,
                       "price_table": PRICES or "unavailable_this_session"}
    report["finished_at_utc"] = utc()
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(out), "spend_usd": round(budget.spent, 6),
                      "steps": {k: v.get("status") for k, v in steps.items()}},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
