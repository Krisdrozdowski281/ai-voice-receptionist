"""Provider-schema translation layer for Stage 3 (Architecture clauses 7, 7.1, 10).

This module derives strict GPT-Live function parameter schemas from the
backend's normative Pydantic request models. It does not execute tools or
configure a provider. Backend validation remains authoritative.
"""

from __future__ import annotations

from typing import Any

from app.schemas import TOOL_MODELS


_SUPPORTED_SCHEMA_KEYS = {
    "type", "enum", "anyOf", "properties", "required", "additionalProperties",
    "items", "format", "pattern", "minimum", "maximum", "exclusiveMinimum",
    "exclusiveMaximum", "multipleOf", "minItems", "maxItems", "description",
}


def _resolve_refs(node: Any, definitions: dict[str, Any], stack: tuple[str, ...] = ()) -> Any:
    if isinstance(node, list):
        return [_resolve_refs(item, definitions, stack) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        ref = node["$ref"]
        prefix = "#/$defs/"
        if not isinstance(ref, str) or not ref.startswith(prefix):
            raise ValueError(f"unsupported JSON Schema reference: {ref!r}")
        name = ref[len(prefix):]
        if name not in definitions or name in stack:
            raise ValueError(f"missing or recursive JSON Schema definition: {name}")
        resolved = _resolve_refs(definitions[name], definitions, (*stack, name))
        siblings = {key: value for key, value in node.items() if key != "$ref"}
        if siblings:
            resolved.update(_resolve_refs(siblings, definitions, stack))
        return resolved
    return {key: _resolve_refs(value, definitions, stack) for key, value in node.items() if key != "$defs"}


def _strict_schema(node: dict[str, Any]) -> dict[str, Any]:
    """Apply GPT-Live strict function-schema requirements to one schema node."""
    if "const" in node:
        node["enum"] = [node.pop("const")]
    node = {key: value for key, value in node.items() if key in _SUPPORTED_SCHEMA_KEYS}
    if node.get("type") == "object":
        properties = node.get("properties", {})
        if not isinstance(properties, dict):
            raise ValueError("object schema properties must be a mapping")
        original_required = set(node.get("required", []))
        normalized: dict[str, Any] = {}
        for name, child in properties.items():
            child_schema = _strict_schema(child)
            if name not in original_required and not _allows_null(child_schema):
                child_schema = {"anyOf": [child_schema, {"type": "null"}]}
            normalized[name] = child_schema
        node["properties"] = normalized
        node["required"] = list(properties)
        node["additionalProperties"] = False
    elif "anyOf" in node:
        node["anyOf"] = [_strict_schema(branch) for branch in node["anyOf"]]
    elif node.get("type") == "array" and isinstance(node.get("items"), dict):
        node["items"] = _strict_schema(node["items"])
    return node


def _allows_null(schema: dict[str, Any]) -> bool:
    if schema.get("type") == "null" or isinstance(schema.get("type"), list) and "null" in schema["type"]:
        return True
    return any(_allows_null(branch) for branch in schema.get("anyOf", []))


def tool_parameter_schema(tool_name: str) -> dict[str, Any]:
    """Return one provider-compatible strict parameter schema for a clause-7 tool."""
    try:
        request_model = TOOL_MODELS[tool_name][0]
    except KeyError as exc:
        raise ValueError(f"unknown clause-7 tool: {tool_name}") from exc
    raw = request_model.model_json_schema(mode="validation")
    definitions = raw.get("$defs", {})
    resolved = _resolve_refs({key: value for key, value in raw.items() if key != "$defs"}, definitions)
    return _strict_schema(resolved)


def all_tool_parameter_schemas() -> dict[str, dict[str, Any]]:
    """Return a fresh mapping of all normative tool names to strict schemas."""
    return {name: tool_parameter_schema(name) for name in TOOL_MODELS}
