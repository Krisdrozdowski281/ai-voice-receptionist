"""Mock-only checks for trusted call context and disclosure evidence in TAC."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from tac.channels.voice import VoiceChannel
from tac.channels.voice.media_streams.gpt_live import (
    GPTLiveProvider,
    GPTLiveProviderConfig,
    TWILIO_AUDIO_FORMAT_FOR_GPT_LIVE,
)
from tac.models.stream import StreamStartMessage
from tac.models.voice import TwiMLRequest


def make_provider(*, welcome_instruction: str | None = None) -> GPTLiveProvider:
    config = GPTLiveProviderConfig(
        openai_api_key="sk-test-only-no-network",
        welcome_instruction=welcome_instruction,
        default_session_config={
            "model": "gpt-live-1.2",
            "audio": {"format": TWILIO_AUDIO_FORMAT_FOR_GPT_LIVE},
        },
    )
    channel = VoiceChannel(SimpleNamespace(config=SimpleNamespace()), config=config)
    assert isinstance(channel._provider, GPTLiveProvider)
    return channel._provider


class TwilioCallContextCompatibilityTests(unittest.IsolatedAsyncioTestCase):
    def test_signed_twiml_form_contains_caller_and_call_sid_start_reuses_sid(self) -> None:
        request = TwiMLRequest.from_form({
            "From": "+447700900111",
            "To": "+442000000000",
            "CallSid": "CA-test-call",
        })
        start = StreamStartMessage(
            streamSid="MZ-test-stream",
            callSid="CA-test-call",
            customParameters={},
        )
        self.assertEqual(request.call_sid, start.conversation_id)
        self.assertEqual(request.from_number, "+447700900111")
        self.assertFalse(hasattr(start, "from_number"))

    def test_provider_transcript_is_role_text_without_event_or_timing_provenance(self) -> None:
        provider = make_provider()
        session = SimpleNamespace(metadata={"transcript": []})
        provider.channel._conversations["CA-test-call"] = session
        provider._append_transcript_delta(
            session, "user", {"event_id": "ev1", "delta": "caller said "}
        )
        provider._append_transcript_delta(
            session, "user", {"event_id": "ev2", "delta": "this"}
        )
        self.assertEqual(
            provider.get_transcript("CA-test-call"),
            [{"role": "user", "text": "caller said this"}],
        )
        self.assertNotIn("event_id", provider.get_transcript("CA-test-call")[0])

    async def test_instruction_and_audio_frame_do_not_prove_playback(self) -> None:
        provider = make_provider(welcome_instruction="Approved wording supplied by test")
        session = SimpleNamespace(metadata={"stream_sid": "MZ-test-stream"})
        model_send = AsyncMock()
        twilio_send = AsyncMock()
        provider._model_send = model_send
        provider._twilio_send = twilio_send

        await provider._dispatch_model_event(
            "CA-test-call", session, {"type": "session.started", "session": {}}
        )
        model_send.assert_awaited_once()
        self.assertEqual(twilio_send.await_count, 0)

        await provider._dispatch_model_event(
            "CA-test-call", session, {"type": "session.output_audio.delta", "delta": "audio"}
        )
        self.assertEqual(twilio_send.await_count, 1)
        sent = twilio_send.await_args.args[1]
        self.assertEqual(sent["event"], "media")
        self.assertNotEqual(sent["event"], "mark")


if __name__ == "__main__":
    unittest.main()
