"""Run the agent on the 30 labeled test inquiries and score it. Uses the real Claude API (costs a little).

    python eval/run_eval.py                 # all 30
    python eval/run_eval.py --limit 5       # quick check
    BREWBEAN_MODEL=claude-haiku-5-5 python eval/run_eval.py
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lead_agent.agent import LeadAgent  # noqa: E402
from lead_agent.catalog import Catalog  # noqa: E402

PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}
CATS = ["hot", "warm", "cold", "not_a_lead"]


def volume_ok(expected, got) -> bool:
    if expected is None:
        return got is None
    if got is None:
        return False
    return abs(float(got) - expected) <= max(3, 0.15 * expected)


def money_ok(lead: dict, res, catalog: Catalog) -> bool:
    """Every $ amount in the reply must come from a tool result (quotes, or the price list if it was read) or the policy's fixed fees."""
    allowed = {"0.50", "0.90", "35", "35.00"}
    for quote in res.quotes:
        allowed |= {f"{quote[k]:.2f}" for k in ("subtotal", "shipping", "total")}
        allowed |= {f"{ln[k]:.2f}" for ln in quote["lines"] for k in ("price_per_lb", "line_total")}
    if res.saw_price_list:
        allowed |= {f"{t:.2f}" for p in catalog.products.values() for t in p.tiers}
    found = re.findall(r"\$\s?([\d,]+(?:\.\d{1,2})?)", lead.get("reply_body", ""))
    norm = lambda s: f"{float(s.replace(',', '')):.2f}"  # noqa: E731
    return all(norm(x) in {norm(a) for a in allowed} for x in found)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    tests = [json.loads(x) for x in (ROOT / "data" / "test_inquiries.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    if args.limit:
        tests = tests[: args.limit]
    catalog = Catalog(ROOT / "data")
    agent = LeadAgent(catalog)
    rows, confusion = [], Counter()
    for t in tests:
        res = agent.process(t)
        lead = res.lead or {}
        got = lead.get("category", "needs_human")
        row = {
            "id": t["id"], "subject": t["subject"], "expected": t["expected_category"], "got": got,
            "category_ok": got == t["expected_category"],
            "volume_expected": t["expected_monthly_lb"], "volume_got": lead.get("volume_lb"),
            "volume_ok": volume_ok(t["expected_monthly_lb"], lead.get("volume_lb")),
            "existing_ok": bool(lead.get("existing_customer")) == t["expected_existing"],
            "money_ok": money_ok(lead, res, catalog) if lead else False,
            "status": res.status, "problem": res.problem or "", "seconds": res.seconds, "turns": res.turns,
            "input_tokens": res.input_tokens, "output_tokens": res.output_tokens,
            "tools": " > ".join(c["tool"] for c in res.tool_calls),
            "reasons": "; ".join(lead.get("reasons", [])), "reply": lead.get("reply_body", ""),
        }
        rows.append(row)
        confusion[(t["expected_category"], got)] += 1
        mark = "OK " if row["category_ok"] else "XX "
        print(f"{mark}#{t['id']:>2} expected {t['expected_category']:<10} got {got:<10} {res.seconds:>5.1f}s  {t['subject'][:45]}", flush=True)

    out = ROOT / "eval" / f"results-{datetime.now():%Y%m%d-%H%M}.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    n = len(rows)
    pct = lambda k: sum(r[k] for r in rows)  # noqa: E731
    secs = [r["seconds"] for r in rows]
    tin, tout = sum(r["input_tokens"] for r in rows), sum(r["output_tokens"] for r in rows)
    pin, pout = PRICES.get(agent.model, (0, 0))
    print(f"\nModel {agent.model}, effort {agent.effort}, {n} messages")
    print(f"Category correct:   {pct('category_ok')}/{n}")
    print(f"Volume correct:     {pct('volume_ok')}/{n}")
    print(f"Existing customer:  {pct('existing_ok')}/{n}")
    print(f"Prices only from the quote tool: {pct('money_ok')}/{n}")
    print(f"Needed a person (no valid result): {sum(r['status'] != 'ok' for r in rows)}")
    print(f"Time per message: median {statistics.median(secs):.1f}s, max {max(secs):.1f}s")
    print(f"Tokens: {tin:,} in / {tout:,} out (about ${tin / 1e6 * pin + tout / 1e6 * pout:.2f} at list price)")
    print("Confusion (expected -> got):")
    for e in CATS:
        print(f"  {e:<10} " + "  ".join(f"{g}:{confusion[(e, g)]}" for g in CATS + ['needs_human'] if confusion[(e, g)]))
    print(f"Saved {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
