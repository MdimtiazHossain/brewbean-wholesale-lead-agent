"""The tool loop with a scripted fake model: no API key or network needed."""
from pathlib import Path
from types import SimpleNamespace as NS

from lead_agent.agent import LeadAgent, validate_lead
from lead_agent.catalog import Catalog
from lead_agent.storage import Workspace

DATA = Path(__file__).resolve().parents[1] / "data"
MSG = {"from_name": "Ana", "from_email": "ana@lunacafe.example", "subject": "Wholesale", "body": "40 lb espresso a month"}


def lead(**kw):
    base = dict(category="hot", reasons=["40 lb/month", "opening soon"], business_name="Luna Cafe", contact_name="Ana",
                email="ana@lunacafe.example", business_type="cafe", location="Tacoma, WA", country="US", volume_lb=40,
                volume_period="month", products_of_interest=["Night Owl"], timeline="January", existing_customer=False,
                quote_total_usd=None, reply_subject="Re: Wholesale", reply_body="Hi Ana, thanks for reaching out! Happy to set up wholesale for Luna Cafe; here is what we need next.")
    base.update(kw)
    return base


def tool_use(i, name, inp):
    return NS(type="tool_use", id=f"tu{i}", name=name, input=inp)


def resp(*blocks, stop="tool_use"):
    return NS(stop_reason=stop, content=list(blocks), usage=NS(input_tokens=100, output_tokens=20,
                                                                cache_read_input_tokens=0, cache_creation_input_tokens=0))


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kw):
        self.calls.append({**kw, "messages": list(kw["messages"])})
        return self.responses.pop(0)


def test_full_loop_with_quote_and_submit():
    fc = FakeClient([
        resp(tool_use(1, "check_existing_customer", {"email": "ana@lunacafe.example", "business_name": "Luna Cafe"})),
        resp(tool_use(2, "calculate_quote", {"items": [{"sku": "WS-ESP", "lb": 40}], "country": "US", "ground": False})),
        resp(tool_use(3, "submit_lead", lead(quote_total_usd=40 * 11.75 + 36.0))),
    ])
    res = LeadAgent(Catalog(DATA), client=fc).process(MSG)
    assert res.status == "ok" and res.lead["category"] == "hot" and res.turns == 3
    assert [c["tool"] for c in res.tool_calls] == ["check_existing_customer", "calculate_quote", "submit_lead"]
    # every request carries the tools, adaptive thinking and the refusal fallback
    assert all(c["thinking"] == {"type": "adaptive"} and c["fallbacks"] == "default" for c in fc.calls)
    # tool results go back in one user message, matched by id
    last_user = fc.calls[2]["messages"][-1]
    assert last_user["role"] == "user" and last_user["content"][0]["tool_use_id"] == "tu2"


def test_invented_quote_is_rejected_then_fixed():
    fc = FakeClient([
        resp(tool_use(1, "submit_lead", lead(quote_total_usd=999.0))),
        resp(tool_use(2, "submit_lead", lead())),
    ])
    res = LeadAgent(Catalog(DATA), client=fc).process(MSG)
    assert res.status == "ok" and res.turns == 2
    err = fc.calls[1]["messages"][-1]["content"][0]
    assert err["is_error"] and "quote_total_usd" in err["content"]


def test_refusal_goes_to_a_person():
    fc = FakeClient([resp(stop="refusal")])
    res = LeadAgent(Catalog(DATA), client=fc).process(MSG)
    assert res.status == "needs_human" and "declined" in res.problem


def test_validate_requires_reply_for_leads():
    assert validate_lead(lead(reply_body=""), None)
    assert validate_lead(lead(category="not_a_lead", reply_body=""), None) is None


def test_workspace_review_and_approve(tmp_path):
    fc = FakeClient([resp(tool_use(1, "submit_lead", lead()))])
    res = LeadAgent(Catalog(DATA), client=fc).process(MSG)
    ws = Workspace(tmp_path)
    lid = ws.save(MSG, res)
    assert [d["lead_id"] for d in ws.pending()] == [lid]
    out = ws.approve(lid)
    assert "Hi Ana" in out.read_text() and ws.pending() == []
    assert (tmp_path / "leads.csv").read_text().count("\n") == 2


def test_placeholder_reply_is_rejected():
    # found in the first live run: a cold lead was saved with the reply "placeholder"
    assert validate_lead(lead(category="cold", reply_body="placeholder"), None)
    assert validate_lead(lead(category="cold", reply_body="Thanks!"), None)
