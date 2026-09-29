"""Backend Redis adapter for ephemeral problem state (clauses 6.3 and 8.5).

The client is supplied by the host. No Redis driver or network connection is
created here. An atomic Lua append prevents a concurrent routine utterance
from downgrading a deterministic emergency. TTL refresh is 24h after activity.
"""

import json

from app.backend_tools import ProblemRecord
from app.schemas import SafetyStatus


_APPEND = """
local raw = redis.call('GET', KEYS[1])
if not raw then return false end
local record = cjson.decode(raw)
table.insert(record.utterances, ARGV[1])
record.priority = record.priority == true or cjson.decode(ARGV[5]) == true
if record.status ~= 'emergency' then
    record.status = ARGV[2]
    record.script_id = cjson.decode(ARGV[3])
end
local updated = cjson.encode(record)
redis.call('SET', KEYS[1], updated, 'EX', ARGV[4])
return updated
"""


class RedisProblemStore:
    def __init__(self, client, business_id: str) -> None:
        if not business_id.strip():
            raise ValueError("business_id must not be blank")
        self.client = client
        # Encode boundaries so different business identifiers cannot collide.
        self.prefix = "voice:problem:" + business_id.encode().hex() + ":"

    def _key(self, problem_id: str) -> str:
        return self.prefix + problem_id.encode().hex()

    @staticmethod
    def _decode(raw) -> ProblemRecord | None:
        if not raw:
            return None
        value = json.loads(raw)
        return ProblemRecord(value["session_id"], tuple(value["utterances"]),
                             SafetyStatus(value["status"]), value["script_id"], value.get("priority", False))

    async def save(self, problem_id: str, record: ProblemRecord) -> None:
        encoded = json.dumps({"session_id": record.session_id, "utterances": record.utterances,
                              "status": record.status.value, "script_id": record.script_id, "priority": record.priority})
        if not await self.client.set(self._key(problem_id), encoded, ex=86400, nx=True):
            raise ValueError("problem identifier already exists")

    async def load(self, problem_id: str) -> ProblemRecord | None:
        return self._decode(await self.client.get(self._key(problem_id)))

    async def append(self, problem_id: str, utterance: str, status: SafetyStatus,
                     script_id: str | None, *, priority: bool = False) -> ProblemRecord | None:
        raw = await self.client.eval(_APPEND, 1, self._key(problem_id), utterance,
                                     status.value, json.dumps(script_id), 86400, json.dumps(priority))
        return self._decode(raw)
