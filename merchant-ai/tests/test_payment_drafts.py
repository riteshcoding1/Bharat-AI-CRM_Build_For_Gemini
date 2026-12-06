import os
from unittest import TestCase, skipUnless
from uuid import uuid4

from payment_drafts import PaymentDrafts, amount_to_paise
from sales import Store


class Amount(TestCase):
    def test_exact_paise_not_rounded(self):
        self.assertEqual(amount_to_paise(1200),120000)
        self.assertEqual(amount_to_paise("119.07"),11907)
        for invalid in (False,True,0,-12,"89.001","nan","Inf",10000001,None,[]):
            self.assertIsNone(amount_to_paise(invalid),invalid)


@skipUnless(os.getenv("MERCHANT_TEST_DATABASE_URL"), "use isolated PostgreSQL")
class PaymentDraftFlow(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store=Store(os.environ["MERCHANT_TEST_DATABASE_URL"])
        cls.store.initialize()

    def setUp(self):
        self.customer=self.store.add_customer("Voice Payment Customer",f"voice-{uuid4().hex}@example.test",None)
        self.id=self.customer["id"]
        self.query=self.customer["email"]
        with self.store.connect() as db:
            db.execute("UPDATE merchant_customer SET opening_paise=%s WHERE id=%s",(125000,self.id))
        self.now=1000
        self.drafts=PaymentDrafts(self.store,clock=lambda:self.now)

    def test_review_payment_only_post_once(self):
        draft=self.drafts.prepare(self.query,1200)
        self.assertEqual((draft["kind"],draft["method"],draft["method_label"]),("payment","other","Not specified"))
        self.assertEqual((draft["amount"],draft["previous_balance"],draft["new_balance"]),("₹1,200","₹1,250","₹50"))
        self.assertIn("अभी दर्ज नहीं किया है",draft["readback_hi"])
        self.assertEqual(self.store.resolve_id(self.id)["balance_paise"],125000)
        self.assertEqual(self.drafts.approve("é"*22)["status"],"stale")
        posted=self.drafts.approve(draft["draft_id"])
        self.assertEqual((posted["status"],posted["balance"]),("payment_posted","₹50"))
        self.assertEqual(self.drafts.approve(draft["draft_id"])["status"],"stale")
        statement=self.store.reconcile(self.id)
        self.assertEqual((statement["balance_paise"],len(statement["entries"])),(5000,1))

    def test_ambiguity_invalid_amount_missing_upi_reference_revoke_prior(self):
        earlier=self.drafts.prepare(self.query,200)
        self.assertEqual(self.drafts.prepare("Rahul",200)["status"],"ambiguous")
        self.assertEqual(self.drafts.approve(earlier["draft_id"])["status"],"stale")
        self.assertEqual(self.drafts.prepare(self.query,1251)["status"],"overpayment")
        self.assertEqual(self.drafts.prepare(self.query,200,"upi")["status"],"missing_reference")
        self.assertEqual(self.store.resolve_id(self.id)["balance_paise"],125000)

    def test_expired_and_balance_changed_fail_closed(self):
        expiring=self.drafts.prepare(self.query,200,"cash")
        self.now+=120
        self.assertEqual(self.drafts.approve(expiring["draft_id"])["status"],"expired")
        stale=self.drafts.prepare(self.query,200,"cash")
        self.assertEqual(self.store.record_payment(self.id,uuid4(),20000,125000,"cash","")["status"],"recorded")
        self.assertEqual(self.drafts.approve(stale["draft_id"])["status"],"changed")
        self.assertEqual(self.store.resolve_id(self.id)["balance_paise"],105000)
