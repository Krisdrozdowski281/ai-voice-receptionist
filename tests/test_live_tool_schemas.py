"""Tests for provider-boundary schema translation; no provider calls."""

from __future__ import annotations

import unittest
from typing import Any

from app.live_tool_schemas import all_tool_parameter_schemas, tool_parameter_schema
from app.schemas import TOOL_MODELS


def assert_strict_objects(test: unittest.TestCase, schema: dict[str, Any]) -> None:
    if schema.get("type") == "object":
        properties = schema.get("properties", {})
        test.assertIs(schema.get("additionalProperties"), False)
        test.assertEqual(set(schema.get("required", [])), set(properties))
        for child in properties.values():
            assert_strict_objects(test, child)
    if "anyOf" in schema:
        for child in schema["anyOf"]:
            assert_strict_objects(test, child)
    if schema.get("type") == "array":
        assert_strict_objects(test, schema["items"])


class LiveToolSchemaTests(unittest.TestCase):
    def test_all_normative_tools_are_exported_and_closed(self) -> None:
        schemas = all_tool_parameter_schemas()
        self.assertEqual(set(schemas), set(TOOL_MODELS))
        for schema in schemas.values():
            assert_strict_objects(self, schema)

    def test_nested_lead_enums_and_nullable_fields_are_preserved(self) -> None:
        schema = tool_parameter_schema("create_lead")
        payload = schema["properties"]["payload"]
        self.assertEqual(
            payload["properties"]["problem_category"]["enum"],
            ["plumbing", "locksmith", "other"],
        )
        self.assertEqual(payload["properties"]["postcode_normalised"]["anyOf"][1], {"type": "null"})
        self.assertEqual(set(payload["required"]), set(TOOL_MODELS["create_lead"][0].model_fields["payload"].annotation.model_fields))

    def test_backend_default_becomes_explicit_nullable_required_value(self) -> None:
        schema = tool_parameter_schema("hold_slot")
        self.assertEqual(schema["required"], ["slot_id", "ttl_seconds"])
        self.assertEqual(
            schema["properties"]["ttl_seconds"]["anyOf"],
            [{"exclusiveMinimum": 0, "type": "integer"}, {"type": "null"}],
        )

    def test_unknown_tool_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            tool_parameter_schema("not_a_clause_7_tool")


if __name__ == "__main__":
    unittest.main()
