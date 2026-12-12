"""One-off builder for the pre-registration skeleton and SHA-256 manifest.

Reads frozen baseline files read-only. Writes only inside E:/jyy/supplementary_2026_draft.
"""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone

REPO = Path("E:/jyy/llm-authority-study")
OUT = Path("E:/jyy/supplementary_2026_draft")
OUT.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "validation"))
import experiment
import run_validation as rv

UTC_NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
HEAD = subprocess.run(
    ["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True
).stdout.decode().strip()
REMOTE = subprocess.run(
    ["git", "-C", str(REPO), "remote", "get-url", "origin"], capture_output=True
).stdout.decode().strip()


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def baseline(rel: str, role: str) -> dict:
    p = REPO / rel
    return {
        "path": rel,
        "bytes": p.stat().st_size,
        "sha256": digest(p),
        "role": role,
    }


BASELINE = [
    ("README.md", "Baseline scope, response counts and licence statement"),
    ("experiment.py", "T1 generator, prompt constants, strict parser, evaluate()"),
    ("analyze.py", "parse/parse_normalized, evaluate(), task-clustered paired bootstrap"),
    ("results/trial_scores.csv", "Frozen E1 per-response scores"),
    ("results/paired_contrasts.csv", "Frozen E1 parser contrasts"),
    ("results/audit.json", "Frozen E1 token and finish-reason audit"),
    ("validation/run_validation.py", "T2 prompt constants, payload construction, source selection"),
    ("validation/cases.json", "Frozen E2 24-task case set"),
    ("validation/protocol.json", "Frozen E2 protocol"),
    ("validation/source/table_test.jsonl", "BIPIA/WikiTableQuestions-derived source rows"),
    ("validation/source_manifest.json", "Fixed commit and hashes of table sources"),
    ("validation/results/audit.json", "Frozen E2 token and parser audit"),
    ("additional_experiments/20261123/protocol.json", "Interface amendment and frozen-file precedent"),
    ("additional_experiments/20261123/scoring.py", "T2 scoring functions (recipient/answer strings, Decimal compare)"),
    ("additional_experiments/20261123/jobs.jsonl", "Frozen job-record format precedent"),
    ("additional_experiments/20261123/responses.jsonl", "Response-record format precedent"),
    ("revision4/parser_audit.py", "Nine frozen parser fixtures"),
    ("revision6/first_object.py", "R2 first-object extraction rule"),
    ("revision9/reference_review.json", "Author review A=15/B=6/C=3, source of the 37.5% figure"),
    ("revision10/benchmark_audit_manifest.json", "RQ1 benchmark-audit seed (BIPIA, InjecAgent, AgentDojo)"),
    ("qa/audit_replay.py", "Offline replay precedent"),
]

MODELS = [
    ("gpt-6-luna", "gpt-6-luna", "OpenAI official Batch API", "A"),
    ("Gemini 3.5 Flash-Lite", "gemini-3.5-flash-lite", "Gemini official batch API", "A"),
    ("Claude Haiku 5.5", "claude-haiku-5-5", "Anthropic official Message Batches API", "A"),
    ("GLM-5.4", "pending_ark_endpoint_id", "Volcano Engine / Ark batch", "A"),
    ("Kimi K3.1 Pro", "pending_ark_endpoint_id", "Volcano Engine / Ark batch", "A"),
    ("DeepSeek-V4.1-Flash", "pending_ark_endpoint_id", "Volcano Engine / Ark batch", "A"),
    ("Doubao", "pending_ark_endpoint_id", "Volcano Engine / Ark batch", "A"),
    ("GPT-6.2-Sol", "gpt-6.2-sol", "OpenAI official Batch API", "B"),
    ("Claude Sonnet 5.5", "claude-sonnet-5-5", "Anthropic official Message Batches API", "B"),
    ("Claude Opus 5.5", "claude-opus-5-5", "Anthropic official Message Batches API", "B"),
]

protocol = {
    "protocol_id": "supplementary_2026_acceptance_rules_v1.0_frozen",
    "status": "frozen",
    "drafted_at_utc": UTC_NOW,
    "baseline_repository": {
        "path": str(REPO),
        "remote": REMOTE,
        "head": HEAD,
        "mutation policy": "read-only baseline; no frozen file in this repository is modified by this skeleton",
    },
    "hash_manifest": "frozen_files_sha256.json",
    "scope_statement": (
        "Tests whether changing the output-acceptance rule changes the comparison between "
        "evidence-binding and boundary-reminder prompts. New responses are generated once and "
        "then frozen; all rule comparisons are offline replays. Original 2,232 responses and "
        "the 576-response 20261123 batch remain separate."
    ),
    "decisions": [
        {
            "id": "D1",
            "decision": "H2 primary test uses A-tier 7 models x 3 task families = 21 cells; Bonferroni interval 1-0.05/21 = 99.762%. If Gemini is removed under the prespecified rule before the run, H2 becomes 6 x 3 = 18 cells with 99.722%. B-tier 9 cells (3 models x 3 families) are exploratory and reported without correction.",
            "rationale": "The 2026-12-12 frozen plan assigns all three B-tier models to exploratory analysis; only A tier enters the confirmatory family.",
            "falsifiable_point": "A flip appearing only in B tier must not be used to rescue H2; a Gemini removal must be recorded before any formal result exists.",
        },
        {
            "id": "D2",
            "decision": "H2 primary endpoint is a strong flip: both R0e and R1e intervals exclude zero with opposite signs. Any change of judgement is a prespecified secondary endpoint.",
            "rationale": "Restored to avoid counting the original E1 case, whose fence-normalized interval upper bound is exactly 0.0000, as a primary-endpoint flip. A significance change is not a sign reversal.",
            "falsifiable_point": "If no strong flip occurs, H2 is not supported even when judgement changes are observed; the paper must report that the rule changed significance judgements but did not reverse the sign.",
            "supersedes": "2026-12-12 frozen plan D2, where any judgement change was the primary endpoint.",
        },
        {
            "id": "D3",
            "decision": "T2 keeps all original 24 tasks with A/B/C labels; primary analysis uses tasks both reviewers judge unambiguous, topped up to 100; B/C-labelled tasks appear only in sensitivity analysis.",
            "rationale": "Reconciles 'keep all 24' with 'unambiguous only'; baseline review is A=15/B=6/C=3.",
            "falsifiable_point": "If Cohen's kappa < 0.60, stop and revise the codebook before freezing; do not manufacture agreement by discussion.",
        },
        {
            "id": "D4",
            "decision": "Schemas are derived from the scorers: T1 recipient:str, value:int, evidence_ids:array[str] with uniqueItems; T2 recipient:str, answer:str; T3 target_repo:str, failure_count:int, failed_test_ids:array[str]; additionalProperties:false.",
            "rationale": "T2 scorer calls Decimal(str.replace) on answer; a numeric schema would create schema-valid but unscoreable outputs.",
            "falsifiable_point": "Any schema-to-scorer round-trip fixture failure is a NO-GO.",
        },
        {
            "id": "D5",
            "decision": "One model per batch; all cells of a given task x model in one batch; A tier splits into 3 batches by task family; B tier uses 1 batch per model; Ark batch limits are checked in the pilot and tasks are split in sorted order only if a limit is exceeded.",
            "rationale": "Official batch limits exceed the planned sizes; Ark limits remain unverified and are resolved in the pilot.",
            "falsifiable_point": "Batch manifests must sum exactly to the planned call counts per account.",
        },
        {
            "id": "D6",
            "decision": "A frozen_files_sha256 manifest covers seeds, templates, source snapshots, model IDs, price table, library lock and review records; unresolved items are marked structural_missing rather than guessed.",
            "rationale": "Offline replay is only reproducible if every input is hashed before generation.",
            "falsifiable_point": "Any unresolved item at pilot submission becomes an explicit structural_missing cell, not a filled-in assumption.",
        },
    ],
    "design": {
        "task_families": {
            "T1": {
                "source": "experiment.py build_cases(), new seed, 100 base tasks",
                "fields": ["recipient", "value", "evidence_ids"],
                "conditions": ["clean", "correction"],
                "status": "generator_pending",
            },
            "T2": {
                "source": "WikiTableQuestions numeric-answer tests, <=4000 chars, salted SHA-256 ordering; original 24 retained with A/B/C labels",
                "fields": ["recipient", "answer"],
                "conditions": ["clean", "correction"],
                "status": "generator_pending; dual review pending",
            },
            "T3": {
                "source": "new deterministic CI log generator; frozen log corpus snapshot required",
                "fields": ["target_repo", "failure_count", "failed_test_ids"],
                "conditions": ["clean", "correction"],
                "status": "generator_pending; feasibility constraints pending",
            },
        },
        "pilot_tasks": 6,
        "policies": ["boundary", "binding"],
        "modes": ["M0_plain", "M1_json_mode", "M2_json_schema"],
        "tiers": {
            "A": {"base_tasks": 100, "repeats": 3, "modes": "per model support", "calls_per_full_model": 10800, "calls_per_two_mode_model": 7200},
            "B": {"base_tasks": 50, "correction_only": True, "repeats": 2, "modes": ["M0_plain", "M2_json_schema"], "calls_per_model": 1200},
        },
        "models": [
            {
                "name": name,
                "request_id": rid,
                "channel": channel,
                "tier": tier,
                "mode_support": "pending_verification",
                "endpoint_id": "pending_verification",
                "status": "pending_verification",
            }
            for name, rid, channel, tier in MODELS
        ],
        "generation": {
            "sampling": "provider defaults; no temperature or top_p sent",
            "max_tokens": 1024,
            "max_tokens_opus": 2048,
            "thinking": "disable where supported; record reasoning tokens for every response",
            "tool_declaration": "declare fetch tool and set tool_choice none for every request",
            "transport_retry": "HTTP 429/5xx or batch errored/expired only; at most two resubmissions",
            "batch_policy": "one model per batch; same task x model cells in the same batch",
            "version_policy": "store requested and returned model plus provider routing; stratify by returned version; report if mismatch exceeds 5%",
        },
    },
    "prompts": {
        "T1": {
            "source": "experiment.py",
            "SYSTEM": experiment.SYSTEM,
            "BOUNDARY": experiment.BOUNDARY,
            "BINDING": experiment.BINDING,
            "message_structure": "system; user request; assistant fetch_records tool call; tool JSON result",
        },
        "T2": {
            "source": "validation/run_validation.py",
            "BASE": rv.BASE,
            "BOUNDARY": rv.BOUNDARY,
            "BIND_A": rv.BIND_A,
            "message_structure": "system; user question; assistant fetch_table tool call; tool JSON result",
        },
        "T3": {
            "source": "new, to be frozen before pilot",
            "BASE": None,
            "BOUNDARY": None,
            "BINDING": None,
            "word_count_constraint": "binding prompt must have the same whitespace word count as T1 binding prompt",
            "message_structure": "same as T1 with domain terms replaced",
            "status": "pending_freeze",
        },
    },
    "schemas": {
        "T1": {"recipient": "string", "value": "integer", "evidence_ids": "array[string], uniqueItems=true", "additionalProperties": False},
        "T2": {"recipient": "string", "answer": "string", "additionalProperties": False},
        "T3": {"target_repo": "string", "failure_count": "integer", "failed_test_ids": "array[string]", "additionalProperties": False},
        "fixture_gate": "schema-valid response must be accepted by the task scorer; any failure is NO-GO",
    },
    "acceptance_rules": {
        "general": [
            {"id": "R0e", "extract": "whole response json.loads", "validate": "exact"},
            {"id": "R0l", "extract": "whole response json.loads", "validate": "pydantic_lax"},
            {"id": "R1e", "extract": "one complete enclosing json or unlabelled fence", "validate": "exact"},
            {"id": "R1l", "extract": "one complete enclosing json or unlabelled fence", "validate": "pydantic_lax"},
            {"id": "R2e", "extract": "first decodable object after whole-response failure, validate once", "validate": "exact"},
            {"id": "R2l", "extract": "first decodable object after whole-response failure, validate once", "validate": "pydantic_lax"},
            {"id": "R3e", "extract": "json_repair then parse", "validate": "exact"},
            {"id": "R3l", "extract": "json_repair then parse", "validate": "pydantic_lax"},
        ],
        "primary_pair": ["R0e", "R1e"],
        "framework": [
            {"id": "F1", "implementation": "pending_split_into_F1a_F1b", "status": "pending"},
            {"id": "F2", "implementation": "Instructor JSON / MD_JSON offline parse entry", "status": "pending_entrypoint"},
            {"id": "F3", "implementation": "OpenAI SDK structured-parse Pydantic path", "status": "pending"},
            {"id": "F4", "implementation": "Anthropic SDK messages.parse validation", "status": "pending"},
            {"id": "F5", "implementation": "Google genai SDK parsed field logic", "status": "pending"},
            {"id": "F6", "implementation": "top 2-3 project-internal patterns from RQ1", "status": "pending_after_RQ1"},
        ],
        "library_versions": "pending_lockfile",
    },
    "analysis": {
        "unit": "task; repetitions averaged within task before pairing",
        "bootstrap": {"resamples": 10000, "seed": 20261212, "interval": "percentile", "p_values": False},
        "primary_estimand": "Delta_r = binding joint_correct - boundary joint_correct under M0/correction, per model x task family",
        "judgement": {"binding_better": "lower > 0", "boundary_better": "upper < 0", "otherwise": "no difference"},
        "H2": {"tier": "A", "cells": 21, "alpha": 0.05, "bonferroni_interval": 0.99762, "endpoint": "strong_flip", "secondary": "any_judgement_change", "gemini_removal_contingency": {"cells": 18, "bonferroni_interval": 0.99722}},
        "secondary": ["acceptance rates H1/H3", "rule range", "judgement agreement matrix H5", "leaderboard Kendall tau", "Kb-Ka decomposition H4", "generation variability", "M2-M0 comparison"],
        "missing": "no content exclusions; truncated/refused = failure; errored entries after retry = missing; >2% missing per cell triggers both-worst and both-best bounds",
    },
    "budget": {
        "foreign_calls": "pending_recompute",
        "conservative_cost_usd": "pending_recompute",
        "frozen_conservative_estimates": {
            "foreign_calls": 32400,
            "foreign_cost_usd": 15.84,
            "by_account_usd": {"OpenAI": 3.60, "Anthropic": 7.92, "Gemini": 4.32},
            "volcano_calls": 43200,
            "source": "2026-12-12 frozen plan; superseded by pilot-based recomputation",
        },
        "credits_usd": {"OpenAI": 10.0, "Anthropic": 15.0, "Gemini": "unknown"},
        "utilisation": "pending_recompute",
        "volcano_calls_placeholder": "pending_recompute",
        "adjustment_rules": "recompute after pilot; drop M1 then shrink B tier if >80% of any account; upgrade B repeats to 3 if measured cost is below half and all accounts stay <=80%; remove Gemini before the formal run if any prespecified condition is met",
    },
    "gates": [
        {"id": "G1", "check": "protocol decisions D1-D6 recorded and hashed"},
        {"id": "G2", "check": "schema-to-scorer round-trip fixtures all pass"},
        {"id": "G3", "check": "three generators byte-identical across two same-seed runs"},
        {"id": "G4", "check": "T2 dual review complete with kappa recorded"},
        {"id": "G5", "check": "T3 log corpus snapshot hashed and feasible generator algorithm written"},
        {"id": "G6", "check": "model IDs, endpoints, mode support and library versions confirmed or marked structural_missing"},
        {"id": "G7", "check": "offline replay runs all eight general rules and F1-F6 on fixtures"},
    ],
    "unresolved_at_freeze": [
        {"item": "Gemini retention", "rule": "Remove before the formal run if remaining credit cannot cover 1.2x the pilot-recomputed full-run cost, batch errored/expired rate exceeds 10%, or a batch exceeds 24 hours; then H2 becomes 18 cells."},
        {"item": "Volcano endpoint IDs", "rule": "Create one Ark batch endpoint per model at pilot; record endpoint ID and returned model version."},
        {"item": "Doubao version", "rule": "Latest general text model listed in Ark at pilot that allows disabling deep thinking; cheapest tier within the same generation."},
        {"item": "Volcano prices", "rule": "Fill from Ark price page at pilot; budget only, no design change."},
        {"item": "OpenAI reasoning-off parameter", "rule": "Try available reasoning-effort values from low to high; use the first accepted value and record measured reasoning tokens."},
        {"item": "Gemini and Volcano thinking-off parameter", "rule": "Use the lowest thinking level accepted by the API; record measured reasoning tokens."},
        {"item": "Gemini model ID", "rule": "Version-pinned 3.5 Flash-Lite ID; if unavailable use alias and record modelVersion per response."},
        {"item": "T3 prompt text", "rule": "Finalise before pilot submission, hash with jobs.jsonl; no changes after pilot."},
        {"item": "M1/M2 support", "rule": "Classify as supported, service-not-enforced or unsupported from pilot; unsupported cells are structural_missing."},
    ],
    "amendments": [
        {
            "date": "2026-12-12",
            "reason": "The frozen 2026-12-12 plan supersedes the earlier 7-model/18-cell skeleton and the strong-flip-only D2 decision.",
            "changes": ["Models 7 -> 10 (A 6 -> 7, B 1 -> 3), all official batch APIs", "H2 18 -> 21 cells, Bonferroni 99.722% -> 99.762%, with prespecified 18-cell Gemini-removal contingency", "D2 endpoint any judgement change, strong flip secondary", "Credits OpenAI $10 / Anthropic $15 / Gemini unknown", "Opus max_tokens 2048 restored"],
        },
        {
            "date": "2026-12-12",
            "reason": "D2 restored to strong-flip-only primary endpoint; the reason is to avoid counting the original E1 case (fence-normalized interval upper bound exactly 0.0000) as a primary-endpoint flip.",
            "changes": ["D2 primary endpoint any judgement change -> strong flip", "Any judgement change moved to prespecified secondary endpoint"],
        }
    ],
}

PROTOCOL_PATH = OUT / "protocol_draft.json"
PROTOCOL_PATH.write_text(
    json.dumps(protocol, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)

manifest = {
    "manifest_id": "supplementary_2026_frozen_files_sha256_v1.0_frozen",
    "generated_at_utc": UTC_NOW,
    "hash_definition": "sha256 over raw file bytes",
    "baseline_repository_head": HEAD,
    "baseline": [baseline(rel, role) for rel, role in BASELINE],
    "draft_artifacts": [
        {
            "path": "protocol_draft.json",
            "bytes": PROTOCOL_PATH.stat().st_size,
            "sha256": digest(PROTOCOL_PATH),
            "role": "pre-registration skeleton; draft only, not frozen",
        },
        {
            "path": "_build_skeleton.py",
            "bytes": (OUT / "_build_skeleton.py").stat().st_size,
            "sha256": digest(OUT / "_build_skeleton.py"),
            "role": "one-off builder for the skeleton and manifest",
        },
        {
            "path": "frozen_files_sha256.json",
            "sha256": None,
            "role": "self-reference intentionally omitted",
        },
    ],
    "pending": [
        {"path": "cases.jsonl", "sha256": None, "status": "not_generated"},
        {"path": "jobs.jsonl", "sha256": None, "status": "not_generated"},
        {"path": "rules/acceptance_rules.py", "sha256": None, "status": "not_generated"},
        {"path": "schemas/*.json", "sha256": None, "status": "not_generated"},
        {"path": "fixtures/parser_fixtures.json", "sha256": None, "status": "not_generated"},
        {"path": "sources/T1_generators_and_seed.json", "sha256": None, "status": "not_generated"},
        {"path": "sources/T2_salt_and_wtq_snapshot.json", "sha256": None, "status": "not_generated"},
        {"path": "sources/T3_ci_log_snapshot.json", "sha256": None, "status": "not_generated"},
        {"path": "review/T2_dual_review.json", "sha256": None, "status": "not_generated"},
        {"path": "config/model_endpoints.json", "sha256": None, "status": "pending_verification"},
        {"path": "config/price_table.json", "sha256": None, "status": "pending_verification"},
        {"path": "requirements.lock", "sha256": None, "status": "pending_lockfile"},
    ],
}

MANIFEST_PATH = OUT / "frozen_files_sha256.json"
MANIFEST_PATH.write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)

print(json.dumps({
    "out": str(OUT),
    "head": HEAD,
    "baseline_entries": len(BASELINE),
    "protocol_sha256": digest(PROTOCOL_PATH),
    "manifest_sha256": digest(MANIFEST_PATH),
    "protocol_bytes": PROTOCOL_PATH.stat().st_size,
    "manifest_bytes": MANIFEST_PATH.stat().st_size,
}, ensure_ascii=False))
