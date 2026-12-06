from concurrent.futures import ThreadPoolExecutor
import os
from unittest import TestCase, skipUnless
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from reconcile_api import reconciliation_router
from sales import Conversation, Store, execute_tool


@skipUnless(os.getenv("MERCHANT_TEST_DATABASE_URL"), "use isolated PostgreSQL")
class Reconciliation(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = Store(os.environ["MERCHANT_TEST_DATABASE_URL"])
        cls.store.initialize()
        app = FastAPI()
        app.include_router(reconciliation_router(cls.store))
        cls.client = TestClient(app)

    def setUp(self):
        # Independent fixtures: all affected payments and sales are isolated to this customer.
        email = f"reconcile-{uuid4().hex}@example.test"
        self.customer = self.store.add_customer("Payment Test Customer", email, None)
        self.cid = self.customer["id"]
        self.path = f"/reconciliation/{self.cid}"
        with self.store.connect() as db:
            db.execute("UPDATE merchant_customer SET opening_paise=%s WHERE id=%s",(125000,self.cid))

    def test_sale_payment_statement_and_voice_share_customer_balance(self):
        c = Conversation(self.store)
        slip = c.new_sale("Payment Test Customer","rice",2,customer_id=self.cid)
        self.assertEqual(c.approve(slip["draft_id"])["status"],"posted")
        self.assertEqual(self.client.get(self.path).json()["balance_paise"],137000)
        self.assertEqual(self.client.post(self.path+"/payments",json={
            "payment_id":str(uuid4()),"amount_paise":50000,"expected_balance_paise":137000,"method":"cash"
        }).status_code,201)
        report=self.client.get(self.path).json()
        self.assertEqual((report["opening_paise"],report["sales_paise"],report["payments_paise"],report["balance_paise"]),
                         (125000,12000,50000,87000))
        self.assertTrue(report["matched"])
        self.assertEqual([row["kind"] for row in report["entries"]],["payment","sale"])
        voice=execute_tool(c,"lookup_balance",{"customer":self.customer["email"]})
        self.assertEqual(voice["balance_paise"],87000)
        self.assertIn("870 रुपये",voice["readback_hi"])
        with self.store.connect() as db:
            db.execute("UPDATE merchant_ledger_sale SET total_paise=total_paise+1 WHERE customer_id=%s",(self.cid,))
        self.assertFalse(self.client.get(self.path).json()["matched"])
        self.assertEqual(self.store.record_payment(self.cid,uuid4(),1,87001,"cash","")["status"],
                         "ledger_mismatch")

    def test_payment_conflicts_and_stale_sale(self):
        c = Conversation(self.store)
        slip = c.new_sale("Payment Test Customer","rice",2,customer_id=self.cid)
        key=uuid4()
        payload={"payment_id":str(key),"amount_paise":10000,"expected_balance_paise":125000,
                 "method":"upi","reference":"TEST-"+key.hex}
        first=self.client.post(self.path+"/payments",json=payload)
        self.assertEqual(first.json()["status"],"recorded")
        self.assertEqual(self.client.post(self.path+"/payments",json=payload).json()["status"],"already_recorded")
        self.assertEqual(self.client.post(self.path+"/payments",json={**payload,"amount_paise":10001}).status_code,409)
        self.assertEqual(self.client.post(self.path+"/payments",json={**payload,"payment_id":str(uuid4()),
            "expected_balance_paise":115000}).status_code,409)
        self.assertEqual(self.client.post(self.path+"/payments",json={**payload,"payment_id":str(uuid4()),
            "expected_balance_paise":115000,"amount_paise":115001}).status_code,422)
        self.assertEqual(c.approve(slip["draft_id"])["status"],"changed")
        self.assertEqual(self.client.get(self.path).json()["balance_paise"],115000)

    def test_concurrent_distinct_payments_cannot_use_same_opening_balance(self):
        def payment(_):
            return self.store.record_payment(self.cid,uuid4(),100000,125000,"cash","")["status"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses=list(pool.map(payment,range(2)))
        self.assertEqual(sorted(statuses),["changed","recorded"])
        self.assertEqual(self.store.resolve_id(self.cid)["balance_paise"],25000)
