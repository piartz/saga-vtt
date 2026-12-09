"""Validate incoming command envelopes and payloads against ``schemas/protocol.json``.

Generated TypedDicts only describe shapes for type checkers; this module checks the JSON that
actually arrives. It supports the subset of JSON Schema the protocol uses: ``type``,
``properties``/``required``/``additionalProperties: false``, ``items``, ``enum``,
``minimum``/``maximum``, ``minItems``/``maxItems``, ``oneOf``, and local ``$ref``.
Booleans are never integers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.protocol_generated import PROTOCOL_SCHEMA

ENVELOPE_FIELDS = frozenset({"kind", "type", "payload", "client_msg_id", "expected_state_version"})
COMMAND_SCHEMAS: dict[str, Any] = PROTOCOL_SCHEMA["commands"]
_DEFINITIONS: dict[str, Any] = PROTOCOL_SCHEMA["definitions"]


@dataclass(frozen=True)
class Envelope:
    type: str
    payload: dict[str, Any] = field(default_factory=dict)
    client_msg_id: str | None = None
    expected_state_version: int | None = None


@dataclass(frozen=True)
class EnvelopeError:
    message: str
    client_msg_id: str | None = None
    code: str = "invalid_envelope"


def schema_error(value: Any, schema: dict[str, Any], path: str) -> str | None:
    """The first way ``value`` breaks ``schema``, or None if it conforms."""
    if "$ref" in schema:
        return schema_error(value, _DEFINITIONS[schema["$ref"].rsplit("/", 1)[-1]], path)
    if "oneOf" in schema:
        if any(schema_error(value, option, path) is None for option in schema["oneOf"]):
            return None
        return f"{path} does not match any allowed shape"

    expected = schema.get("type")
    if expected is not None and not _has_type(value, expected):
        return f"{path} must be {_TYPE_NAMES.get(expected, expected)}"
    if "enum" in schema and value not in schema["enum"]:
        allowed = ", ".join(str(v) for v in schema["enum"])
        return f"{path} must be one of: {allowed}"
    if "minimum" in schema and value < schema["minimum"]:
        return f"{path} must be at least {schema['minimum']}"
    if "maximum" in schema and value > schema["maximum"]:
        return f"{path} must be at most {schema['maximum']}"

    if expected == "array":
        if "minItems" in schema and len(value) < schema["minItems"]:
            return f"{path} must have at least {schema['minItems']} items"
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            return f"{path} must have at most {schema['maxItems']} items"
        for index, item in enumerate(value):
            problem = schema_error(item, schema.get("items", {}), f"{path}[{index}]")
            if problem is not None:
                return problem
    if expected == "object":
        properties = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                return f"{path}.{key} is required"
        for key, item in value.items():
            if key not in properties:
                if schema.get("additionalProperties", True) is False:
                    return f"{path}.{key} is not allowed"
                continue
            problem = schema_error(item, properties[key], f"{path}.{key}")
            if problem is not None:
                return problem
    return None


_TYPE_NAMES = {
    "object": "an object",
    "array": "an array",
    "string": "a string",
    "integer": "an integer",
    "number": "a number",
    "boolean": "a boolean",
    "null": "null",
}


def _has_type(value: Any, expected: str) -> bool:
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return {
        "object": isinstance(value, dict),
        "array": isinstance(value, list),
        "string": isinstance(value, str),
        "boolean": isinstance(value, bool),
        "null": value is None,
    }.get(expected, True)


def parse_envelope(data: Any) -> Envelope | EnvelopeError:
    """Check the envelope shape and, for commands in the schema, the payload."""
    if not isinstance(data, dict):
        return EnvelopeError("Envelope must be a JSON object.")
    msg_id = data.get("client_msg_id")
    if msg_id is not None and not isinstance(msg_id, str):
        return EnvelopeError("client_msg_id must be a string.")
    if data.get("kind") != "COMMAND":
        return EnvelopeError("Envelope kind must be COMMAND.", msg_id)
    unknown = sorted(set(data) - ENVELOPE_FIELDS)
    if unknown:
        return EnvelopeError(f"Unknown envelope field: {', '.join(unknown)}.", msg_id)
    command_type = data.get("type")
    if not isinstance(command_type, str) or not command_type:
        return EnvelopeError("Envelope type must be a non-empty string.", msg_id)
    version = data.get("expected_state_version")
    if version is not None and not (
        isinstance(version, int) and not isinstance(version, bool) and version >= 0
    ):
        return EnvelopeError("expected_state_version must be a non-negative integer.", msg_id)
    payload = data.get("payload", {})
    if not isinstance(payload, dict):
        return EnvelopeError("Command payload must be an object.", msg_id)

    command_schema = COMMAND_SCHEMAS.get(command_type)
    if command_schema is not None:
        problem = schema_error(payload, command_schema["payload"], "payload")
        if problem is not None:
            return EnvelopeError(f"Invalid {command_type}: {problem}.", msg_id, "invalid_payload")
    return Envelope(command_type, payload, msg_id, version)
