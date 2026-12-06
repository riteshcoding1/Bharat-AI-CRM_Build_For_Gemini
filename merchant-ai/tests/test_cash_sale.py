import os
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase,skipUnless
from sales import Conversation,Store,execute_tool

DSN=os.getenv("MERCHANT_TEST_DATABASE_URL")
RICE=[{"product":"चावल","quantity":2,"unit":"kg"}]

@skipUnless(DSN,"Run isolated PostgreSQL tests")
class CashSale(TestCase):
    def setUp(self):
        self.store=Store(DSN);self.store.initialize()
        self.before=self.store.find_item("RICE-LOOSE")["stock_milli"]
        self.dues=self.store.resolve("Rahul Sharma")["balance_paise"]
        with self.store.connect() as db:
            db.execute("DELETE FROM merchant_cash_sale")

    def tearDown(self):
        with self.store.connect() as db:
            db.execute("DELETE FROM merchant_cash_sale")
            db.execute("UPDATE merchant_item SET stock_milli=%s WHERE sku='RICE-LOOSE'",(self.before,))

    def test_balance_has_verified_english_and_hindi_readbacks(self):
        text=execute_tool(Conversation(self.store),"lookup_balance",{"customer":"Rahul Sharma"})
        self.assertEqual(text["readback_en"],"Rahul Sharma has an outstanding balance of ₹1,250.")
        self.assertIn("बाकी है",text["readback_hi"])

    def test_cash_receipt_without_touching_customer_ledger(self):
        c=Conversation(self.store)
        d=execute_tool(c,"prepare_cash_sale",{"entries":RICE})
        self.assertEqual((d["kind"],d["amount"]),("cash","₹120"))
        self.assertNotIn("customer_id",d)
        self.assertIn("नकद बिल",d["readback_hi"])
        self.assertNotIn("दर्ज कर लें?",d["readback_hi"])
        self.assertEqual(self.store.find_item("RICE-LOOSE")["stock_milli"],self.before)
        r=c.approve(d["draft_id"])
        self.assertEqual((r["status"],r["amount"]),("cash_posted","₹120"))
        self.assertEqual(r["receipt_lines"][0]["quantity"],"2")
        self.assertEqual(self.store.resolve("Rahul Sharma")["balance_paise"],self.dues)
        self.assertEqual(self.store.find_item("RICE-LOOSE")["stock_milli"],self.before-2000)
        self.assertEqual(c.approve(d["draft_id"])["status"],"stale")
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT total_paise FROM merchant_cash_sale").fetchone()[0],12000)

    def test_two_cash_approvals_cannot_deduct_stock_twice(self):
        c=Conversation(self.store)
        draft=c.new_slip(None,RICE,cash=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(self.store.post,(draft,draft)))
        self.assertEqual(sorted(r["status"] for r in results),["cash_posted","stale"])
        self.assertEqual(self.store.find_item("RICE-LOOSE")["stock_milli"],self.before-2000)

    def test_cash_edit_stays_cash_and_stale_price_does_not_post(self):
        c=Conversation(self.store)
        c.new_slip(None,RICE,cash=True)
        d=c.edit_slip([{"operation":"set","product":"चावल","quantity":1,"unit":"kg"}])
        self.assertEqual((d["kind"],d["amount"]),("cash","₹60"))
        with self.store.connect() as db:
            db.execute("UPDATE merchant_item SET stock_milli=0 WHERE sku='RICE-LOOSE'")
        self.assertEqual(c.approve(d["draft_id"])["status"],"changed")
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM merchant_cash_sale").fetchone()[0],0)

    def test_viewing_current_credit_bill_never_saves_or_switches(self):
        c=Conversation(self.store)
        credit=c.new_slip("Rahul Sharma",RICE)
        read=execute_tool(c,"read_udhaari_slip",{})
        self.assertEqual(read["status"],"slip_readback")
        self.assertIn("अभी दर्ज नहीं किया है",read["readback_hi"])
        self.assertNotIn("दर्ज कर लें?",read["readback_hi"])
        self.assertEqual(c.sale["draft_id"],credit["draft_id"])
        self.assertEqual(self.store.resolve("Rahul Sharma")["balance_paise"],self.dues)
        self.assertEqual(self.store.find_item("RICE-LOOSE")["stock_milli"],self.before)

    def test_explicit_switch_to_direct_cash_requotes_and_revokes_credit_draft(self):
        c=Conversation(self.store)
        credit=c.new_slip("Rahul Sharma",RICE)
        cash=execute_tool(c,"prepare_cash_sale",{"use_current":True})
        self.assertNotEqual(cash["draft_id"],credit["draft_id"])
        self.assertEqual((cash["kind"],cash["amount"],cash["cash_received"]),("cash","₹120",False))
        self.assertEqual(c.approve(credit["draft_id"])["status"],"stale")
        self.assertEqual(c.approve(cash["draft_id"])["status"],"cash_posted")
        receipt=execute_tool(c,"read_udhaari_slip",{})
        self.assertEqual((receipt["status"],receipt["bill"]["amount"]),("saved_bill_readback","₹120"))
        self.assertEqual(self.store.resolve("Rahul Sharma")["balance_paise"],self.dues)
