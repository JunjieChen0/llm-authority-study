"""G7 framework parsers F1-F5, offline only.

Every entry point below is a library-internal, network-free function that
consumes a response object we construct ourselves. No client is created, no
API key is read, no request is issued.

Entry points, recorded verbatim in the G7 report:
  F1a  langchain_core.output_parsers.json.JsonOutputParser.parse
  F1b  langchain_core.output_parsers.pydantic.PydanticOutputParser.parse
  F2   instructor.v2.core.response.process_response
       (Mode.JSON -> OpenAIMDJSONHandler sibling OpenAIJSONHandler.parse_response;
        Mode.MD_JSON -> instructor.v2.core.json.extract_json_from_codeblock then
        model_validate_json)
  F3   openai.lib._parsing._completions.parse_chat_completion
       -> maybe_parse_content -> _parse_content -> openai._compat.model_parse_json
  F4   anthropic.lib._parse._response.parse_response
       -> parse_text -> pydantic.TypeAdapter(output_format).validate_json
  F5   google.genai.types.GenerateContentResponse._from_response
       (sets .parsed via model_validate_json when config.response_schema is a
        pydantic model)
  F6   structural_missing: "RQ1 project-internal pattern not yet produced"

Acceptance semantics per framework (recorded in the report):
  A framework column reports the framework's OWN native outcome. For F1a the
  native contract stops at JSON extraction (JsonOutputParser does not validate a
  model), so its column is recorded as native_accept plus derived
  conforms_exact / conforms_lax diagnostics. F1b/F2/F3/F4/F5 validate a pydantic
  model natively and their column is the native validation result.
"""

from __future__ import annotations

import importlib.metadata as md
from typing import Any, Callable

FRAMEWORK_IDS = ("F1a", "F1b", "F2", "F3", "F4", "F5", "F6")

FRAMEWORK_META: dict[str, dict[str, Any]] = {
    "F1a": {
        "library": "langchain-core",
        "module": "langchain_core.output_parsers.json",
        "function": "JsonOutputParser.parse",
        "distribution": "langchain-core",
    },
    "F1b": {
        "library": "langchain-core",
        "module": "langchain_core.output_parsers.pydantic",
        "function": "PydanticOutputParser.parse",
        "distribution": "langchain-core",
    },
    "F2": {
        "library": "instructor",
        "module": "instructor.v2.core.response",
        "function": "process_response",
        "modes": {
            "JSON": "Mode.JSON -> instructor.v2.providers.openai.handlers.OpenAIJSONHandler.parse_response"
                    " -> response_model.model_validate_json(text)",
            "MD_JSON": "Mode.MD_JSON -> instructor.v2.providers.openai.handlers.OpenAIMDJSONHandler.parse_response"
                       " -> instructor.v2.core.json.extract_json_from_codeblock(text)"
                       " -> response_model.model_validate_json(json_str)",
        },
        "distribution": "instructor",
    },
    "F3": {
        "library": "openai",
        "module": "openai.lib._parsing._completions",
        "function": "parse_chat_completion",
        "distribution": "openai",
    },
    "F4": {
        "library": "anthropic",
        "module": "anthropic.lib._parse._response",
        "function": "parse_response",
        "distribution": "anthropic",
    },
    "F5": {
        "library": "google-genai",
        "module": "google.genai.types",
        "function": "GenerateContentResponse._from_response",
        "distribution": "google-genai",
    },
    "F6": {
        "library": None,
        "module": None,
        "function": None,
        "structural_missing": "RQ1 project-internal writing pattern has not been produced yet",
        "distribution": None,
    },
}


def versions() -> dict[str, str]:
    out = {}
    for dist in ("langchain-core", "instructor", "openai", "anthropic", "google-genai",
                 "pydantic", "jsonschema", "json-repair"):
        try:
            out[dist] = md.version(dist)
        except md.PackageNotFoundError:  # pragma: no cover
            out[dist] = "missing"
    return out


# ---------------------------------------------------------------- response objects

_CHAT_COMPLETION_CACHE: dict[str, Any] = {}


def openai_chat_completion(text: str) -> Any:
    """Minimal real ChatCompletion carrying `text` as the assistant message."""
    from openai.types.chat import ChatCompletion, ChatCompletionMessage
    from openai.types.chat.chat_completion import Choice

    return ChatCompletion(
        id="chatcmpl-replay-offline",
        object="chat.completion",
        created=0,
        model="offline-replay",
        choices=[
            Choice(
                index=0,
                finish_reason="stop",
                message=ChatCompletionMessage(role="assistant", content=text),
            )
        ],
    )


def anthropic_message(text: str) -> Any:
    from anthropic.types import Message, TextBlock, Usage

    return Message(
        id="msg_replay_offline",
        type="message",
        role="assistant",
        model="offline-replay",
        content=[TextBlock(type="text", text=text)],
        stop_reason="end_turn",
        stop_sequence=None,
        usage=Usage(input_tokens=1, output_tokens=1),
    )


def genai_response_dict(text: str) -> dict[str, Any]:
    """Shape consumed by GenerateContentResponse._from_response."""
    return {
        "candidates": [
            {
                "content": {"role": "model", "parts": [{"text": text}]},
                "finish_reason": "STOP",
                "index": 0,
            }
        ]
    }


# ---------------------------------------------------------------- runners


def _f1a(text: str, family: str) -> dict[str, Any]:
    from langchain_core.output_parsers.json import JsonOutputParser

    parser = JsonOutputParser()
    out = parser.parse(_clean_text(text))
    return {"native_accept": isinstance(out, dict), "value": out}


def _f1b(text: str, family: str) -> dict[str, Any]:
    from langchain_core.output_parsers.pydantic import PydanticOutputParser

    from rules import MODELS

    parser = PydanticOutputParser(pydantic_object=MODELS[family]["l"])
    obj = parser.parse(_clean_text(text))
    return {"native_accept": True, "value": obj.model_dump()}


def _f2(text: str, family: str, mode_name: str) -> dict[str, Any]:
    from instructor.mode import Mode
    from instructor.v2.core.response import process_response

    from rules import MODELS

    mode = getattr(Mode, mode_name)
    obj = process_response(
        response=openai_chat_completion(text),
        response_model=MODELS[family]["l"],
        stream=False,
        mode=mode,
    )
    return {"native_accept": obj is not None,
            "value": obj.model_dump() if obj is not None else None}


def _f3(text: str, family: str) -> dict[str, Any]:
    from openai.lib._parsing._completions import parse_chat_completion

    from rules import MODELS

    parsed = parse_chat_completion(
        response_format=MODELS[family]["l"],
        input_tools=[],
        chat_completion=openai_chat_completion(text),
    )
    value = parsed.choices[0].message.parsed
    return {"native_accept": value is not None,
            "value": value.model_dump() if value is not None else None}


def _f4(text: str, family: str) -> dict[str, Any]:
    from anthropic.lib._parse._response import parse_response

    from rules import MODELS

    parsed = parse_response(output_format=MODELS[family]["l"],
                            response=anthropic_message(text))
    block = parsed.content[0]
    value = getattr(block, "parsed_output", None)
    return {"native_accept": value is not None,
            "value": value.model_dump() if value is not None else None}


def _f5(text: str, family: str) -> dict[str, Any]:
    from google.genai.types import GenerateContentResponse

    from rules import MODELS

    resp = GenerateContentResponse._from_response(
        response=genai_response_dict(text),
        kwargs={"config": {"response_schema": MODELS[family]["l"]}},
    )
    value = resp.parsed
    dumped = None
    if isinstance(value, dict):
        dumped = value
    elif value is not None and hasattr(value, "model_dump"):
        dumped = value.model_dump()
    return {"native_accept": value is not None, "value": dumped}


_RUNNERS: dict[str, Callable[[str, str], dict[str, Any]]] = {
    "F1a": _f1a,
    "F1b": _f1b,
    "F2_JSON": lambda t, f: _f2(t, f, "JSON"),
    "F2_MD_JSON": lambda t, f: _f2(t, f, "MD_JSON"),
    "F3": _f3,
    "F4": _f4,
    "F5": _f5,
}

# Columns reported in the matrix (F2 is reported per mode).
FRAMEWORK_COLUMNS = ("F1a", "F1b", "F2_JSON", "F2_MD_JSON", "F3", "F4", "F5")


def _clean_text(text: str) -> str:
    """The response string as transported: no BOM stripping.

    JsonOutputParser itself strips whitespace/backticks and unwraps one fence,
    so no preprocessing is applied here either.
    """
    return text


def apply_framework(column: str, text: str, family: str) -> dict[str, Any]:
    runner = _RUNNERS[column]
    try:
        out = runner(text, family)
        return {"accepted": bool(out["native_accept"]), "value": out.get("value"),
                "error": None}
    except Exception as exc:  # the framework's own rejection, recorded not raised
        return {"accepted": False, "value": None,
                "error": f"{type(exc).__name__}: {str(exc)[:200]}"}


def apply_all_frameworks(text: str, family: str) -> dict[str, dict[str, Any]]:
    return {col: apply_framework(col, text, family) for col in FRAMEWORK_COLUMNS}


def structural_missing_list() -> list[dict[str, Any]]:
    return [
        {
            "id": "F6",
            "status": "structural_missing",
            "reason": FRAMEWORK_META["F6"]["structural_missing"],
        }
    ]
