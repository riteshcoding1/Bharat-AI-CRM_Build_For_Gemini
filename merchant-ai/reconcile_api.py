"""Read back the posted ledger and record an explicit, already-received payment."""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, ConfigDict, Field


CustomerId = Annotated[int, Path(gt=0, le=9_007_199_254_740_991)]


class PaymentInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    payment_id: UUID
    amount_paise: int = Field(strict=True, gt=0, le=1_000_000_000)
    expected_balance_paise: int = Field(strict=True, ge=0, le=9_007_199_254_740_991)
    method: Literal["cash", "upi", "other"]
    reference: str = Field(default="", max_length=80)


def reconciliation_router(store, reviewer_mode=False):
    router = APIRouter(prefix="/reconciliation")

    def checked(result):
        errors = {
            "database_required": (503, "Connect PostgreSQL to view or record ledger entries."),
            "not_found": (404, "Customer not found."),
            "ledger_mismatch": (409, "Ledger does not reconcile. Investigate the flagged entries first."),
            "changed": (409, "Balance changed. Refresh the ledger before recording a payment."),
            "conflict": (409, "That payment key was already used for a different entry."),
            "duplicate_reference": (409, "That UPI reference has already been recorded."),
            "overpayment": (422, "Enter an amount greater than zero and no more than the outstanding balance."),
        }
        if result["status"] in errors:
            raise HTTPException(*errors[result["status"]])
        return result

    @router.get("/{customer_id}")
    def statement(customer_id: CustomerId):
        return checked(store.reconcile(customer_id))

    @router.post("/{customer_id}/payments", status_code=201)
    def record_payment(customer_id: CustomerId, p: PaymentInput):
        if reviewer_mode and (p.method!="cash" or p.reference):
            raise HTTPException(403,"Use a fictional cash repayment without a reference in the reviewer demo.")
        if p.method == "upi" and not p.reference:
            raise HTTPException(422, "Enter the UPI transaction reference.")
        return checked(store.record_payment(customer_id, p.payment_id, p.amount_paise,
            p.expected_balance_paise, p.method, p.reference))

    return router
