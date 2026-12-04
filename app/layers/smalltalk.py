"""Greetings and vague "I need help" messages. No AI, no cost.

"hello" or "I need some help" is not a shop question, so the search layer would say "I couldn't find that".
That is correct but cold. This layer catches these short messages first and answers with a friendly fixed reply
that tells the person what we can help with.

How it decides: every word of the message must be a greeting word or a "help" word, and the message must be short.
"hello", "hii need some help" and "salam, can you help me" match. "hello, where is my order" does not,
because "where", "is", "my" and "order" are not in the lists, so it goes on to the normal layers.
"""
import re

GREETING_WORDS = {
    "hi", "hii", "hello", "hey", "hola", "yo", "salam", "salaam", "assalamu", "assalamualaikum", "alaikum", "walaikum",
    "good", "morning", "afternoon", "evening", "thanks", "thank", "you", "ok", "okay", "bye", "goodbye",
    "হ্যালো", "হাই", "সালাম", "আসসালামু", "আলাইকুম", "ধন্যবাদ", "ওকে", "শুভ", "সকাল", "বিকাল", "সন্ধ্যা",
}

HELP_WORDS = {
    "i", "need", "want", "some", "any", "help", "please", "pls", "plz", "can", "could", "you", "me", "my", "a", "an",
    "little", "support", "assist", "assistance", "someone", "anyone", "there", "is", "are", "hey", "with", "something",
    "সাহায্য", "দরকার", "প্রয়োজন", "চাই", "আমার", "আমি", "একটু", "করুন", "করবেন", "কেউ", "আছেন", "আছে",
}

MAX_WORDS = 8


def collapse_repeats(word: str) -> str:
    """'hii' -> 'hi', 'heyyy' -> 'hey', 'neeed' -> 'ned'. Both the message and our lists are collapsed the same way."""
    return re.sub(r"(.)\1+", r"\1", word)


def make_word_set(words: set) -> set:
    collapsed = set()
    for word in words:
        collapsed.add(collapse_repeats(word))
    return collapsed


GREETING_SET = make_word_set(GREETING_WORDS)
HELP_SET = make_word_set(HELP_WORDS)


def is_smalltalk(text: str) -> bool:
    # keep letters and digits (any alphabet, Bangla marks included); everything else becomes a space
    cleaned = ""
    for char in text.lower():
        if char.isalnum() or char in "ঁংঃ়ািীুূৃেৈোৌ্ৗ":
            cleaned = cleaned + char
        else:
            cleaned = cleaned + " "

    words = cleaned.split()
    if len(words) == 0 or len(words) > MAX_WORDS:
        return False

    found_greeting_or_help = False
    for word in words:
        key = collapse_repeats(word)
        if key in GREETING_SET or key in HELP_SET:
            found_greeting_or_help = True
        else:
            return False
    return found_greeting_or_help
