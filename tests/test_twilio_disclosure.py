"""Tests for deterministic pre-stream disclosure TwiML; no provider calls."""

from __future__ import annotations

import unittest
import xml.etree.ElementTree as ET

from app.twilio_disclosure import build_disclosure_then_stream_twiml


class TwilioDisclosureTwimlTests(unittest.TestCase):
    def test_say_precedes_bidirectional_stream_and_preserves_external_text(self) -> None:
        text = 'This is a test assistant for "Example & Sons".'
        xml = build_disclosure_then_stream_twiml(
            text, "wss://voice.example.test/twilio/media-stream"
        )
        root = ET.fromstring(xml)
        self.assertEqual(root.tag, "Response")
        self.assertEqual([child.tag for child in root], ["Say", "Connect"])
        self.assertEqual(root.findtext("Say"), text)
        self.assertEqual(
            root.find("Connect/Stream").attrib["url"],
            "wss://voice.example.test/twilio/media-stream",
        )

    def test_blank_text_and_non_secure_or_ambiguous_websocket_urls_are_rejected(self) -> None:
        for text, url in (
            (" \n", "wss://voice.example.test/stream"),
            ("Test disclosure", "ws://voice.example.test/stream"),
            ("Test disclosure", "wss://user:pass@voice.example.test/stream"),
            ("Test disclosure", "wss://voice.example.test/stream?token=secret"),
            ("Test disclosure", "wss://voice.example.test/stream#fragment"),
        ):
            with self.subTest(text=text, url=url), self.assertRaises(ValueError):
                build_disclosure_then_stream_twiml(text, url)


if __name__ == "__main__":
    unittest.main()
