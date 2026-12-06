import unittest
from ledger import Drafts, lookup
from app import tool_dispatch

class Ledger(unittest.TestCase):
    def test_seeded_cases(self):
        for query, result in [
            ("Rahul Sharma", ("verified",125000)), ("राहुल वर्मा",("verified",85000)),
            ("Ritesh Patil",("verified",150000)), ("Priya Shah",("verified",0)),
            ("Meena Joshi",("verified",42000)), ("Amit Desai",("verified",50000)),
            ("Sana Khan",("verified",125000)), ("Neha Kulkarni",("verified",25000)),
            ("Rahul",("ambiguous",None)), ("Unknown Shop",("not_found",None)),
        ]:
            with self.subTest(query=query):
                found=lookup(query)
                self.assertEqual((found["status"],found.get("balance_paise")),result)
        self.assertEqual(lookup("rahul")["choices"],["Rahul Sharma","Rahul Verma"])

    def test_replacement_requires_fresh_approval(self):
        ledger=Drafts()
        first=ledger.prepare("Rahul Sharma")
        ledger.invalidate()
        newer=ledger.prepare("Ritesh Patil")
        self.assertEqual(ledger.approve(first["draft_id"])["status"],"stale")
        self.assertEqual(ledger.approve(newer["draft_id"])["status"],"simulated")
        self.assertEqual(ledger.approve(newer["draft_id"])["status"],"stale")

    def test_ambiguous_replacement_clears_previous_draft(self):
        ledger=Drafts()
        older=ledger.prepare("Ritesh Patil")
        self.assertEqual(ledger.prepare("Rahul")["status"],"ambiguous")
        self.assertEqual(ledger.approve(older["draft_id"])["status"],"stale")

    def test_zero_and_expiry(self):
        now=[1]
        ledger=Drafts(clock=lambda:now[0])
        self.assertEqual(ledger.prepare("Priya Shah")["status"],"no_balance")
        draft=ledger.prepare("Ritesh Patil")
        now[0]+=121
        self.assertEqual(ledger.approve(draft["draft_id"])["status"],"expired")

    def test_model_can_neither_choose_amount_nor_approve(self):
        ledger=Drafts()
        draft=tool_dispatch(ledger,"prepare_reminder",{"customer":"Ritesh Patil","amount":99,"language":"hi"})
        self.assertEqual(draft["amount"],"₹1,500")
        self.assertEqual(tool_dispatch(ledger,"approve",{"customer":"Ritesh Patil"})["status"],"unsupported")
        self.assertEqual(tool_dispatch(ledger,"lookup_balance",{"customer":2})["status"],"missing")
