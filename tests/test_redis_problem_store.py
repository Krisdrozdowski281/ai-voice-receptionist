"""Redis-client contract tests; live Redis/Lua execution remains an integration gate."""

import json
import unittest
from unittest.mock import AsyncMock

from app.backend_tools import ProblemRecord
from app.redis_problem_store import RedisProblemStore
from app.schemas import SafetyStatus


class RedisProblemTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.client = AsyncMock()
        self.store = RedisProblemStore(self.client, "business")

    async def test_new_problem_is_saved_once_with_ttl(self):
        self.client.set.return_value = True
        record = ProblemRecord("s", ("  tap  ",), SafetyStatus.UNKNOWN, None)
        await self.store.save("p", record)
        args, kwargs = self.client.set.call_args
        self.assertEqual(json.loads(args[1])["utterances"], ["  tap  "])
        self.assertEqual(kwargs, {"ex": 86400, "nx": True})

    async def test_replacing_existing_record_is_rejected(self):
        self.client.set.return_value = False
        with self.assertRaises(ValueError):
            await self.store.save("p", ProblemRecord("s", ("tap",), SafetyStatus.UNKNOWN, None))

    async def test_expired_problem_returns_none(self):
        self.client.get.return_value = None
        self.assertIsNone(await self.store.load("missing"))

    async def test_append_uses_one_atomic_script_and_decodes_emergency(self):
        self.client.eval.return_value = json.dumps({
            "session_id": "s", "utterances": ["gas smell", "tap"],
            "status": "emergency", "script_id": "gas_emergency",
        })
        result = await self.store.append("p", "tap", SafetyStatus.SAFE, None)
        self.assertIs(result.status, SafetyStatus.EMERGENCY)
        self.assertEqual(result.script_id, "gas_emergency")
        args = self.client.eval.call_args.args
        self.assertEqual(args[1], 1)
        self.assertEqual(args[-5:], ("tap", "safe", "null", 86400, "false"))

    async def test_business_key_boundaries_cannot_collide(self):
        other = RedisProblemStore(self.client, "business:problem")
        self.assertNotEqual(self.store._key("problem:p"), other._key("p"))
