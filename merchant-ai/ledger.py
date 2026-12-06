"""Seeded, isolated port of Hatchable's lookup/balance/draft/approval flow."""
from dataclasses import dataclass, field
import re
import secrets
import time
from typing import Callable

# Fictional ledger, in integer paise. Each line is (invoice total, posted payments).
LEDGER = (
    ("Rahul Sharma", ("राहुल शर्मा",), ((100000, 25000), (50000, 0))),
    ("Rahul Verma", ("राहुल वर्मा",), ((85000, 0),)),
    ("Ritesh Patil", ("रितेश पाटिल",), ((180000, 30000),)),
    ("Priya Shah", ("प्रिया शाह",), ((91000, 91000),)),
    ("Meena Joshi", ("मीना जोशी",), ((42000, 0),)),
    ("Amit Desai", ("अमित देसाई",), ((53000, 3000), (80000, 90000))),
    ("Sana Khan", ("सना खान",), ((226000, 101000),)),
    ("Neha Kulkarni", ("नेहा कुलकर्णी",), ((25000, 0),)),
)
def normalize(value):
    return " ".join(re.findall(r"[a-z0-9\u0900-\u097f]+", value.casefold()))
def money(paise):
    whole, fraction = divmod(paise, 100)
    return f"₹{whole:,}" + (f".{fraction:02}" if fraction else "")
def lookup(query):
    q = normalize(query)
    exact, partial = [], []
    if not q or len(q) < 2:
        return {"status": "missing"}
    for name, aliases, invoices in LEDGER:
        labels = [normalize(n) for n in (name, *aliases)]
        row = {"customer": name, "balance_paise": sum(max(0, total-paid) for total, paid in invoices)}
        if q in labels:
            exact.append(row)
        elif any(q in label.split() or label.startswith(q + " ") for label in labels):
            partial.append(row)
    matches = exact or partial
    if not matches:
        return {"status": "not_found"}
    if len(matches) > 1:
        return {"status": "ambiguous", "choices": [row["customer"] for row in matches]}
    return {"status": "verified", **matches[0]}

@dataclass
class Drafts:
    clock: Callable = time.monotonic
    resolver: Callable = lookup
    recheck: Callable | None = None
    generation: int = 0
    pending: dict | None = field(default=None, init=False)

    def invalidate(self):
        self.generation += 1
        self.pending = None

    def prepare(self, query, language="hi"):
        self.pending = None
        result = self.resolver(query)
        if result["status"] != "verified":
            return result
        if result["balance_paise"] <= 0:
            return {**result, "status": "no_balance"}
        name, amount = result["customer"], money(result["balance_paise"])
        message = (f"Hi {name}, a friendly reminder that {amount} is outstanding. "
                   "Please pay when convenient. Thank you!" if language == "en" else
                   f"नमस्ते {name}, आपके खाते में {amount} बकाया है। जब सुविधाजनक हो, कृपया भुगतान कर दें। धन्यवाद!")
        preview = {**result, "status": "draft", "message": message, "amount": amount,
                   "draft_id": secrets.token_urlsafe(16)}
        self.pending = {**preview, "language": language, "expires": self.clock() + 120}
        return preview

    def approve(self, draft_id):
        candidate = self.pending
        if not candidate or not isinstance(draft_id, str) or not secrets.compare_digest(candidate["draft_id"], draft_id):
            return {"status": "stale", "message": "This draft is no longer current."}
        self.pending = None
        if candidate["expires"] <= self.clock():
            return {"status": "expired", "message": "Prepare a fresh draft."}
        current = self.recheck(candidate["customer_id"]) if self.recheck and "customer_id" in candidate else self.resolver(candidate["customer"])
        if current.get("balance_paise") != candidate["balance_paise"]:
            return {"status": "changed", "message": "Balance changed. Prepare a fresh draft."}
        return {"status": "simulated", "customer": candidate["customer"], "amount": candidate["amount"],
                "receipt": "demo-" + secrets.token_hex(4), "message": "Logged in this demo only. No message sent."}
