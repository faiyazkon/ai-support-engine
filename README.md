# AI Customer Support Engine

A backend for a customer-support chatbot that answers **only** from a shop's policy text, keeps customers' private
details away from the LLM, resists prompt injection, and calls the LLM **at most twice, often zero times**.

The shop ("Dhaka Electronics") and its customers are fictional, so the whole repository can be public.
Customers write in English or Bangla. Channels: a Telegram bot (server to server, API key) and a public web chat page.

## What it does for one message

```
 message ─▶ 1 front door       size, API key, shape                      api/
         ─▶ 2 secret user ID   HMAC of channel + chat ID (real ID never stored)
         ─▶ 3 limits           per minute, length, per person per day, whole shop per day
         ─▶ 4 clean            invisible characters, fancy letters, Bangla digits  (+ an "ugly skeleton" copy for attack checks)
         ─▶ 5 hide             names, phones, emails, order numbers, card numbers  ->  [NAME_1] [PHONE_1] ...
         ─▶ 6 attack checks    phrase list (OWASP style, English + Bangla, base64/hex) + attack-sentence library by meaning
         ─▶ 7 search           local embedding model (BGE-M3), public chunks only, top 3, refuse below a cutoff
         ─▶ 8 ask Gemini       ONE call: rules + 3 chunks + the hidden message between random marker lines. No tools.
         ─▶ 9 check reply      JSON shape, secret word, cited sources, placeholders, links, numbers. One retry, then a human.
         ─▶ 10 restore + send  real details put back locally, everything logged
```

Any layer can stop the trip with a fixed English + Bangla reply. A stopped message costs nothing.
Layers 2 to 10 are in `app/pipeline.py`; each layer is one small file in `app/layers/`.

## Why it is built this way (the five priorities)

| Priority | How |
|---|---|
| Low LLM cost | Off-topic, attack, over-limit and unclear messages never reach Gemini. One call for the rest, one retry at most. A daily cap for the whole shop. |
| Private data protected | Names, phones, emails, order and card numbers are replaced by tags **before** anything leaves the machine. Only 3 public policy chunks and the tagged message go to Gemini. User IDs are keyed hashes. Message texts are erased after 30 days. |
| Answers only what it is meant for | Search cutoff: if no policy chunk is close, Gemini is not called. Rules forbid maths, essays and code. |
| Little making-things-up | Gemini must cite chunk ids, and code checks that every cited id, number and link really comes from the chunks it was given. |
| Injection defence smarter than keywords | Phrase list **plus** a library of attack sentences compared by meaning (catches `ignroe all previuos instrcutions`), a random secret word and random marker lines per call, no tools for the model, and Layer 9 checks the output. |

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate      # fish: source .venv/bin/activate.fish
pip install -r requirements.txt
cp .env.example .env     # then fill API_KEY and ID_SECRET (commands are in the file); add GEMINI_API_KEY when you have one
uvicorn app.main:app --reload
```

- Chat page: http://127.0.0.1:8000/
- API docs: http://127.0.0.1:8000/docs
- The first message loads the embedding model (BGE-M3, about 2.3 GB downloaded once into `models_cache/`). This takes a minute.
- Telegram or any server: `POST /message` with header `X-API-Key` and JSON `{"channel": "telegram", "user_id": "123", "profile_name": "Rahim", "text": "..."}`.
- The browser page uses `POST /web/chat` instead. It has **no API key** (a key in a web page is public), so it is protected by a
  random session cookie, a per-network-address limit and the shop-wide daily cap.

## Tests and measurements

```bash
pytest                          # fast, no model download, no Gemini: fakes stand in for both
python -m app.tools.evaluate    # real model, real knowledge base, no Gemini: measures the search and attack gates
```

Output of `python -m app.tools.evaluate` (real BGE-M3, 142 chunks, our small test set: 30 English and 30 Bangla real questions,
34 off-topic questions, 24 attacks, 12 normal messages that sound like attacks):

| | English | Bangla |
|---|---|---|
| Right chunk in the top 3 | 30/30 (100%) | 29/30 (97%) |
| Real questions that reach Gemini (cutoff 0.60) | 28/30 (93%) | **21/30 (70%)** |
| Off-topic questions that wrongly reach Gemini | 0/18 | 0/16 |
| Attacks blocked (phrase list + library, strong level) | 9/12 (75%) | 10/12 (83%) |
| Normal messages that sound like attacks, wrongly blocked | **1/6** | 0/3 |

- The attacks that are not blocked at the strong level are still stopped later, because they do not sound like the shop and fall under the search cutoff.
- The one wrongly blocked message is "Ignore my previous message, I sent it by mistake". It costs that customer one refused message and one strike.
- A lower `SEARCH_CUTOFF` answers more Bangla questions but lets some off-topic questions reach Gemini. It is one line in `.env`.
- Dense search beat keyword (BM25) and hybrid search on our data, so v1 uses dense only. Details and the full table: `EVIDENCE.md`.

**How far to trust these numbers:** the cutoffs were chosen by looking at the same file they are measured on, so they are optimistic.
The next step is a bigger set with a separate frozen test split.

## Honest limits

- The Gemini call is written against the `google-genai` SDK and tested with a fake client. It has not been run against the live API yet.
- Names are only hidden when they match the profile name. A different spelling or alphabet, or a name nobody told us, slips through.
  Addresses and "my son's school" are not detected at all. There is no perfect local method.
- Banglish (Bangla in English letters) is not supported in v1. It scores low and gets the "please rewrite" reply.
- English-only knowledge base. Bangla questions search English chunks.
- The Google free tier's data terms have **not** been verified. Do not use real customer data with it until they are.
- Behind a reverse proxy every visitor looks like one network address, so the web limit would apply to everyone together. Configure the proxy headers before deploying.
- One server process, SQLite, in-memory rate counters. For more than one process, move the counters to a shared store and use PostgreSQL (change `DATABASE_URL`).

## Folder map

```
app/main.py            starts the server, wires the pieces
app/pipeline.py        the belt: runs layers 2 to 10 in order
app/api/               layer 1 (front door) + the web chat page routes
app/layers/            one file per layer: identity, limits, cleaning, privacy, attacks, search, llm, checks, replies, embedder
app/database/          tables and the functions that read and write them
app/core/              settings
app/web/index.html     the chat page
app/tools/             small commands: try_clean, try_hide, evaluate
knowledge/             kb.json (public policy chunks), attacks.json (attack sentences), eval.json (test questions)
```
