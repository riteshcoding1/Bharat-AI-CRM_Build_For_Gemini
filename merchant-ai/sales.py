"""PostgreSQL-backed demo sales; Gemini may propose, only the review UI can post."""
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Callable
import os
import secrets
import time

import psycopg
from psycopg.types.json import Jsonb
from ledger import Drafts, LEDGER, lookup, money, normalize
from demo_catalogue import DEMO_ITEMS
from reminder_email import SCHEMA as EMAIL_SCHEMA

# Starting fixtures are imported into empty tables. Operators can add new records at runtime.
# SKU, product family, package size (grams), unit, price in paise, stock in sale-unit thousandths, aliases.
ITEMS = (
    ("RICE-LOOSE", "Rice", 0, "kg", 6000, 100000, ("chawal", "चावल", "khula chawal", "खुले चावल", "खुला चावल"), "Generic"),
    ("SUGAR-LOOSE", "Sugar", 0, "kg", 4800, 100000, ("cheeni", "chini", "चीनी", "खुली चीनी"), "Generic"),
    ("ATTA-LOOSE", "Loose atta", 0, "kg", 4200, 100000, ("atta", "aata", "आटा", "आटे", "khula atta", "खुला आटा", "wheat flour", "गेहूँ का आटा"), "Generic"),
    ("OIL-LOOSE", "Cooking oil", 0, "L", 15000, 100000, ("oil", "tel", "तेल"), "Generic"),
    ("NIRMA-1KG", "Nirma", 1000, "pack", 8500, 20000, ("nirma 1 kg","1 kg nirma","nirma 1kg"), "Nirma"),
    ("NIRMA-2KG", "Nirma", 2000, "pack", 16000, 12000, ("nirma 2 kg","2 kg nirma","nirma 2kg"), "Nirma"),
)

SCHEMA = (
    # Email table is added after the customer table it references.
    """CREATE TABLE IF NOT EXISTS merchant_customer (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, name text NOT NULL,
        fixture_key text UNIQUE, aliases text[] NOT NULL DEFAULT '{}',
        email text UNIQUE, phone text UNIQUE, opening_paise bigint NOT NULL DEFAULT 0 CHECK(opening_paise>=0))""",
    """CREATE TABLE IF NOT EXISTS merchant_item (
        sku text PRIMARY KEY, name text NOT NULL, package_grams integer NOT NULL CHECK(package_grams>=0),
        unit text NOT NULL CHECK(unit IN ('kg','L','pack')), price_paise integer NOT NULL CHECK(price_paise>0),
        stock_milli integer NOT NULL CHECK(stock_milli>=0), aliases text[] NOT NULL DEFAULT '{}',
        CHECK((unit='pack' AND package_grams>0 AND stock_milli%1000=0) OR (unit!='pack' AND package_grams=0)))""",
    "ALTER TABLE merchant_item ADD COLUMN IF NOT EXISTS brand text NOT NULL DEFAULT 'Generic'",
    """UPDATE merchant_item SET brand='Nirma' WHERE sku IN ('NIRMA-1KG','NIRMA-2KG')
        AND name='Nirma' AND brand='Generic'""",
    """CREATE TABLE IF NOT EXISTS merchant_ledger_sale (
        id text PRIMARY KEY, customer_id bigint NOT NULL REFERENCES merchant_customer,
        sku text NOT NULL REFERENCES merchant_item, quantity_milli integer NOT NULL CHECK(quantity_milli>0),
        unit_price_paise integer NOT NULL CHECK(unit_price_paise>0),
        total_paise bigint NOT NULL CHECK(total_paise>0), balance_before_paise bigint NOT NULL CHECK(balance_before_paise>=0),
        created_at timestamptz NOT NULL DEFAULT now())""",
    """CREATE TABLE IF NOT EXISTS merchant_sale_slip (
        id text PRIMARY KEY, customer_id bigint NOT NULL REFERENCES merchant_customer,
        created_at timestamptz NOT NULL DEFAULT now())""",
    "ALTER TABLE merchant_ledger_sale ADD COLUMN IF NOT EXISTS slip_id text REFERENCES merchant_sale_slip(id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS merchant_sale_slip_sku_idx ON merchant_ledger_sale(slip_id,sku)",
    "CREATE INDEX IF NOT EXISTS merchant_ledger_sale_customer_idx ON merchant_ledger_sale(customer_id)",
    """CREATE TABLE IF NOT EXISTS merchant_cash_sale (
        id text PRIMARY KEY, total_paise bigint NOT NULL CHECK(total_paise>0),
        lines jsonb NOT NULL CHECK(jsonb_typeof(lines)='array'),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp())""",
    """CREATE TABLE IF NOT EXISTS merchant_ledger_payment (
        id uuid PRIMARY KEY, customer_id bigint NOT NULL REFERENCES merchant_customer,
        amount_paise bigint NOT NULL CHECK(amount_paise>0),
        balance_before_paise bigint NOT NULL CHECK(balance_before_paise>=amount_paise),
        method text NOT NULL CHECK(method IN ('cash','upi','other')),
        reference text NOT NULL DEFAULT '', created_at timestamptz NOT NULL DEFAULT clock_timestamp())""",
    EMAIL_SCHEMA,
    """CREATE TABLE IF NOT EXISTS merchant_review_quota (
        day date PRIMARY KEY, sessions integer NOT NULL CHECK(sessions >= 0))""",
    "CREATE INDEX IF NOT EXISTS merchant_ledger_payment_customer_idx ON merchant_ledger_payment(customer_id)",
    """CREATE UNIQUE INDEX IF NOT EXISTS merchant_ledger_upi_reference_idx
        ON merchant_ledger_payment(lower(reference)) WHERE method='upi' AND reference<>''""",
)

def normalized_phone(query):
    import re
    if not re.fullmatch(r"[+0-9 ().-]+",query):
        return None
    digits=re.sub(r"[^0-9]","",query)
    if len(digits)==10:
        digits="91"+digits
    return "+"+digits if 11<=len(digits)<=15 else None

def display_item(row):
    sku,name,grams,unit,price,stock,aliases,brand=row
    branded_name=name if brand=="Generic" or normalize(brand)==normalize(name) else f"{brand} {name}"
    label=f"{branded_name} {grams/1000:g} kg pack" if grams else branded_name
    return {"sku":sku,"name":name,"brand":brand,"branded_name":branded_name,"product":label,"package_grams":grams,
            "unit":unit,"price_paise":price,"price":money(price),"stock_milli":stock,"aliases":list(aliases)}

class Store:
    def __init__(self, dsn=None):
        self.dsn = dsn if dsn is not None else os.getenv("MERCHANT_DATABASE_URL")
        self.demo_stock = os.getenv("MERCHANT_DEMO_STOCK") == "1" or bool(
            dsn and dsn == os.getenv("MERCHANT_TEST_DATABASE_URL"))

    def connect(self):
        return psycopg.connect(self.dsn, connect_timeout=5)

    def initialize(self):
        if not self.dsn:
            return
        with self.connect() as db:
            db.execute("SELECT pg_advisory_xact_lock(11261522)")
            for statement in SCHEMA:
                db.execute(statement)
            for i,(name, aliases, _) in enumerate(LEDGER,1):
                db.execute("""INSERT INTO merchant_customer (name,fixture_key,aliases,email,opening_paise)
                    VALUES (%s,%s,%s,%s,%s) ON CONFLICT (fixture_key) DO NOTHING""",
                    (name, name, [normalize(a) for a in aliases],f"customer{i}@example.test",lookup(name)["balance_paise"]))
            for sku,name,grams,unit,price,stock,aliases,brand in ITEMS + (DEMO_ITEMS if self.demo_stock else ()):
                db.execute("""INSERT INTO merchant_item (sku,name,package_grams,unit,price_paise,stock_milli,aliases,brand)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(sku) DO NOTHING""",
                    (sku,name,grams,unit,price,stock,[normalize(a) for a in aliases],brand))

    def take_review_session(self, limit):
        if not self.dsn or limit<1:
            return False
        with self.connect() as db:
            row=db.execute("""INSERT INTO merchant_review_quota(day,sessions)
                VALUES ((now() AT TIME ZONE 'Asia/Kolkata')::date,1)
                ON CONFLICT(day) DO UPDATE SET sessions=merchant_review_quota.sessions+1
                WHERE merchant_review_quota.sessions<%s RETURNING sessions""",(limit,)).fetchone()
        return row is not None

    def customers(self):
        if not self.dsn:return []
        with self.connect() as db:
            rows=db.execute("SELECT id,name,email,phone FROM merchant_customer ORDER BY name,id").fetchall()
        return [dict(zip(("id","name","email","phone"),row)) for row in rows]

    def add_customer(self, name, email, phone):
        with self.connect() as db:
            row=db.execute("INSERT INTO merchant_customer(name,email,phone) VALUES (%s,%s,%s) RETURNING id,name,email,phone",
                           (name,email,phone)).fetchone()
        return dict(zip(("id","name","email","phone"),row))

    def items(self):
        if not self.dsn:
            return [display_item(row) for row in ITEMS]
        with self.connect() as db:
            rows=db.execute("SELECT sku,name,package_grams,unit,price_paise,stock_milli,aliases,brand FROM merchant_item ORDER BY name,package_grams,sku").fetchall()
        return [display_item(row) for row in rows]

    def add_item(self, sku,name,grams,unit,price,stock,aliases,brand="Generic"):
        brand=(brand or "").strip()
        if not brand or brand.casefold()=="generic":brand="Generic"
        with self.connect() as db:
            row=db.execute("""INSERT INTO merchant_item (sku,name,package_grams,unit,price_paise,stock_milli,aliases,brand)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                RETURNING sku,name,package_grams,unit,price_paise,stock_milli,aliases,brand""",
                (sku,name,grams,unit,price,stock,aliases,brand)).fetchone()
        return display_item(row)

    def find_item(self, query, unit=None):
        q=normalize(query)
        if not q:return {"status":"missing","message":"Tell me which item you want.","retryable":False}
        exact, family=[],[]
        items=self.items()
        generic_labels={normalize(v) for x in items if x["brand"]=="Generic"
                        for v in (x["name"],x["product"],*x["aliases"])}
        for item in items:
            if q==normalize(item["sku"]):
                return {"status":"item_verified",**item}
            branded=item["brand"]!="Generic"
            label=item["branded_name"]
            if branded and q in generic_labels and q!=normalize(label):
                continue
            grams=item["package_grams"]
            aliases=[a for a in item["aliases"] if not branded or normalize(a)!=normalize(item["name"])]
            labels=[item["product"],*aliases]
            if grams:
                kg=f"{grams/1000:g}"
                bases=[label,*[a for a in aliases if not branded or normalize(a) not in generic_labels]]
                labels += [v for base in bases for v in (
                    f"{base} {kg} kg",f"{base} {kg}kg",f"{kg} kg {base}",
                    f"{base} {grams} g",f"{base} {kg} किलो",f"{kg} किलो {base}")]
            if any(q==normalize(v) for v in labels):
                exact.append(item)
            elif q==normalize(label):
                family.append(item)
        # A spoken unit narrows only the matching brand. No substitute for a
        # missing explicit brand, and no silent upgrade from generic to branded.
        found=([x for x in exact if x["unit"]==unit] or
               [x for x in family if x["unit"]==unit] or exact or family)
        if not found:
            return {"status":"item_not_found","item":q,"retryable":False,
                    "message":f'This is a prototype, and "{q}" is not available right now.',
                    "readback_hi":f'यह एक प्रोटोटाइप है। {q} अभी उपलब्ध नहीं है।'}
        if len(found)!=1:
            labels=[x["product"] for x in found]
            choices=[f'{x["product"]} ({x["sku"]})' if labels.count(x["product"])>1 else x["product"] for x in found]
            return {"status":"ambiguous_item","item":q,"choices":choices[:4],"retryable":False}
        return {"status":"item_verified",**found[0]}

    @staticmethod
    def extra(db, customer_id):
        return int(db.execute("""SELECT
            COALESCE((SELECT sum(total_paise) FROM merchant_ledger_sale WHERE customer_id=%s),0) -
            COALESCE((SELECT sum(amount_paise) FROM merchant_ledger_payment WHERE customer_id=%s),0)""",
            (customer_id,customer_id)).fetchone()[0])

    def reconcile(self, cid):
        if not self.dsn:
            return {"status":"database_required"}
        with self.connect() as db:
            # Opening and event totals must be read from the same snapshot.
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            customer=db.execute("SELECT name,opening_paise FROM merchant_customer WHERE id=%s",(cid,)).fetchone()
            if not customer:
                return {"status":"not_found"}
            return self._reconcile(db,cid,customer)

    @staticmethod
    def _reconcile(db,cid,customer):
        rows=db.execute("""SELECT 'sale',s.id,s.created_at,s.total_paise,s.balance_before_paise,
                     s.sku,COALESCE(s.slip_id,s.id),i.name,i.package_grams,s.quantity_milli,i.unit,s.unit_price_paise
                FROM merchant_ledger_sale s JOIN merchant_item i ON i.sku=s.sku WHERE s.customer_id=%s
                UNION ALL
                SELECT 'payment',p.id::text,p.created_at,-p.amount_paise,p.balance_before_paise,
                    p.method,p.reference,NULL,NULL,NULL,NULL,NULL FROM merchant_ledger_payment p WHERE p.customer_id=%s
                ORDER BY 3,2,1""",(cid,cid)).fetchall()
        name,opening=customer
        running=opening
        entries=[]
        totals={"sale":0,"payment":0}
        issues=0
        for kind,ident,created,delta,before,detail,reference,product,grams,qty,unit,price in rows:
            ok=before==running
            if kind=="sale":
                ok=ok and delta==(price*qty+500)//1000
                detail=f"{product} {grams/1000:g} kg pack" if grams else product
                detail+=f" · {qty/1000:g} {unit} × {money(price)}"
            issues+=not ok
            running+=delta
            totals[kind]+=abs(delta)
            entries.append({"kind":kind,"id":ident,"date":created.isoformat(),"detail":detail,"reference":reference,
                            "delta_paise":delta,"balance_paise":running,"matched":ok})
        return {"status":"ok","customer":name,"customer_id":cid,"opening_paise":opening,
                "sales_paise":totals["sale"],"payments_paise":totals["payment"],"balance_paise":running,
                "matched":not issues and running>=0,"entries":list(reversed(entries))}

    def record_payment(self, cid, payment_id, amount, expected, method, reference):
        if not self.dsn:
            return {"status":"database_required"}
        with self.connect() as db:
            # Same customer lock as sale approval: stale drafts cannot overspend a balance.
            customer=db.execute("SELECT opening_paise FROM merchant_customer WHERE id=%s FOR UPDATE",(cid,)).fetchone()
            if not customer:
                return {"status":"not_found"}
            sql="""SELECT customer_id, amount_paise, method, reference,balance_before_paise
                FROM merchant_ledger_payment WHERE id=%s"""
            def replay(prior):
                if prior[:4]!=(cid,amount,method,reference):
                    return {"status":"conflict"}
                return {"status":"already_recorded","payment_id":str(payment_id),"balance_paise":prior[4]-amount}
            prior=db.execute(sql,(payment_id,)).fetchone()
            if prior:
                return replay(prior)
            statement=self._reconcile(db,cid,("",customer[0]))
            if not statement["matched"]:
                return {"status":"ledger_mismatch"}
            before=statement["balance_paise"]
            if before!=expected:
                return {"status":"changed"}
            if not 0<amount<=before:
                return {"status":"overpayment"}
            inserted=db.execute("""INSERT INTO merchant_ledger_payment
                (id,customer_id,amount_paise,balance_before_paise,method,reference)
                VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
                (payment_id,cid,amount,before,method,reference)).fetchone()
            if not inserted:
                prior=db.execute(sql,(payment_id,)).fetchone()
                return replay(prior) if prior else {"status":"duplicate_reference"}
        return {"status":"recorded","payment_id":str(payment_id),"balance_paise":before-amount}

    def resolve(self, query):
        if not self.dsn:return lookup(query)
        q=normalize(query)
        if len(q)<2:return {"status":"missing"}
        contact=(query.strip().casefold() if "@" in query else normalized_phone(query))
        with self.connect() as db:
            rows=db.execute("SELECT id,name,aliases,email,phone,opening_paise FROM merchant_customer ORDER BY name,id").fetchall()
            exact,partial=[],[]
            for row in rows:
                labels=(normalize(row[1]),*row[2])
                if contact:
                    if contact in (row[3],row[4]):exact.append(row)
                elif q in labels:exact.append(row)
                elif any(q in x.split() or x.startswith(q+" ") for x in labels):partial.append(row)
            matches=exact or partial
            if not matches:return {"status":"not_found"}
            if len(matches)>1:return {"status":"ambiguous","choices":[r[1] for r in matches]}
            cid,name,*_,opening=matches[0]
            return {"status":"verified","customer":name,"customer_id":cid,"balance_paise":opening+self.extra(db,cid)}

    def resolve_id(self, cid):
        with self.connect() as db:
            row=db.execute("SELECT name,opening_paise FROM merchant_customer WHERE id=%s",(cid,)).fetchone()
            if not row:return {"status":"not_found"}
            return {"status":"verified","customer":row[0],"customer_id":cid,"balance_paise":row[1]+self.extra(db,cid)}

    @staticmethod
    def lock_prices(db, lines):
        rows=db.execute("""SELECT sku,price_paise,stock_milli,unit FROM merchant_item
            WHERE sku=ANY(%s) ORDER BY sku FOR UPDATE""",([line["sku"] for line in lines],)).fetchall()
        by_sku={row[0]:row[1:] for row in rows}
        amounts=[]
        for line in lines:
            item=by_sku.get(line["sku"])
            qty=line["quantity_milli"]
            if not item or item[0]!=line["price_paise"] or item[1]<qty or item[2]!=line["unit"]:
                return None
            amounts.append((item[0]*qty+500)//1000)
        return amounts

    def post_cash(self,draft):
        draft_id=draft["draft_id"]
        lines=draft["lines"]
        public_lines=[{k:r[k] for k in ("sku","product","brand","quantity","unit","unit_price","amount")} for r in lines]
        with self.connect() as db:
            # Serialize duplicate approvals even from different connections.
            db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",("merchant-cash:"+draft_id,))
            if db.execute("SELECT 1 FROM merchant_cash_sale WHERE id=%s",(draft_id,)).fetchone():
                return {"status":"stale","message":"This cash sale has already been recorded."}
            amounts=self.lock_prices(db,lines)
            if amounts is None:
                return {"status":"changed","message":"Stock or price changed. Review a fresh cash bill."}
            total=sum(amounts)
            created=db.execute("INSERT INTO merchant_cash_sale(id,total_paise,lines) VALUES (%s,%s,%s) RETURNING created_at",
                (draft_id,total,Jsonb(public_lines))).fetchone()[0]
            for line in lines:
                db.execute("UPDATE merchant_item SET stock_milli=stock_milli-%s WHERE sku=%s",
                           (line["quantity_milli"],line["sku"]))
        return {"status":"cash_posted","kind":"cash","amount":money(total),
                "receipt":"Cash "+draft_id[:8].upper(),"receipt_lines":public_lines,"recorded_at":created.isoformat(),
                "message":"Cash sale recorded. No customer balance changed."}

    def post(self, draft):
        if not self.dsn:return {"status":"database_required","message":"PostgreSQL is not configured; no sale was saved."}
        if draft.get("kind")=="cash":return self.post_cash(draft)
        cid, draft_id = draft["customer_id"], draft["draft_id"]
        changed = {"status":"changed","message":"The balance, price or stock changed. Prepare and review a fresh slip."}
        with self.connect() as db:
            opening=db.execute("SELECT opening_paise FROM merchant_customer WHERE id=%s FOR UPDATE",(cid,)).fetchone()
            if not opening:
                return changed
            if db.execute("SELECT 1 FROM merchant_sale_slip WHERE id=%s",(draft_id,)).fetchone():
                return {"status":"stale","message":"This slip has already been posted."}
            before=opening[0]+self.extra(db,cid)
            if before!=draft["balance_paise"]:
                return changed
            lines=draft["lines"]
            amounts=self.lock_prices(db,lines)
            if amounts is None:
                return changed
            created=db.execute("INSERT INTO merchant_sale_slip(id,customer_id,created_at) VALUES (%s,%s,clock_timestamp()) RETURNING created_at",
                               (draft_id,cid)).fetchone()[0]
            running=before
            for idx,(line,amount) in enumerate(zip(lines,amounts)):
                db.execute("""INSERT INTO merchant_ledger_sale
                    (id,customer_id,sku,quantity_milli,unit_price_paise,total_paise,balance_before_paise,slip_id,created_at)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (f"{draft_id}:{idx}",cid,line["sku"],line["quantity_milli"],line["price_paise"],amount,running,draft_id,created))
                db.execute("UPDATE merchant_item SET stock_milli=stock_milli-%s WHERE sku=%s",(line["quantity_milli"],line["sku"]))
                running+=amount
        return {"status":"posted","kind":"sale","customer":draft["customer"],"amount":money(running-before),"balance":money(running),
                "line_count":len(lines),"receipt":"Slip "+draft_id[:8].upper(),"message":"Udhaari slip and stock saved together.",
                "receipt_lines":[{k:r[k] for k in ("sku","product","brand","quantity","unit","unit_price","amount")} for r in lines],
                "recorded_at":created.isoformat()}

def quantity_milli(value):
    try:
        n = Decimal(str(value))
        if not n.is_finite() or not Decimal("0.1") <= n <= 100 or (n*10) % 1:
            return None
        return int(n*1000)
    except (InvalidOperation, ValueError, TypeError, OverflowError):
        return None

@dataclass
class Conversation:
    store: Store
    clock: Callable = time.monotonic
    sale: dict|None = field(default=None, init=False)
    previous_sale: dict|None = field(default=None, init=False)
    last_bill: dict|None = field(default=None,init=False)
    reminders: Drafts = field(init=False)

    def __post_init__(self):
        self.reminders = Drafts(clock=self.clock, resolver=self.store.resolve, recheck=self.store.resolve_id)

    def start_turn(self):
        if self.sale and self.sale["expires"] <= self.clock():
            self.sale = None
        if self.previous_sale and self.previous_sale["expires"] <= self.clock():
            self.previous_sale = None
        if self.reminders.pending and self.reminders.pending["expires"] <= self.clock():
            self.reminders.invalidate()

    def dismiss(self):
        self.sale = self.previous_sale = None
        self.reminders.invalidate()

    def _hold(self):
        # Failed edits must revoke the old approval, without losing the editable lines.
        if self.sale:
            self.previous_sale = self.sale
        self.sale = None
        self.reminders.invalidate()
        return self.previous_sale

    def _publish(self, record, pending, changes):
        if not pending:
            self.dismiss()
            return {"status":"cancelled","message":"Slip is empty. Nothing was saved."}
        if len(pending)>10:
            return {"status":"invalid_sale","message":"Use at most ten distinct items per slip."}
        lines=[]
        for qty,item in pending.values():
            if qty>item["stock_milli"]:
                return {"status":"insufficient_stock","message":f'Not enough stock for {item["product"]}.'}
            price=item["price_paise"]
            amount=(price*qty+500)//1000
            if amount<1:
                return {"status":"invalid_sale","message":"Amount is below one paisa."}
            lines.append({"sku":item["sku"],"product":item["product"],"brand":item["brand"],"unit":item["unit"],"price_paise":price,
                          "quantity_milli":qty,"quantity":f"{qty/1000:g}","unit_price":money(price),
                          "amount_paise":amount,"amount":money(amount)})
        total=sum(line["amount_paise"] for line in lines)
        cash=record.get("kind")=="cash"
        data={**record,"status":"draft","kind":"cash" if cash else "sale","lines":lines,"changes":changes,
              "amount":money(total),"draft_id":secrets.token_urlsafe(16)}
        if not cash:
            before=record["balance_paise"]
            data.update(previous_balance=money(before),new_balance=money(before+total))
        self.previous_sale=None
        self.sale={**data,"expires":self.clock()+120}
        return data

    def _quote_item(self, entry, *, require_unit=True):
        product=entry.get("product")
        if not isinstance(product,str) or not product or len(product)>120:
            return None,{"status":"missing","message":"Specify the product and, for packs, the size."}
        unit=entry.get("unit")
        item=self.store.find_item(product,unit)
        if item["status"]!="item_verified":
            return None,item
        if (require_unit or unit is not None) and unit!=item["unit"]:
            return None,{"status":"unit_mismatch","expected_unit":item["unit"],"product":item["product"],
                         "message":f'{item["product"]} is sold in {item["unit"]}. Confirm the quantity in that unit.'}
        return item,None

    def new_slip(self, customer, entries, *, customer_id=None, require_unit=True,cash=False, cash_received=False):
        self._hold()
        if not self.store.dsn:
            return {"status":"database_required","message":"Connect PostgreSQL to record a demo sale."}
        if not isinstance(entries,list) or not 1<=len(entries)<=10:
            return {"status":"invalid_sale","message":"Supply one to ten items."}
        if not cash and (not isinstance(customer,str) or len(customer)>100):
            return {"status":"invalid_sale","message":"Supply a customer for the credit sale."}
        record={"status":"verified","kind":"cash","customer":"Walk-in","cash_received":cash_received is True} if cash else (
            self.store.resolve_id(customer_id) if customer_id is not None else self.store.resolve(customer))
        if record["status"]!="verified":
            return record
        pending={}
        for entry in entries:
            if not isinstance(entry,dict):
                return {"status":"invalid_sale"}
            item,error=self._quote_item(entry,require_unit=require_unit)
            if error:
                return error
            sku=item["sku"]
            if sku in pending:
                return {"status":"duplicate_item","message":"Use one final quantity per SKU, including any corrections."}
            qty=quantity_milli(entry.get("quantity"))
            if qty is None or (item["unit"]=="pack" and qty%1000):
                return {"status":"invalid_sale","message":"Use whole packs, or tenths for loose items."}
            pending[sku]=(qty,item)
        return self._publish(record,pending,[])

    def cash_from_current(self,cash_received=False):
        current=self.sale
        if not current or current["expires"]<=self.clock():
            return {"status":"pending_slip","message":"No current bill. Tell me the items and quantities for the cash bill.",
                    "readback_hi":"अभी कोई बिल खुला नहीं है। नकद बिल के लिए सामान और मात्रा बताइए।"}
        entries=[{"product":x["sku"],"quantity":x["quantity"],"unit":x["unit"]} for x in current["lines"]]
        return self.new_slip(None,entries,cash=True,cash_received=cash_received)

    def edit_slip(self, changes, *, require_unit=True):
        old=self._hold()
        if not old or old["expires"]<=self.clock():
            self.dismiss()
            return {"status":"no_pending_sale","message":"Start a new Udhaari slip first."}
        if not isinstance(changes,list) or not 1<=len(changes)<=10:
            return {"status":"invalid_sale","message":"Specify the items and quantities to change."}
        record={"status":"verified","kind":"cash","customer":"Walk-in","cash_received":old.get("cash_received") is True} if old["kind"]=="cash" else self.store.resolve_id(old["customer_id"])
        if record["status"]!="verified":
            return record
        pending={}
        for line in old["lines"]:
            item=self.store.find_item(line["sku"])
            if item["status"]!="item_verified":
                return item
            pending[line["sku"]]=(line["quantity_milli"],item)
        applied=[]
        seen=set()
        for change in changes:
            if not isinstance(change,dict):
                return {"status":"invalid_sale"}
            op=change.get("operation")
            if op not in ("set","add","remove"):
                return {"status":"invalid_sale"}
            item,error=self._quote_item(change,require_unit=require_unit and op!="remove")
            if error:
                return error
            sku=item["sku"]
            if sku in seen:
                return {"status":"duplicate_item","message":"Use one change per item."}
            seen.add(sku)
            prior=pending.get(sku)
            if op in ("set","remove") and not prior:
                return {"status":"item_not_on_slip","message":"That item is not on the slip."}
            if op=="remove":
                del pending[sku]
                applied.append({"kind":"removed","product":item["product"]})
                continue
            qty=quantity_milli(change.get("quantity"))
            if qty is None or (item["unit"]=="pack" and qty%1000):
                return {"status":"invalid_sale","message":"Use whole packs, or tenths for loose items."}
            if op=="add" and prior:
                qty+=prior[0]
            if qty>100000:
                return {"status":"invalid_sale","message":"Maximum quantity per line is 100."}
            pending[sku]=(qty,item)
            applied.append({"kind":"updated" if prior else "added","product":item["product"],
                            "quantity":f"{qty/1000:g}","unit":item["unit"]})
        return self._publish(record,pending,applied)

    def new_sale(self, customer, product, quantity, *, customer_id=None):
        result=self.new_slip(customer,[{"product":product,"quantity":quantity}],customer_id=customer_id,require_unit=False)
        return {**result, **{k:v for k,v in result["lines"][0].items() if k!="amount"}} if result["status"]=="draft" else result

    def revise_sale(self, quantity):
        old=self.sale or self.previous_sale
        if not old or len(old["lines"])!=1:
            self._hold()
            return {"status":"no_pending_sale","message":"Name the item you want to correct."}
        result=self.edit_slip([{"product":old["lines"][0]["sku"],"operation":"set","quantity":quantity}],require_unit=False)
        return {**result, **{k:v for k,v in result["lines"][0].items() if k!="amount"}} if result["status"]=="draft" else result

    def prepare(self, query, language):
        if self.sale or self.previous_sale:
            return {"status":"pending_slip","message":"Approve or discard the open slip before preparing a reminder."}
        result = self.reminders.prepare(query, language)
        return {**result, "kind":"reminder"} if result["status"] == "draft" else result

    def approve(self, draft_id):
        if self.sale:
            sale=self.sale
            if not isinstance(draft_id, str) or not secrets.compare_digest(sale["draft_id"],draft_id):
                return {"status":"stale","message":"This draft is no longer current."}
            self.dismiss()
            if sale["expires"] <= self.clock():
                return {"status":"expired","message":"Prepare a fresh draft."}
            result=self.store.post(sale)
            if result["status"] in ("posted","cash_posted"):
                self.last_bill=result
            return result
        return self.reminders.approve(draft_id)

# Readbacks come from verified rows and integer paise, never spoken estimates.
SPOKEN_ITEMS = {"ATTA-LOOSE":"खुला आटा","SUGAR-LOOSE":"चीनी","RICE-LOOSE":"चावल","OIL-LOOSE":"तेल",
                "NIRMA-1KG":"एक किलो वाला निरमा","NIRMA-2KG":"दो किलो वाला निरमा"}
SPOKEN_UNITS = {"kg":"किलो","L":"लीटर","pack":"पैक"}

def spoken_money(paise):
    rupees, remainder = divmod(paise,100)
    return f"{rupees} रुपये" + (f" और {remainder} पैसे" if remainder else "")

def slip_readback(draft, review=True):
    items = "। ".join(f'{line["quantity"]} {SPOKEN_UNITS[line["unit"]]} '
                      f'{SPOKEN_ITEMS.get(line["sku"],line["product"])}' for line in draft["lines"])
    total = sum(line["amount_paise"] for line in draft["lines"])
    who = "नकद बिल" if draft["kind"]=="cash" else draft["customer"]
    return f'{who}: {items}। कुल {spoken_money(total)}।' + (' अभी दर्ज नहीं किया है।' if not review else ' दर्ज कर लें?' if draft['kind']=='sale' else '')

def with_readback(result):
    if result["status"]=="draft" and result["kind"] in ("sale","cash"):
        return {**result,"readback_hi":slip_readback(result)}
    return result

def execute_tool(conversation, name, args):
    if name == "find_item":
        item = args.get("item")
        return conversation.store.find_item(item,args.get("unit")) if isinstance(item,str) and len(item)<=120 else {"status":"missing"}
    if name == "cancel_draft":
        conversation.dismiss()
        return {"status":"cancelled","message":"Draft discarded. Nothing was saved."}
    if name == "hold_udhaari_slip":
        conversation._hold()
        return {"status":"clarification_required","message":"Clarify which item or quantity should change."}
    if name == "prepare_udhaari_slip":
        return with_readback(conversation.new_slip(args.get("customer"),args.get("entries")))
    if name == "prepare_cash_sale":
        paid=args.get("cash_received") is True
        if args.get("use_current") is True and not args.get("entries"):
            return with_readback(conversation.cash_from_current(paid))
        if not args.get("entries"):
            return {"status":"pending_slip","message":"Tell me the items and quantities for the cash bill.",
                    "readback_hi":"नकद बिल के लिए सामान और मात्रा बताइए।"}
        return with_readback(conversation.new_slip(None,args.get("entries"),cash=True,cash_received=paid))
    if name == "edit_udhaari_slip":
        return with_readback(conversation.edit_slip(args.get("changes")))
    if name == "read_udhaari_slip":
        current=conversation.sale
        if current and current["expires"]>conversation.clock():
            return {"status":"slip_readback","readback_hi":slip_readback(current,review=False)}
        if conversation.previous_sale and conversation.previous_sale["expires"]>conversation.clock():
            return {"status":"clarification_required","message":"Clarify the pending correction before confirming the slip."}
        last=conversation.last_bill
        if last:
            who=last.get("customer","नकद बिल")
            return {"status":"saved_bill_readback","readback_hi":f'{who}: {last["amount"]} का बिल दर्ज है। रसीद स्क्रीन पर है।', "bill":last}
        return {"status":"no_pending_sale","message":"There is no current draft slip to read.",
                "readback_hi":"अभी कोई बिल नहीं है। नया बिल बनाने के लिए सामान बताइए।"}
    if name == "prepare_credit_sale":
        return conversation.new_sale(args.get("customer"),args.get("product"),args.get("quantity"))
    if name == "revise_credit_sale":
        return conversation.revise_sale(args.get("quantity"))
    customer = args.get("customer")
    if not isinstance(customer,str) or len(customer)>100:
        return {"status":"missing"}
    if name == "lookup_balance":
        result=conversation.store.resolve(customer)
        if result["status"]=="verified":
            due=result["balance_paise"]
            phrase=f'{result["customer"]} का {spoken_money(due)} बाकी है।' if due else f'{result["customer"]} का कोई बकाया नहीं है।'
            amount=money(due)
            english=(f'{result["customer"]} has an outstanding balance of {amount}.' if due
                     else f'{result["customer"]} has no outstanding balance.')
            return {**result,"readback_hi":phrase,"readback_en":english}
        return result
    if name == "prepare_reminder":
        return conversation.prepare(customer,args.get("language","hi"))
    return {"status":"unsupported"}
