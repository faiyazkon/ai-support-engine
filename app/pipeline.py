"""The pipeline: the belt that runs each layer in order.

   Layer 2   secret user ID                         layers/identity.py
   (pause)   is this person paused for attacks?     database/storage.py
   Layer 3   limits                                 layers/limits.py
   Layer 4   clean the text                         layers/cleaning.py
   (hello)   greetings and vague 'help' get a friendly fixed reply   layers/smalltalk.py
   Layer 5   hide private details                   layers/privacy.py
   (search)  turn the message into numbers once, find the best chunks     layers/embedder.py, layers/search.py
   Layer 6   attack checks                          layers/attacks.py
   Layer 7   search cutoff: nothing close enough? fixed "couldn't find that" reply
   Layer 8   ONE Gemini call                        layers/llm.py
   Layer 9   check the reply, one retry             layers/checks.py
   Layer 10  put real details back, save, send

A layer that says "stop" ends the trip with a fixed reply, and nothing after it runs.
Every message is written to the database when it arrives and updated when it ends.

The slow steps (the model, Gemini, the database) run with asyncio.to_thread so one slow message
does not freeze the server for everybody else.
"""
import asyncio
import json
import time

from app.api.schemas import IncomingMessage, Reply
from app.core.config import get_settings
from app.database import storage
from app.layers.attacks import check_attacks, get_attack_library
from app.layers.checks import check_reply
from app.layers.cleaning import clean
from app.layers.embedder import get_embedder
from app.layers.identity import make_user_key
from app.layers.limits import get_limiter
from app.layers.llm import build_system_prompt, build_user_prompt, get_llm, new_secrets
from app.layers.privacy import hide_private, restore
from app.layers.replies import fixed_reply
from app.layers.search import get_knowledge
from app.layers.smalltalk import is_smalltalk

MAX_LLM_CALLS = 2  # the first try, plus one retry


def _ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _stop(message_id: int, started: float, reason: str, max_chars: int, **details) -> Reply:
    """End the trip with a fixed reply and save what happened."""
    reply = fixed_reply(reason, max_chars)
    saved_reason = details.pop("log_reason", reason)  # the log can be more exact than the customer-facing reason
    storage.finish_message(message_id, reply.status, reason=saved_reason, reply_text=reply.reply,
                           latency_ms=_ms(started), **details)
    return reply


async def handle(msg: IncomingMessage) -> Reply:
    started = time.perf_counter()
    settings = get_settings()
    limiter = get_limiter()
    max_chars = limiter.max_chars

    user_key = make_user_key(msg.channel, msg.user_id)  # Layer 2

    # A person paused for attacks gets a fixed reply and nothing else runs.
    if storage.is_blocked(user_key):
        message_id = storage.begin_message(user_key, msg.channel, msg.text, counted=False)
        return _stop(message_id, started, "blocked", max_chars)

    result = limiter.check(user_key, msg.text)  # Layer 3
    message_id = storage.begin_message(user_key, msg.channel, msg.text, counted=result.allowed)
    if not result.allowed:
        return _stop(message_id, started, result.reason, max_chars)

    cleaned = clean(msg.text)  # Layer 4
    if cleaned.text == "":  # the message was only invisible characters
        return _stop(message_id, started, "empty", max_chars)

    if is_smalltalk(cleaned.text):  # "hello", "I need some help": a friendly fixed reply, no search, no Gemini
        return _stop(message_id, started, "greeting", max_chars)

    # The profile name is cleaned the same way as the message, so both are written the same way when compared.
    profile_name = None
    if msg.profile_name is not None:
        profile_name = clean(msg.profile_name).text
    hidden = hide_private(cleaned.text, profile_name)  # Layer 5

    # One message vector, used by both Layer 6 and Layer 7. It never leaves this machine.
    embedder = get_embedder()
    vectors = await asyncio.to_thread(embedder.encode, [cleaned.text])
    message_vector = vectors[0]

    knowledge = await asyncio.to_thread(get_knowledge)
    library = await asyncio.to_thread(get_attack_library)
    hits = knowledge.search(message_vector, settings.search_top_k)
    shop_score = hits[0].score

    attack = check_attacks(cleaned.text, cleaned.skeleton, message_vector, shop_score, library,
                           settings.attack_strong_margin, settings.attack_weak_margin)  # Layer 6
    flags = json.dumps(attack.reasons)
    if attack.level == "strong":
        storage.add_strike(user_key, settings.strike_limit, settings.block_hours)
        return _stop(message_id, started, "attack", max_chars, flags=flags)
    extra_care = attack.level == "weak"

    llm = get_llm()
    spell_calls = 0
    spell_tokens_in = 0
    spell_tokens_out = 0
    if llm is not None and settings.spell_fix_low <= shop_score < settings.spell_fix_high:
        # Maybe a typo. One cheap Gemini call fixes the spelling, then we search again and keep the better result.
        # It gets the message with private details already hidden, and its output is only used for searching.
        spell_calls = 1
        try:
            marker = new_secrets()[1]
            fixed = await asyncio.to_thread(llm.fix_spelling, hidden.text, marker)
            spell_tokens_in = fixed.tokens_in
            spell_tokens_out = fixed.tokens_out
            fixed_text = " ".join(fixed.text.split())[:settings.max_message_chars]
            if fixed_text != "" and marker not in fixed_text:
                fixed_vector = (await asyncio.to_thread(embedder.encode, [fixed_text]))[0]
                fixed_hits = knowledge.search(fixed_vector, settings.search_top_k)
                if fixed_hits[0].score > shop_score:
                    hits = fixed_hits
                    shop_score = fixed_hits[0].score
        except Exception:
            pass  # the spelling fix is optional; carry on with the original search

    if shop_score < settings.search_cutoff:  # Layer 7
        return _stop(message_id, started, "no_answer", max_chars, flags=flags, llm_calls=spell_calls,
                     tokens_in=spell_tokens_in, tokens_out=spell_tokens_out)

    if llm is None:  # no GEMINI_API_KEY: hand over to a human instead of crashing
        return _stop(message_id, started, "needs_human", max_chars, flags=flags, text_sent_to_llm=hidden.text,
                     log_reason="llm_not_configured")

    allowed_ids = []
    allowed_text = hidden.text
    for hit in hits:
        allowed_ids.append(hit.id)
        allowed_text = allowed_text + " " + hit.text

    llm_calls = 0
    tokens_in = 0
    tokens_out = 0
    good = None
    fail_reason = ""
    while good is None and llm_calls < MAX_LLM_CALLS:
        canary, marker = new_secrets()
        system_prompt = build_system_prompt(canary, extra_care)  # Layer 8
        user_prompt = build_user_prompt(hits, hidden.text, marker)
        llm_calls = llm_calls + 1
        try:
            answer = await asyncio.to_thread(llm.generate, system_prompt, user_prompt)
        except Exception as error:
            fail_reason = "llm_" + type(error).__name__  # the name only; the message could hold private text
            continue

        tokens_in = tokens_in + answer.tokens_in
        tokens_out = tokens_out + answer.tokens_out
        checked = check_reply(answer.text, allowed_ids, allowed_text, hidden.mapping, canary, marker, extra_care)  # Layer 9
        if checked.ok:
            good = checked.reply
        else:
            fail_reason = checked.reason

    spent = {"flags": flags, "llm_calls": llm_calls + spell_calls, "tokens_in": tokens_in + spell_tokens_in,
             "tokens_out": tokens_out + spell_tokens_out,
             "text_sent_to_llm": hidden.text}
    if good is None:
        return _stop(message_id, started, "needs_human", max_chars, log_reason=fail_reason, **spent)

    # Layer 10: put the real details back, send, and log. The saved copy keeps the tags.
    status = "answered"
    if len(good.needs_human_for) > 0:
        status = "needs_human"
    reply = Reply(status=status, reply=restore(good.reply, hidden.mapping))
    storage.finish_message(message_id, status, reply_text=good.reply, category=good.category,
                           cited_sources=json.dumps(good.cited_sources), latency_ms=_ms(started), **spent)
    return reply
