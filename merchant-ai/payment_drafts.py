"""Session-local review drafts for already-received customer repayments."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import secrets
import time
from typing import Callable
from uuid import UUID, uuid4

from ledger import money
from sales import Store, spoken_money


def amount_to_paise(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        return None
    raw = str(value)
    if len(raw) > 30:
        return None
    try:
        rupees = Decimal(raw)
        if not rupees.is_finite() or not Decimal("0.01") <= rupees <= 10_000_000:
            return None
        paise = rupees * 100
        if paise != paise.to_integral_value():
            return None
        return int(paise)
    except (InvalidOperation, ValueError, OverflowError):
        return None


@dataclass(frozen=True)
class PaymentDraft:
    key: UUID
    draft_id: str
    expires: float
    customer_id: int
    customer: str
    amount: int
    balance: int
    method: str
    method_label: str
    reference: str

    def public(self):
        remaining = self.balance - self.amount
        return {
            "status": "draft", "kind": "payment", "draft_id": self.draft_id,
            "customer": self.customer, "amount": money(self.amount),
            "previous_balance": money(self.balance), "new_balance": money(remaining),
            "method": self.method, "method_label": self.method_label, "reference": self.reference,
            "readback_hi": (
                f"{self.customer} से {spoken_money(self.amount)} मिले। "
                f"दर्ज करने के बाद {spoken_money(remaining)} बाकी रहेंगे। "
                "अभी दर्ज नहीं किया है। सही हो तो स्क्रीन पर मंज़ूर करें।"
            ),
        }


class PaymentDrafts:
    def __init__(self, store: Store, clock: Callable[[], float] = time.monotonic):
        self.store, self.clock = store, clock
        self._draft: PaymentDraft | None = None

    @property
    def pending(self):
        return self._draft.public() if self._draft else None

    def invalidate(self):
        self._draft = None

    def prepare(self, customer, amount_rupees, method=None, reference=None):
        # An invalid or ambiguous replacement also revokes the previously approved terms.
        self.invalidate()
        if not self.store.dsn:
            return {"status": "database_required", "message": "Connect PostgreSQL to record a payment."}
        if not isinstance(customer, str) or not 2 <= len(customer.strip()) <= 100:
            return {"status": "missing", "message": "Name the customer who paid."}
        amount = amount_to_paise(amount_rupees)
        if amount is None:
            return {"status": "invalid_payment", "message": "Specify the exact positive amount received, in rupees and paise."}
        if method is None or method == "":
            method, method_label = "other", "Not specified"
        elif isinstance(method, str) and method in ("cash", "upi", "other"):
            method_label = {"cash":"Cash","upi":"UPI","other":"Other"}[method]
        else:
            return {"status": "invalid_payment", "message": "Say cash, UPI, another method, or leave it unspecified."}
        if reference is None:
            reference = ""
        elif not isinstance(reference, str) or len(reference) > 80 or any(ord(c) < 32 for c in reference):
            return {"status": "invalid_payment", "message": "Enter a valid transaction reference."}
        reference = reference.strip()
        if method == "upi" and not reference:
            return {"status": "missing_reference", "message": "Please give the UPI transaction reference."}
        record = self.store.resolve(customer.strip())
        if record["status"] != "verified":
            return record
        before = record["balance_paise"]
        if not before:
            return {"status": "no_balance", "message": "This customer has no outstanding balance. No payment recorded."}
        if before < amount:
            return {"status": "overpayment", "message": f"Only {money(before)} is outstanding. No payment recorded."}
        self._draft = PaymentDraft(uuid4(), secrets.token_urlsafe(16), self.clock() + 120,
            record["customer_id"], record["customer"], amount, before, method, method_label, reference)
        return self._draft.public()

    def approve(self, draft_id):
        draft = self._draft
        if not draft or not isinstance(draft_id, str) or len(draft_id) != len(draft.draft_id) or not draft_id.isascii() or not secrets.compare_digest(draft.draft_id, draft_id):
            return {"status": "stale", "message": "This payment draft is no longer current."}
        self.invalidate()
        if self.clock() >= draft.expires:
            return {"status": "expired", "message": "The payment draft expired. Prepare it again."}
        result = self.store.record_payment(
            draft.customer_id, draft.key, draft.amount, draft.balance, draft.method, draft.reference)
        if result["status"] in ("recorded", "already_recorded"):
            message = ("Received payment recorded. No money was moved." if result["status"] == "recorded"
                       else "Payment was already recorded. No duplicate was added.")
            return {"status": "payment_posted", "customer": draft.customer, "amount": money(draft.amount),
                    "balance": money(result["balance_paise"]), "receipt": "Payment "+draft.key.hex[:8].upper(),
                    "message": message}
        messages = {
            "changed": "The balance changed. Review a fresh payment draft.",
            "not_found": "The customer could not be found. No payment recorded.",
            "duplicate_reference": "That UPI reference has already been recorded.",
            "ledger_mismatch": "The ledger does not reconcile. Check it before recording a payment.",
            "overpayment": "The payment exceeds the outstanding balance.",
            "database_required": "Connect PostgreSQL to record a payment.",
        }
        return {**result, "message": messages.get(result["status"], "No payment was recorded.")}
