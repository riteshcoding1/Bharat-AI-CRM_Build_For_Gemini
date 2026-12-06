from concurrent.futures import ThreadPoolExecutor
import os
from unittest import TestCase, skipUnless
from unittest.mock import patch
import app as module
from fastapi.testclient import TestClient
from app import app
from sales import Conversation, Store, execute_tool, quantity_milli, spoken_money

class Validation(TestCase):
    def test_readback_keeps_rupees_and_paise_exact(self):
        self.assertEqual(spoken_money(125050),"1250 रुपये और 50 पैसे")
        self.assertEqual(spoken_money(100),"1 रुपये")
        c=Conversation(Store(""))
        ambiguous=execute_tool(c,"lookup_balance",{"customer":"Rahul"})
        self.assertEqual(ambiguous["status"],"ambiguous")
        self.assertNotIn("readback_hi",ambiguous)

    def test_strict_quantities(self):
        for value in (-1,0,True,False,"NaN","Infinity",0.01,"1.234",100.1,""):
            self.assertIsNone(quantity_milli(value),value)
        self.assertEqual(quantity_milli("0.1"),100)
        self.assertEqual(quantity_milli("2.5"),2500)

    def test_frontend_and_health(self):
        client=TestClient(app)
        self.assertEqual(client.get("/health").status_code,200)
        self.assertIn('Rice',[i["product"] for i in client.get("/catalogue").json()["products"]])
        self.assertIn("Bharat AI CRM | Choose your business",client.get("/").text)

    def test_sale_requires_database(self):
        c=Conversation(Store(""))
        self.assertEqual(c.new_sale("Rahul Sharma","rice",2)["status"],"database_required")

@skipUnless(os.getenv("MERCHANT_TEST_DATABASE_URL"),"use the isolated PostgreSQL test runner")
class PostgreSQL(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store=Store(os.environ["MERCHANT_TEST_DATABASE_URL"])
        cls.store.initialize()

    def setUp(self):
        with self.store.connect() as db:
            db.execute("DELETE FROM merchant_ledger_sale")
            db.execute("DELETE FROM merchant_sale_slip")
            db.execute("UPDATE merchant_item SET stock_milli=100000 WHERE sku IN ('RICE-LOOSE','SUGAR-LOOSE','OIL-LOOSE')")

    def test_full_correction_approval_and_reminder(self):
        c=Conversation(self.store)
        first=execute_tool(c,"prepare_credit_sale",{"customer":"Rahul Sharma","product":"चावल","quantity":2,"price":99999})
        self.assertEqual((first["amount"],first["new_balance"]),("₹120","₹1,370"))
        self.assertEqual(self.store.resolve("Rahul Sharma")["balance_paise"],125000)
        c.start_turn()
        fixed=execute_tool(c,"revise_credit_sale",{"quantity":3})
        self.assertEqual((fixed["quantity"],fixed["amount"],fixed["new_balance"]),("3","₹180","₹1,430"))
        self.assertEqual(c.approve(first["draft_id"])["status"],"stale")
        self.assertEqual(execute_tool(c,"approve",{"customer":"Rahul Sharma"})["status"],"unsupported")
        posted=c.approve(fixed["draft_id"])
        self.assertEqual((posted["status"],posted["balance"]),("posted","₹1,430"))
        self.assertEqual(c.approve(fixed["draft_id"])["status"],"stale")
        self.assertEqual(Conversation(self.store).store.resolve("राहुल शर्मा")["balance_paise"],143000)
        c.start_turn()
        remind=execute_tool(c,"prepare_reminder",{"customer":"Rahul Sharma","language":"hi"})
        self.assertIn("₹1,430",remind["message"])
        self.assertEqual(c.approve(remind["draft_id"])["status"],"simulated")

    def test_ambiguous_or_cancelled_sale_never_posts(self):
        c=Conversation(self.store)
        result=c.new_sale("Rahul","rice",2)
        self.assertEqual(result["choices"],["Rahul Sharma","Rahul Verma"])
        draft=c.new_sale("Rahul Verma","rice",2)
        execute_tool(c,"cancel_draft",{})
        self.assertEqual(c.approve(draft["draft_id"])["status"],"stale")
        self.assertEqual(c.revise_sale(3)["status"],"no_pending_sale")
        self.assertEqual(self.store.resolve("Rahul Verma")["balance_paise"],85000)

    def test_expired_sale_never_posts(self):
        now=[1]
        c=Conversation(self.store,clock=lambda:now[0])
        draft=c.new_sale("Rahul Sharma","rice",2)
        now[0]+=121
        self.assertEqual(c.approve(draft["draft_id"])["status"],"expired")
        self.assertEqual(self.store.resolve("Rahul Sharma")["balance_paise"],125000)

    def test_concurrent_stale_review_is_rejected(self):
        a,b=Conversation(self.store),Conversation(self.store)
        d1=a.new_sale("Rahul Sharma","rice",2)
        d2=b.new_sale("Rahul Sharma","oil",1)
        with ThreadPoolExecutor(max_workers=2) as pool:
            x=pool.submit(a.approve,d1["draft_id"])
            y=pool.submit(b.approve,d2["draft_id"])
            pair=[x.result()["status"],y.result()["status"]]
        self.assertCountEqual(pair,["posted","changed"])
        self.assertIn(self.store.resolve("Rahul Sharma")["balance_paise"],[137000,140000])

    def test_database_prevents_repeat_id(self):
        c=Conversation(self.store)
        sale=c.new_sale("Rahul Sharma","rice",2)
        self.assertEqual(self.store.post(sale)["status"],"posted")
        self.assertEqual(self.store.post(sale)["status"],"stale")
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM merchant_ledger_sale").fetchone()[0],1)

    def test_new_customer_available_without_restart(self):
        with patch.object(module,"STORE",self.store):
            client=TestClient(app)
            r=client.post("/customers",json={"name":"Rahul Sharma","email":"newshop@example.test","phone":""})
            self.assertEqual(r.status_code,201)
            cid=r.json()["id"]
            self.assertEqual(client.post("/customers",json={"name":"Other","email":"NEWSHOP@example.test"}).status_code,409)
            self.assertEqual(self.store.resolve("Rahul Sharma")["status"],"ambiguous")
            self.assertEqual(self.store.resolve("NEWSHOP@example.test")["customer_id"],cid)
            c=Conversation(self.store)
            d=c.new_sale("newshop@example.test","rice",2)
            c.start_turn()
            amended=c.revise_sale(3)
            self.assertEqual(amended["customer_id"],cid)
            self.assertEqual(c.approve(d["draft_id"])["status"],"stale")
            self.assertEqual(c.approve(amended["draft_id"])["status"],"posted")
            self.assertEqual(self.store.resolve("newshop@example.test")["balance_paise"],18000)
        with self.store.connect() as db:
            db.execute("DELETE FROM merchant_ledger_sale WHERE customer_id=%s",(cid,))
            db.execute("DELETE FROM merchant_sale_slip WHERE customer_id=%s",(cid,))
            db.execute("DELETE FROM merchant_customer WHERE id=%s",(cid,))

    def test_packs_are_distinct_and_stock_is_atomic(self):
        c=Conversation(self.store)
        self.assertEqual(self.store.find_item("Nirma")["status"],"ambiguous_item")
        self.assertEqual(c.new_sale("Meena Joshi","1 kg Nirma",0.5)["status"],"invalid_sale")
        first=c.new_sale("Meena Joshi","1 kg Nirma",2)
        second=c.new_sale("Meena Joshi","Nirma 2 kg",1)
        self.assertEqual((first["sku"],first["amount"]),("NIRMA-1KG","₹170"))
        self.assertEqual((second["sku"],second["amount"]),("NIRMA-2KG","₹160"))
        self.assertEqual(c.approve(first["draft_id"])["status"],"stale")
        before1=self.store.find_item("NIRMA-1KG")["stock_milli"]
        before2=self.store.find_item("NIRMA-2KG")["stock_milli"]
        self.assertEqual(c.approve(second["draft_id"])["status"],"posted")
        self.assertEqual(self.store.find_item("NIRMA-1KG")["stock_milli"],before1)
        self.assertEqual(self.store.find_item("NIRMA-2KG")["stock_milli"],before2-1000)

    def test_api_adds_distinct_sku_and_rejects_invalid_packages(self):
        with patch.object(module,"STORE",self.store):
            client=TestClient(app)
            data={"sku":"NIRMA-500G","name":"Nirma","brand":"Nirma","unit":"pack","package_grams":500,
                  "price_paise":4100,"stock_milli":2000}
            self.assertEqual(client.post("/catalogue",json={**data,"package_grams":0}).status_code,422)
            self.assertEqual(client.post("/catalogue",json={**data,"stock_milli":2500}).status_code,422)
            self.assertEqual(client.post("/catalogue",json=data).status_code,201)
            self.assertEqual(client.post("/catalogue",json=data).status_code,409)
            self.assertEqual(self.store.find_item("Nirma 500 g")["sku"],"NIRMA-500G")
            draft=Conversation(self.store).new_sale("Meena Joshi","Nirma 500 g",3)
            self.assertEqual(draft["status"],"insufficient_stock")

    def test_loose_sugar_shares_sku_and_changes_quantity(self):
        c=Conversation(self.store)
        a=c.new_sale("Meena Joshi","sugar",1)
        b=c.new_sale("Meena Joshi","cheeni",2)
        self.assertEqual((a["sku"],b["sku"]),("SUGAR-LOOSE","SUGAR-LOOSE"))
        self.assertEqual((a["amount"],b["amount"]),("₹48","₹96"))


    def test_multi_item_correct_add_remove_and_post_once(self):
        c=Conversation(self.store)
        draft=execute_tool(c,"prepare_udhaari_slip",{"customer":"Rahul Sharma","entries":[
            {"product":"cheeni","quantity":2,"unit":"kg"},{"product":"tel","quantity":2,"unit":"L"}]})
        self.assertEqual((draft["amount"],draft["new_balance"]),("₹396","₹1,646"))
        self.assertEqual(self.store.resolve("Rahul Sharma")["balance_paise"],125000)
        c.start_turn()
        corrected=execute_tool(c,"edit_udhaari_slip",{"changes":[
            {"operation":"set","product":"sugar","quantity":3,"unit":"kg"},
            {"operation":"add","product":"tel","quantity":1,"unit":"L"},
            {"operation":"add","product":"1 kg Nirma","quantity":1,"unit":"pack"}]})
        self.assertEqual([x["quantity"] for x in corrected["lines"]],["3","3","1"])
        self.assertEqual([x["kind"] for x in corrected["changes"]],["updated","updated","added"])
        c.start_turn()
        final=c.edit_slip([{"operation":"remove","product":"1 kg Nirma"}])
        self.assertEqual([(x["sku"],x["quantity"]) for x in final["lines"]],[("SUGAR-LOOSE","3"),("OIL-LOOSE","3")])
        self.assertEqual(c.approve(draft["draft_id"])["status"],"stale")
        self.assertEqual(c.approve(corrected["draft_id"])["status"],"stale")
        receipt=c.approve(final["draft_id"])
        self.assertEqual((receipt["status"],receipt["line_count"],receipt["balance"]),("posted",2,"₹1,844"))
        self.assertEqual(c.approve(final["draft_id"])["status"],"stale")
        self.assertEqual(self.store.post(final)["status"],"stale")
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM merchant_sale_slip").fetchone()[0],1)
            self.assertEqual(db.execute("SELECT sum(total_paise) FROM merchant_ledger_sale").fetchone()[0],59400)
        self.assertEqual(self.store.find_item("sugar")["stock_milli"],97000)
        self.assertEqual(self.store.find_item("oil")["stock_milli"],97000)

    def test_wrong_unit_late_in_entry_or_edit_never_implicitly_posts(self):
        c=Conversation(self.store)
        sugar={"product":"cheeni","quantity":2,"unit":"kg"}
        oil={"product":"tel","quantity":2,"unit":"kg"}
        first=c.new_slip("Rahul Sharma",[sugar,oil])
        self.assertEqual((first["status"],first["expected_unit"]),("unit_mismatch","L"))
        self.assertIsNone(c.sale)
        d=c.new_slip("Rahul Sharma",[sugar,{**oil,"unit":"L"}])
        c.start_turn()
        rejected=c.edit_slip([{**sugar,"quantity":3,"operation":"set"},{**oil,"operation":"set"}])
        self.assertEqual(rejected["status"],"unit_mismatch")
        self.assertEqual(c.approve(d["draft_id"])["status"],"stale")
        self.assertEqual(c.previous_sale["lines"][0]["quantity"],"2")
        repaired=c.edit_slip([{**oil,"unit":"L","operation":"set","quantity":1}])
        self.assertEqual([x["quantity"] for x in repaired["lines"]],["2","1"])
        self.assertEqual(self.store.resolve("Rahul Sharma")["balance_paise"],125000)

    def test_late_stock_or_price_failure_leaves_other_lines_unchanged(self):
        for changed in ("stock","price"):
            c=Conversation(self.store)
            draft=c.new_slip("Rahul Sharma",[
                {"product":"cheeni","quantity":2,"unit":"kg"},{"product":"tel","quantity":2,"unit":"L"}])
            try:
                with self.store.connect() as db:
                    if changed=="stock":
                        db.execute("UPDATE merchant_item SET stock_milli=500 WHERE sku='OIL-LOOSE'")
                    else:
                        db.execute("UPDATE merchant_item SET price_paise=15100 WHERE sku='OIL-LOOSE'")
                self.assertEqual(c.approve(draft["draft_id"])["status"],"changed")
                self.assertEqual(self.store.find_item("sugar")["stock_milli"],100000)
                self.assertEqual(self.store.resolve("Rahul Sharma")["balance_paise"],125000)
                with self.store.connect() as db:
                    self.assertEqual(db.execute("SELECT count(*) FROM merchant_sale_slip").fetchone()[0],0)
                    self.assertEqual(db.execute("SELECT count(*) FROM merchant_ledger_sale").fetchone()[0],0)
            finally:
                with self.store.connect() as db:
                    db.execute("UPDATE merchant_item SET stock_milli=100000,price_paise=15000 WHERE sku='OIL-LOOSE'")

    def test_plain_hindi_atta_and_rice_draft_without_brand(self):
        c=Conversation(self.store)
        result=execute_tool(c,"prepare_udhaari_slip",{"customer":"Rahul Sharma","entries":[
            {"product":"आटा","quantity":2,"unit":"kg"},
            {"product":"खुले चावल","quantity":2,"unit":"kg"}]})
        self.assertEqual(result["status"],"draft")
        self.assertEqual(result["amount"],"₹204")
        self.assertEqual([line["sku"] for line in result["lines"]],["ATTA-LOOSE","RICE-LOOSE"])
        self.assertIn("2 किलो खुला आटा",result["readback_hi"])
        self.assertEqual(self.store.resolve("Rahul Sharma")["balance_paise"],125000)

    def test_weight_disambiguates_loose_and_pack_but_never_substitutes_brand(self):
        self.store.add_item("TEST-ATTA-2KG","Test brand atta",2000,"pack",11000,5000,["आटा","test brand atta"])
        try:
            self.assertEqual(self.store.find_item("आटा","kg")["sku"],"ATTA-LOOSE")
            self.assertEqual(self.store.find_item("आटा","pack")["sku"],"TEST-ATTA-2KG")
            self.assertEqual(self.store.find_item("आटा")["status"],"ambiguous_item")
            c=Conversation(self.store)
            result=execute_tool(c,"prepare_udhaari_slip",{"customer":"Rahul Sharma","entries":[
                {"product":"नया ब्रांड आटा","quantity":2,"unit":"kg"}]})
            self.assertEqual(result["status"],"item_not_found")
            self.assertFalse(result["retryable"])
            self.assertEqual(result["readback_hi"],"यह एक प्रोटोटाइप है। नया ब्रांड आटा अभी उपलब्ध नहीं है।")
            self.assertIsNone(c.sale)
        finally:
            with self.store.connect() as db:
                db.execute("DELETE FROM merchant_item WHERE sku='TEST-ATTA-2KG'")

    def test_demo_seed_brands_and_runtime_stock_entry(self):
        self.assertEqual(self.store.find_item("चीनी","kg")["brand"],"Generic")
        self.assertEqual(self.store.find_item("मधुर चीनी","pack")["brand"],"Madhur")
        self.assertEqual(self.store.find_item("पतंजलि आटा","pack")["sku"],"PATANJALI-ATTA-2KG")
        self.assertEqual(self.store.find_item("आशीर्वाद आटा","pack")["status"],"ambiguous_item")
        self.assertEqual(self.store.find_item("आशीर्वाद आटा 5 किलो","pack")["sku"],"AASHIRVAAD-ATTA-5KG")
        self.assertEqual(self.store.find_item("बासमती चावल","kg")["brand"],"Generic")
        self.assertEqual(self.store.find_item("नई दाल")["status"],"item_not_found")
        try:
            with patch.object(module,"STORE",self.store):
                response=TestClient(app).post("/catalogue",json={
                    "sku":"TEST-NAYI-DAL","name":"New dal","unit":"kg","brand":"",
                    "package_grams":0,"price_paise":9500,"stock_milli":2000,"aliases":["नई दाल"]})
            self.assertEqual(response.status_code,201)
            self.assertEqual(response.json()["brand"],"Generic")
            result=Conversation(self.store).new_slip("Rahul Sharma",[
                {"product":"नई दाल","quantity":1,"unit":"kg"}])
            self.assertEqual(result["lines"][0]["brand"],"Generic")
            self.assertEqual(result["amount"],"₹95")
        finally:
            with self.store.connect() as db:
                db.execute("DELETE FROM merchant_item WHERE sku='TEST-NAYI-DAL'")

    def test_duplicate_aliases_and_unselected_pack_are_rejected(self):
        c=Conversation(self.store)
        result=c.new_slip("Rahul Sharma",[
            {"product":"sugar","quantity":1,"unit":"kg"},{"product":"cheeni","quantity":2,"unit":"kg"}])
        self.assertEqual(result["status"],"duplicate_item")
        self.assertIsNone(c.sale)
        result=c.new_slip("Rahul Sharma",[{"product":"Nirma","quantity":2,"unit":"pack"}])
        self.assertEqual(result["status"],"ambiguous_item")

    def test_hold_rejects_click_until_clarification(self):
        c=Conversation(self.store)
        draft=c.new_slip("Rahul Sharma",[
            {"product":"cheeni","quantity":2,"unit":"kg"},{"product":"tel","quantity":2,"unit":"L"}])
        c.start_turn()
        self.assertEqual(execute_tool(c,"hold_udhaari_slip",{})["status"],"clarification_required")
        self.assertEqual(c.approve(draft["draft_id"])["status"],"stale")
        c.start_turn()
        corrected=c.edit_slip([{"product":"cheeni","quantity":3,"unit":"kg","operation":"set"}])
        self.assertEqual(c.approve(corrected["draft_id"])["status"],"posted")


    def test_reminder_does_not_replace_a_pending_slip(self):
        c=Conversation(self.store)
        draft=c.new_slip("Rahul Sharma",[{"product":"cheeni","quantity":2,"unit":"kg"}])
        c.start_turn()
        self.assertEqual(c.prepare("Rahul Sharma","hi")["status"],"pending_slip")
        self.assertEqual(c.approve(draft["draft_id"])["status"],"posted")

    def test_old_sale_without_a_slip_is_counted_after_upgrade(self):
        cid=self.store.resolve("Rahul Sharma")["customer_id"]
        with self.store.connect() as db:
            db.execute("""INSERT INTO merchant_ledger_sale
                (id,customer_id,sku,quantity_milli,unit_price_paise,total_paise,balance_before_paise)
                VALUES ('old-fixture',%s,'SUGAR-LOOSE',1000,4800,4800,125000)""",(cid,))
        self.store.initialize()
        c=Conversation(self.store)
        d=c.new_slip("Rahul Sharma",[{"product":"cheeni","quantity":2,"unit":"kg"}])
        self.assertEqual(d["balance_paise"],129800)
        self.assertEqual(c.approve(d["draft_id"])["balance"],"₹1,394")
