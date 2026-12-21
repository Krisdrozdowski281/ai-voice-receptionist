"""Mock-only runtime compatibility for Twilio Agent Connect's GPT-Live path."""

from __future__ import annotations

import importlib.metadata
import json
import unittest
from types import SimpleNamespace

from tac.channels.voice import VoiceChannel
from tac.channels.voice.media_streams.gpt_live import (
    GPTLiveProvider,
    GPTLiveProviderConfig,
    TWILIO_AUDIO_FORMAT_FOR_GPT_LIVE,
)
from tac.tools import function_tool


class TwilioAgentConnectCompatibilityTests(unittest.IsolatedAsyncioTestCase):
    def test_installed_sdk_version_and_public_gpt_live_provider_selection(self) -> None:
        version = tuple(
            int(part) for part in importlib.metadata.version("twilio-agent-connect").split(".")[:2]
        )
        self.assertGreaterEqual(version, (2, 4))
        self.assertEqual(TWILIO_AUDIO_FORMAT_FOR_GPT_LIVE, {"type": "audio/pcmu", "rate": 8000})

        session_config = {
            "model": "gpt-live-1.2",
            "audio": {"format": TWILIO_AUDIO_FORMAT_FOR_GPT_LIVE},
        }
        config = GPTLiveProviderConfig(
            # Placeholder only: provider construction does not connect to OpenAI.
            openai_api_key="sk-test-only-no-network",
            default_session_config=session_config,
        )
        channel = VoiceChannel(SimpleNamespace(config=SimpleNamespace()), config=config)

        self.assertIsInstance(channel._provider, GPTLiveProvider)
        self.assertEqual(channel._provider.config.default_session_config, session_config)

    async def test_configured_tool_is_dispatched_through_tac_tool_wrapper(self) -> None:
        calls: list[dict[str, str]] = []

        @function_tool(name="backend_probe", description="Mock-only backend dispatch probe")
        async def backend_probe(value: str) -> dict[str, str]:
            calls.append({"value": value})
            return {"accepted": value}

        session_config = {
            "model": "gpt-live-1.2",
            "audio": {"format": TWILIO_AUDIO_FORMAT_FOR_GPT_LIVE},
        }
        config = GPTLiveProviderConfig(
            openai_api_key="sk-test-only-no-network",
            tools=[backend_probe],
            default_session_config=session_config,
        )
        channel = VoiceChannel(SimpleNamespace(config=SimpleNamespace()), config=config)

        result = await channel._provider._run_tool_call(
            "conversation_mock", "backend_probe", json.dumps({"value": "ok"})
        )

        self.assertEqual(calls, [{"value": "ok"}])
        self.assertEqual(result, {"accepted": "ok"})


if __name__ == "__main__":
    unittest.main()
