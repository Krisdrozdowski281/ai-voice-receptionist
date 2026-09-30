"""Twilio TwiML pre-stream disclosure helper (Architecture clauses 6, 8 and 9).

This transport utility accepts approved wording as input and emits TwiML only;
it does not own business text, authentication, session setup, or call handling.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from twilio.twiml.voice_response import VoiceResponse


def build_disclosure_then_stream_twiml(disclosure_text: str, websocket_url: str) -> str:
    """Return TwiML that speaks disclosure before starting bidirectional media."""
    if not isinstance(disclosure_text, str) or not disclosure_text.strip():
        raise ValueError("disclosure_text must be a nonblank string")
    if not isinstance(websocket_url, str) or not websocket_url.strip():
        raise ValueError("websocket_url must be a nonblank string")

    parsed = urlsplit(websocket_url)
    if (
        parsed.scheme != "wss"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("websocket_url must be an absolute wss URL without query or fragment")

    response = VoiceResponse()
    response.say(disclosure_text)
    response.connect().stream(url=websocket_url)
    return str(response)

