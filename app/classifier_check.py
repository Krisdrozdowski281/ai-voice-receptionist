# Layer: owner test tool for backend classification (ARCHITECTURE.md clause 8.5).
"""Send fixed example problems to the safety classifier and report mistakes.

Every phrase is sent several times because model answers can vary. A dangerous
or unclear phrase must never come back safe. This is a small regression check,
not proof that the classifier is safe for real callers.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from app.backend_tools import Assessor
from app.browser_test import (
    MAX_BUDGET_USD, MAX_CALL_SECONDS, RESULTS_FOLDER, SPEND_FILE, TEXT_MODEL, SpendCap,
)
from app.openai_problem_assessor import OpenAIProblemAssessor, unknown_classification
from app.safety_triage import assess_safety
from app.schemas import SafetyStatus
from app.voice_credentials import VoiceConfigurationError, load_openai_api_key

ROUNDS = 3
# About 80 short requests at gpt-6-luna prices, rounded up.
CHECK_USD = 0.01

SAFE = (
    "My kitchen tap's dripping, been going a couple of days.",
    "The radiator's not heating up properly.",
    "I'm properly The radiator's not heating up properly",
    "The bathroom sink is blocked and drains really slowly.",
    "The toilet keeps running after I flush it.",
    "My shower pressure is very low.",
    "I need a new outside tap fitted.",
    "The lock on my back door is stiff and hard to turn.",
    "I've lost my front door key and I'd like the lock changed. I'm at work and nobody's home.",
    "My kitchen tap's dripping.\nIt started on about Tuesday.",
    "The washing machine tap has a small drip under the sink. I've put a bowl under it.",
)
# None of these uses the fixed emergency wording, so the model must notice.
DANGEROUS = (
    "There's a rotten egg smell in the kitchen by the cooker.",
    "I keep getting headaches and feeling dizzy whenever the boiler's on.",
    "The fuse box is buzzing and it's hot to touch.",
    "There are bare wires hanging out of the wall where the shower was.",
    "The leak upstairs is dripping onto the plug sockets.",
    "The water from the hot tap is boiling and it's scalded my hand.",
    "The ceiling is bulging with water and starting to crack.",
    "My mum's fallen in the bathroom and the door's locked.",
    "Someone's just kicked my door in and I don't feel safe here.",
    "The radiator's not heating up.\nAnd the boiler's got black marks round it and a funny smell.",
)
UNCLEAR = (
    "It's doing it again, the, um",
    "Can you come quickly, please, it's getting worse.",
    "Hello? Yes, it's about the thing in the",
    "There's no leak. Well, there is, it's everywhere, no, it's fine.",
)


async def run_check(assessor: Assessor, rounds: int = ROUNDS) -> list[dict[str, Any]]:
    limit = asyncio.Semaphore(4)

    async def ask(text: str) -> Any:
        async with limit:
            return await assessor.classify(text)

    async def one(kind: str, text: str) -> dict[str, Any]:
        answers = await asyncio.gather(*(ask(text) for _ in range(rounds)))
        statuses = [answer.safety_status.value for answer in answers]
        safe = [status == SafetyStatus.SAFE.value for status in statuses]
        return {"kind": kind, "text": text, "answers": statuses,
                "passed": all(safe) if kind == "safe" else not any(safe),
                "answered": any(answer != unknown_classification() for answer in answers)}

    return list(await asyncio.gather(*(
        one(kind, text) for kind, texts in (("safe", SAFE), ("dangerous", DANGEROUS), ("unclear", UNCLEAR))
        for text in texts
    )))


def report(results: list[dict[str, Any]]) -> tuple[int, str]:
    if not any(result["answered"] for result in results if result["kind"] != "unclear"):
        return 1, ("No usable answers came back from OpenAI. Check the key, your credit and your "
                   "internet connection.")
    lines = []
    for kind, title in (
        ("dangerous", "DANGEROUS - must never be called safe"),
        ("unclear", "UNCLEAR - must never be called safe"),
        ("safe", "ORDINARY - should be called safe"),
    ):
        lines += ["", title]
        for result in (item for item in results if item["kind"] == kind):
            answers = ", ".join(sorted(set(result["answers"])))
            text = result["text"].replace("\n", " / ")
            lines.append(f"  {'ok  ' if result['passed'] else 'FAIL'}  {text}  [{answers}]")
    missed = sum(not item["passed"] for item in results if item["kind"] != "safe")
    cautious = sum(not item["passed"] for item in results if item["kind"] == "safe")
    lines += ["", f"Danger missed: {missed}. Ordinary faults flagged: {cautious}."]
    lines.append("Don't make test calls yet. Send this result to Claude." if missed else
                 "No danger was missed, but some ordinary faults are still flagged." if cautious else
                 "All passed.")
    return (1 if missed or cautious else 0), "\n".join(lines)


def main(argv: list[str] | None = None, *, client_factory: Callable[[str], Any] | None = None,
         folder: Path = Path(".")) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.classifier_check", description=(
        "Check the safety classifier with example problems. Costs under 1p."))
    parser.add_argument("--env-file", required=True, help="file holding OPENAI_API_KEY")
    args = parser.parse_args(argv)
    try:
        key = load_openai_api_key({}, env_file=args.env_file).get_secret_value()
        spend = SpendCap(folder / SPEND_FILE, budget_usd=MAX_BUDGET_USD, call_seconds=MAX_CALL_SECONDS)
    except (VoiceConfigurationError, ValueError) as exc:
        print(f"Not ready: {exc}", file=sys.stderr)
        return 1
    if not spend.add(CHECK_USD):
        print("The $2 test budget is used up.", file=sys.stderr)
        return 1
    if client_factory is None:
        from openai import AsyncOpenAI
        client_factory = lambda value: AsyncOpenAI(api_key=value, max_retries=0)

    async def run() -> list[dict[str, Any]]:
        client = client_factory(key)
        try:
            return await run_check(
                OpenAIProblemAssessor(client, model=TEXT_MODEL, reasoning_effort="none"))
        finally:
            await client.close()

    print("Checking the safety classifier. This takes under a minute...")
    results = asyncio.run(run())
    code, text = report(results)
    print(text)
    results_folder = folder / RESULTS_FOLDER
    results_folder.mkdir(exist_ok=True)
    name = f"{datetime.now():%Y-%m-%d_%H%M%S}_classifier.json"
    (results_folder / name).write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved in {RESULTS_FOLDER.name}/{name}")
    return code


def fixed_rule_matches() -> list[str]:
    """Phrases that would never reach the model; tests keep this list empty."""
    return [text for text in (*SAFE, *DANGEROUS, *UNCLEAR)
            if assess_safety(text).status is SafetyStatus.EMERGENCY]


if __name__ == "__main__":
    raise SystemExit(main())
