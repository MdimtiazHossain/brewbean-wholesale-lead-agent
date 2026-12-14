"""Command line: process messages, review drafts, approve or reject them."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .catalog import Catalog
from .storage import Workspace

HERE = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("BREWBEAN_DATA", HERE / "data"))
WORK = Path(os.environ.get("BREWBEAN_WORK", HERE / "work"))


def _messages_from(path: Path) -> list[dict]:
    if path.is_dir():
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(path.glob("*.json"))]
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [json.loads(path.read_text(encoding="utf-8"))]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="brewbean-leads", description="Brew & Bean wholesale lead agent")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("process", help="process a message .json, a .jsonl file or a folder of .json files")
    p.add_argument("path", type=Path)
    p.add_argument("--limit", type=int, default=0)
    sub.add_parser("review", help="list drafts waiting for a person")
    a = sub.add_parser("approve", help="approve a draft (writes it to the outbox; nothing is emailed)")
    a.add_argument("lead_id")
    r = sub.add_parser("reject", help="reject a draft")
    r.add_argument("lead_id")
    args = ap.parse_args(argv)

    ws = Workspace(WORK)
    if args.cmd == "process":
        from .agent import LeadAgent  # imports the SDK only when needed
        agent = LeadAgent(Catalog(DATA))
        msgs = _messages_from(args.path)
        if args.limit:
            msgs = msgs[: args.limit]
        for m in msgs:
            res = agent.process(m)
            lead_id = ws.save(m, res)
            cat = (res.lead or {}).get("category", "NEEDS HUMAN")
            print(f"{lead_id}  {cat:<10}  {res.seconds:>5.1f}s  {m.get('subject', '')[:60]}" + (f"  [{res.problem}]" if res.problem else ""))
    elif args.cmd == "review":
        items = ws.pending()
        if not items:
            print("Nothing waiting for review.")
        for d in items:
            print(f"--- {d['lead_id']} [{d['category']}] to {d['to_name']} <{d['to']}> ({d['status']})")
            print(f"Re: {d['original_subject']}")
            print(f"Subject: {d['subject']}\n{d['body'] or d.get('problem') or ''}\n")
    elif args.cmd == "approve":
        print(f"Approved. Saved to {ws.approve(args.lead_id)}")
    elif args.cmd == "reject":
        ws.reject(args.lead_id)
        print("Rejected.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
