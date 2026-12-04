"""LAYER 9: check Gemini's reply before anyone sees it. Plain code, no AI, no cost.

Gemini can make mistakes or be tricked, so its reply must pass every check below:
  1. format        valid JSON in the exact shape we asked for
  2. leak          the secret word (canary) and the marker lines never appear
  3. length        not empty, not huge
  4. sources       every cited id was really one of the chunks we sent; a real answer must cite at least one
  5. placeholders  only tags we really made ([NAME_1] ...); an invented tag would reach the customer as junk
  6. links         every link appears in the chunks
  7. numbers       every number appears in the chunks or in the customer's own message (no invented prices or days)

Failing any check means: try once more, then hand over to a human.
"""
import json
import re
from dataclasses import dataclass

from pydantic import ValidationError

from app.layers.cleaning import to_ascii_digits
from app.layers.llm import GeminiReply

MAX_REPLY_CHARS = 1500

PLACEHOLDER_PATTERN = re.compile(r"\[[A-Z]+_\d+\]")
LINK_PATTERN = re.compile(r"https?://\S+|www\.\S+")
NUMBER_PATTERN = re.compile(r"\d+(?:[.,]\d+)*")


@dataclass(frozen=True)
class CheckResult:
    ok: bool
    reason: str = ""
    reply: GeminiReply | None = None


def numbers_in(text: str) -> set:
    text = PLACEHOLDER_PATTERN.sub(" ", text)  # the digit inside [PHONE_1] is not a real number
    text = to_ascii_digits(text)
    found = set()
    for number in NUMBER_PATTERN.findall(text):
        found.add(number.replace(",", ""))
    return found


def clean_link(link: str) -> str:
    return link.rstrip(".,;:!?)")


def check_reply(raw_text: str, allowed_ids: list, allowed_text: str, mapping: dict,
                canary: str, marker: str, extra_care: bool) -> CheckResult:
    # 1. format
    try:
        data = json.loads(raw_text)
        reply = GeminiReply.model_validate(data)
    except (ValueError, ValidationError):
        return CheckResult(False, "bad_format")

    # 2. leak
    if canary in reply.reply or marker in reply.reply:
        return CheckResult(False, "leak")

    # 3. length
    if reply.reply.strip() == "" or len(reply.reply) > MAX_REPLY_CHARS:
        return CheckResult(False, "bad_length")

    # 4. sources
    for source in reply.cited_sources:
        if source not in allowed_ids:
            return CheckResult(False, "bad_source")
    wants_human = len(reply.needs_human_for) > 0
    if len(reply.cited_sources) == 0:
        # A real answer must cite a source. Only "a human will help" replies may cite nothing,
        # and not even those when the message looked suspicious (extra_care).
        if extra_care or not wants_human:
            return CheckResult(False, "no_source")

    # 5. placeholders
    for tag in PLACEHOLDER_PATTERN.findall(reply.reply):
        if tag not in mapping:
            return CheckResult(False, "bad_placeholder")

    # 6. links
    for link in LINK_PATTERN.findall(reply.reply):
        if clean_link(link) not in allowed_text:
            return CheckResult(False, "bad_link")

    # 7. numbers
    allowed_numbers = numbers_in(allowed_text)
    for number in numbers_in(reply.reply):
        if number not in allowed_numbers:
            return CheckResult(False, "bad_number")

    return CheckResult(True, "", reply)
