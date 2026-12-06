import os
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase, skipUnless
from unittest.mock import patch

from fastapi.testclient import TestClient
import app
from sales import Store

@skipUnless(os.getenv("MERCHANT_TEST_DATABASE_URL"), "Run isolated PostgreSQL tests")
class ReviewDemo(TestCase):
    def test_quota_is_atomic(self):
        store=Store(os.environ["MERCHANT_TEST_DATABASE_URL"])
        store.initialize()
        with store.connect() as db:
            db.execute("DELETE FROM merchant_review_quota")
        self.addCleanup(self.clean,store)
        with ThreadPoolExecutor(max_workers=5) as pool:
            self.assertEqual(sum(pool.map(store.take_review_session,[3]*7)),3)

    def clean(self,store):
        with store.connect() as db:
            db.execute("DELETE FROM merchant_review_quota")

    def test_public_demo_rejects_contact_and_catalogue_creation(self):
        with patch.object(app,"REVIEWER_MODE",True):
            client=TestClient(app.app)
            self.assertEqual(client.post("/customers",json={"name":"Sample Only","email":"contact@example.test"}).status_code,403)
            item={"sku":"TEST-PUBLIC","name":"Sample","unit":"kg","package_grams":0,"price_paise":100,"stock_milli":1000}
            self.assertEqual(client.post("/catalogue",json=item).status_code,403)
