# Brew & Bean wholesale lead agent (Python + Claude)

> **For store owners:** stop losing wholesale buyers in a busy inbox. Every inquiry is sorted hot / warm / cold in about 8 seconds, priced from your own price list, and answered with a draft you approve.
>
> **Tested:** 30/30 on a labeled set of 30 real-looking messages · **Built with:** Python, Claude API (tool use)

An AI agent for a small online coffee store (a **demo store**, Brew & Bean Coffee Co.). It reads every message that lands in the
wholesale inbox and, in about 8 seconds:

1. decides if it's a real wholesale buyer, and sorts it **hot / warm / cold / not a lead**
2. pulls out the business, location, monthly volume, products and timeline
3. checks if the sender is already a customer
4. prices a first order **from the real price list** (tiers, ground surcharge, shipping, 10 lb minimum)
5. writes a reply draft that a person approves before anything is sent

Nothing is emailed automatically. Drafts wait in a review queue; approved ones go to an outbox folder.

## Test results

30 labeled test messages (9 hot, 8 warm, 6 cold, 7 not a lead: recruiters, SEO spam, a farm selling green coffee, an order-status
question, a fake prize email), run with Claude Haiku 5.5 on 14 Dec 2026.

| | Run 1 | Run 2 (after fixes) |
|---|---|---|
| Lead category correct | 30 / 30 | **30 / 30** |
| Volume (lb) pulled out correctly | 28 / 30 | **30 / 30** |
| Existing customer spotted | 30 / 30 | **30 / 30** |
| Every $ amount in the reply came from a tool | 28 / 30 | **30 / 30** |
| Messages that needed a person | 0 | 0 |
| Time per message | median 8.0 s | median 7.8 s (max 13.1 s) |
| Cost for all 30 | about $0.04 | about $0.04 |

What run 1 found, and the fix:

1. **Real bug:** for the cafe in France (cold lead), the agent's first reply was rejected by the app's own check, and it then
   submitted the word "placeholder" as the reply. Fix: the app now rejects placeholder or very short replies for hot, warm and cold
   leads, and the prompt says how to write a cold reply. Run 2 wrote a proper, polite "we only ship to the US and Canada" reply.
   A test covers it (`test_placeholder_reply_is_rejected`).
2. **Volume missed:** the same cold lead had "40 lb a month" but volume was left empty. Fix: the prompt now asks for volume in every category.
3. **Test checker too strict (not an agent error):** two replies quoted prices from the price list or from an earlier quote in the
   same run. Those prices did come from tools, so the checker now accepts any tool result. One test label was also wrong
   (an existing customer adding 5 lb of decaf: the right answer is 5 lb, not "unknown").

Full per-message results, with every reply: `eval/results-run1.csv`, `eval/results-run2.csv`.

## How it works

```
message ──► Claude (tool loop) ──► check_existing_customer
                │                 ├─ list_wholesale_products
                │                 ├─ calculate_quote      (prices only come from here)
                │                 └─ submit_lead          (strict schema)
                ▼
         app checks the result ──► leads.csv + reply draft (pending) ──► person approves ──► outbox/
```

- **Claude Messages API with tool use**, written as a plain loop so every tool call is logged and the app checks the final
  result before saving it. Tool inputs use `strict` schemas.
- **The app double-checks the AI:** a quote total that doesn't match a real `calculate_quote` result is sent back as an error,
  and so is an empty or placeholder reply. The model fixes it and submits again.
- **Prompt-injection safe by design:** the inbound message is passed as data, the prompt says to ignore instructions inside it,
  and the agent has no tool that sends email or changes anything.
- **Refusals and failures go to a person:** if the model declines, runs out of turns or never submits a valid result, the
  message is saved as `needs_human` instead of being dropped.
- **Run log:** `work/logs/runs.jsonl` keeps time, tokens, tool calls and status for each message.

## Run it

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest -q          # 11 tests, no API key needed

# Claude access: set ANTHROPIC_API_KEY (or run set-api-key.ps1 on Windows)
$env:BREWBEAN_MODEL = "claude-haiku-5-5"         # default is claude-opus-5-5
.\.venv\Scripts\brewbean-leads.exe process data\test_inquiries.jsonl --limit 3
.\.venv\Scripts\brewbean-leads.exe review
.\.venv\Scripts\brewbean-leads.exe approve L0001
.\.venv\Scripts\python.exe eval\run_eval.py      # the 30-message accuracy check
```

## Files

- `src/lead_agent/agent.py`: the tool loop and the result checks
- `src/lead_agent/prompt.py`: system prompt, scoring rules and tool definitions
- `src/lead_agent/catalog.py`: price list, quote maths, customer lookup
- `src/lead_agent/storage.py`: leads table, drafts, approval, outbox, run log
- `data/`: demo price list, wholesale terms, existing accounts, 30 labeled test messages
- `eval/run_eval.py`: the accuracy check; `tests/`: unit tests with a fake model

Built by Imtiaz H. as a portfolio project. All names, emails and businesses are made up.

---

### Part of the Brew & Bean AI toolkit

Four AI agents built around one demo online store. All data is made up; every score comes from a test set in the repo.

| Project | What it does for a store owner |
| --- | --- |
| [Store support agent](https://github.com/MdimtiazHossain/brewbean-store-support-agent) | Answers customers 24/7, looks up orders safely, hands hard cases to a person |
| [Wholesale lead agent](https://github.com/MdimtiazHossain/brewbean-wholesale-lead-agent) | Sorts wholesale inquiries, prices them, drafts replies you approve |
| [Supplier invoice agent](https://github.com/MdimtiazHossain/brewbean-supplier-invoice-agent) | Reads supplier invoices, catches overcharges and duplicates before you pay |
| [WhatsApp order agent](https://github.com/MdimtiazHossain/brewbean-whatsapp-order-agent) | WhatsApp messages (Banglish too) become confirmed orders, only after the customer says yes |
| [Store assistant for Claude (MCP)](https://github.com/MdimtiazHossain/brewbean-store-mcp) | Ask Claude about orders, stock and sales in plain English |

Want one of these for your store? Contact Imtiaz H. on Upwork or Fiverr.
