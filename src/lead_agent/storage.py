"""Where results go: a leads table, reply drafts waiting for approval, an outbox, and a run log."""
from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path

LEAD_COLUMNS = [
    "lead_id", "received_at", "category", "business_name", "contact_name", "email", "business_type", "location",
    "country", "volume_lb", "volume_period", "products_of_interest", "timeline", "existing_customer",
    "quote_total_usd", "reasons", "draft_status",
]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Workspace:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        for sub in ("drafts", "outbox", "logs"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        self.leads_csv = self.root / "leads.csv"

    def next_id(self) -> str:
        n = len(list((self.root / "drafts").glob("L*.json"))) + 1
        return f"L{n:04d}"

    def save(self, msg: dict, result) -> str:
        lead_id = self.next_id()
        lead = result.lead or {}
        has_reply = bool(lead.get("reply_body", "").strip())
        status = "needs_human" if result.status != "ok" else ("pending" if has_reply else "no_reply")
        row = {k: lead.get(k, "") for k in LEAD_COLUMNS}
        row.update({
            "lead_id": lead_id, "received_at": _now(), "draft_status": status,
            "category": lead.get("category", "needs_human"),
            "products_of_interest": "; ".join(lead.get("products_of_interest", []) or []),
            "reasons": "; ".join(lead.get("reasons", []) or []) or (result.problem or ""),
        })
        new = not self.leads_csv.exists()
        with open(self.leads_csv, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=LEAD_COLUMNS)
            if new:
                w.writeheader()
            w.writerow(row)
        draft = {
            "lead_id": lead_id, "status": status, "to": msg.get("from_email"), "to_name": msg.get("from_name"),
            "subject": lead.get("reply_subject", ""), "body": lead.get("reply_body", ""),
            "category": row["category"], "original_subject": msg.get("subject"), "original_body": msg.get("body"),
            "quote": result.quote, "problem": result.problem,
        }
        self._write_draft(lead_id, draft)
        with open(self.root / "logs" / "runs.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "lead_id": lead_id, "at": _now(), "status": result.status, "problem": result.problem,
                "category": row["category"], "turns": result.turns, "seconds": result.seconds,
                "input_tokens": result.input_tokens, "output_tokens": result.output_tokens,
                "tool_calls": [c["tool"] for c in result.tool_calls],
            }) + "\n")
        return lead_id

    def _draft_path(self, lead_id: str) -> Path:
        return self.root / "drafts" / f"{lead_id}.json"

    def _write_draft(self, lead_id: str, draft: dict) -> None:
        tmp = self._draft_path(lead_id).with_suffix(".tmp")
        tmp.write_text(json.dumps(draft, indent=2), encoding="utf-8")
        os.replace(tmp, self._draft_path(lead_id))

    def load_draft(self, lead_id: str) -> dict:
        return json.loads(self._draft_path(lead_id).read_text(encoding="utf-8"))

    def pending(self) -> list[dict]:
        out = []
        for p in sorted((self.root / "drafts").glob("L*.json")):
            d = json.loads(p.read_text(encoding="utf-8"))
            if d["status"] in ("pending", "needs_human"):
                out.append(d)
        return out

    def approve(self, lead_id: str, edited_body: str | None = None) -> Path:
        d = self.load_draft(lead_id)
        if d["status"] != "pending":
            raise ValueError(f"{lead_id} is {d['status']}, only pending drafts can be approved")
        if edited_body:
            d["body"] = edited_body
        d["status"] = "approved"
        d["approved_at"] = _now()
        self._write_draft(lead_id, d)
        out = self.root / "outbox" / f"{lead_id}.txt"
        out.write_text(f"To: {d['to_name']} <{d['to']}>\nSubject: {d['subject']}\n\n{d['body']}\n", encoding="utf-8")
        return out

    def reject(self, lead_id: str) -> None:
        d = self.load_draft(lead_id)
        d["status"] = "rejected"
        self._write_draft(lead_id, d)
