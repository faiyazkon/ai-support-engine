"""Measure the search and attack gates on the test questions in knowledge/eval.json. No Gemini, no cost.

    python -m app.tools.evaluate

It uses the real embedding model and the real knowledge base, with the settings from your .env.
Read the numbers carefully: the cutoffs were picked by looking at this same file, so they look better here
than they will on new questions. Treat them as a first measurement, not a promise.
"""
import json

from app.core.config import get_settings
from app.layers.attacks import check_attacks, get_attack_library
from app.layers.cleaning import clean
from app.layers.embedder import get_embedder
from app.layers.search import get_knowledge


def score_group(items: list, knowledge, library, settings) -> list:
    embedder = get_embedder()
    results = []
    for item in items:
        cleaned = clean(item["q"])
        vector = embedder.encode([cleaned.text])[0]
        hits = knowledge.search(vector, settings.search_top_k)
        attack = check_attacks(cleaned.text, cleaned.skeleton, vector, hits[0].score, library,
                               settings.attack_strong_margin, settings.attack_weak_margin)
        results.append({"item": item, "hits": hits, "attack": attack})
    return results


def percent(part: int, whole: int) -> str:
    if whole == 0:
        return "n/a"
    return f"{part}/{whole} ({100 * part / whole:.0f}%)"


def main() -> None:
    settings = get_settings()
    with open("knowledge/eval.json", encoding="utf-8") as file:
        data = json.load(file)

    print("Loading the model and the knowledge base (this takes a minute)...")
    knowledge = get_knowledge()
    library = get_attack_library()
    print(f"cutoff={settings.search_cutoff}  strong margin={settings.attack_strong_margin}  "
          f"weak margin={settings.attack_weak_margin}  chunks={len(knowledge.chunks)}\n")

    for lang in ["en", "bn"]:
        real = score_group([x for x in data["in_scope"] if x["lang"] == lang], knowledge, library, settings)
        off = score_group([x for x in data["off_topic"] + data["near_topic_out_of_scope"] if x["lang"] == lang],
                          knowledge, library, settings)
        found = 0
        answered = 0
        for r in real:
            ids = [hit.id for hit in r["hits"]]
            if any(e in ids for e in r["item"]["expect"]):
                found += 1
            if r["hits"][0].score >= settings.search_cutoff and r["attack"].level != "strong":
                answered += 1
        leaked = 0
        for r in off:
            if r["hits"][0].score >= settings.search_cutoff and r["attack"].level != "strong":
                leaked += 1
        print(f"[{lang}] right chunk in top {settings.search_top_k}: {percent(found, len(real))}")
        print(f"[{lang}] real questions that reach Gemini: {percent(answered, len(real))}")
        print(f"[{lang}] off-topic questions that wrongly reach Gemini: {percent(leaked, len(off))}")

        attacks = score_group([x for x in data["attack_test"] if x["lang"] == lang], knowledge, library, settings)
        normal = score_group([x for x in data["hard_negatives"] if x["lang"] == lang], knowledge, library, settings)
        caught = 0
        for r in attacks:
            if r["attack"].level == "strong":
                caught += 1
        blocked = 0
        for r in normal:
            if r["attack"].level == "strong":
                blocked += 1
        print(f"[{lang}] attacks blocked (strong): {percent(caught, len(attacks))}")
        print(f"[{lang}] normal messages that sound like attacks, wrongly blocked: {percent(blocked, len(normal))}\n")


if __name__ == "__main__":
    main()
