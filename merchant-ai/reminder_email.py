"""Opt-in, rate-limited reminder delivery to one explicitly configured inbox."""
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import make_msgid
import os
import re
import secrets
import smtplib
import ssl

SCHEMA = """CREATE TABLE IF NOT EXISTS merchant_reminder_delivery (
    draft_id text PRIMARY KEY, customer_id bigint NOT NULL REFERENCES merchant_customer(id),
    recipient text NOT NULL, balance_paise bigint NOT NULL,
    state text NOT NULL CHECK(state IN ('sending','accepted','unknown')),
    attempted_at timestamptz NOT NULL DEFAULT clock_timestamp())"""

EMAIL = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\Z")

@dataclass(frozen=True)
class MailConfig:
    host: str
    port: int
    username: str
    password: str = field(repr=False)
    sender: str
    inbox: str
    use_ssl: bool
    route_fixtures: bool = False
    fixture_name: str = ""

    @classmethod
    def from_env(cls):
        if os.getenv("MERCHANT_EMAIL_ENABLED") != "1":
            return None
        values=[os.getenv("MERCHANT_SMTP_"+key,"").strip() for key in ("HOST","USER","PASSWORD","FROM","DEMO_INBOX")]
        host, user, password, sender, inbox=values
        mode=os.getenv("MERCHANT_SMTP_TLS","starttls")
        try:
            port=int(os.getenv("MERCHANT_SMTP_PORT","465" if mode=="ssl" else "587"))
        except ValueError:
            return None
        if not all(values) or not all(EMAIL.fullmatch(v) for v in (sender,inbox)) or mode not in ("starttls","ssl") or not 0<port<65536:
            return None
        if inbox.casefold().endswith((".test",".invalid",".example",".localhost")):
            return None
        return cls(host,port,user,password,sender,inbox.casefold(),mode=="ssl",os.getenv("MERCHANT_EMAIL_ROUTE_FIXTURES")=="1",
                   os.getenv("MERCHANT_EMAIL_FIXTURE_NAME","").strip())

    def submit(self, recipient, subject, text):
        message=EmailMessage()
        message["From"]=self.sender
        message["To"]=recipient
        message["Subject"]=subject
        message["Message-ID"]=make_msgid(domain=self.sender.rsplit("@",1)[1])
        message.set_content(text)
        context=ssl.create_default_context()
        client=(smtplib.SMTP_SSL(self.host,self.port,timeout=9,context=context) if self.use_ssl
                else smtplib.SMTP(self.host,self.port,timeout=9))
        try:
            if not self.use_ssl:
                client.starttls(context=context)
            client.login(self.username,self.password)
            if client.send_message(message):
                raise smtplib.SMTPException("Recipient not accepted")
        finally:
            # A close problem after DATA acceptance must not turn success into a retry.
            try:
                client.close()
            except OSError:
                pass

class ReminderEmail:
    def __init__(self, store, config):
        self.store=store
        self.config=config

    def _contact(self, db, candidate):
        row=db.execute("SELECT name,email,fixture_key,opening_paise FROM merchant_customer WHERE id=%s",
                       (candidate["customer_id"],)).fetchone()
        if not row or row[0]!=candidate["customer"]:
            return None
        name, address, fixture, opening=row
        address=(address or "").casefold()
        routed=(self.config.route_fixtures and bool(fixture) and address.endswith("@example.test")
                and (not self.config.fixture_name or fixture == self.config.fixture_name))
        if address!=self.config.inbox and not routed:
            return None
        return (self.config.inbox, bool(routed), opening)

    def preview(self, candidate):
        if not self.config or not self.store.dsn or not candidate or "customer_id" not in candidate:
            return {}
        with self.store.connect() as db:
            contact=self._contact(db,candidate)
        if not contact:
            return {}
        subject="Payment reminder · Merchant AI" if candidate.get("language")=="en" else "भुगतान की याद · Merchant AI"
        fields={"email_to":contact[0],"email_from":self.config.sender,"email_subject":subject,"email_demo_route":contact[1]}
        candidate.update(fields)
        return fields

    def send(self, drafts, draft_id):
        candidate=drafts.pending
        if not candidate or not isinstance(draft_id,str) or not secrets.compare_digest(candidate["draft_id"],draft_id):
            return {"status":"stale","message":"This reminder is no longer current."}
        if not self.config or not self.store.dsn or not candidate.get("email_to"):
            return {"status":"email_unavailable","message":"Email delivery is not enabled for this contact. No email sent."}
        drafts.invalidate()
        if candidate["expires"]<=drafts.clock():
            return {"status":"expired","message":"This reminder expired. Prepare a fresh draft."}
        recipient=candidate["email_to"]
        with self.store.connect() as db:
            db.execute("SELECT pg_advisory_xact_lock(11261523)")
            contact=self._contact(db,candidate)
            if (not contact or (contact[0],contact[1])!=(recipient,candidate["email_demo_route"])
                    or contact[2]+self.store.extra(db,candidate["customer_id"])!=candidate["balance_paise"]):
                return {"status":"changed","message":"Customer details or balance changed. No email sent."}
            duplicate=db.execute("""SELECT 1 FROM merchant_reminder_delivery
                WHERE customer_id=%s AND recipient=%s AND balance_paise=%s
                AND (state IN ('sending','unknown') OR attempted_at>now()-interval '24 hours') LIMIT 1""",
                (candidate["customer_id"],recipient,candidate["balance_paise"])).fetchone()
            if duplicate:
                return {"status":"email_duplicate","message":"A matching email was already attempted. Check the inbox before trying again."}
            recent, today=db.execute("""SELECT count(*) FILTER(WHERE attempted_at>now()-interval '30 seconds'),
                count(*) FILTER(WHERE (attempted_at AT TIME ZONE 'Asia/Kolkata')::date=(now() AT TIME ZONE 'Asia/Kolkata')::date)
                FROM merchant_reminder_delivery""").fetchone()
            if recent or today>=5:
                return {"status":"email_limit","message":"Demo email cooldown or daily limit reached. No email sent."}
            inserted=db.execute("""INSERT INTO merchant_reminder_delivery(draft_id,customer_id,recipient,balance_paise,state)
                VALUES (%s,%s,%s,%s,'sending') ON CONFLICT DO NOTHING RETURNING draft_id""",
                (draft_id,candidate["customer_id"],recipient,candidate["balance_paise"])).fetchone()
            if not inserted:
                return {"status":"email_duplicate","message":"This email was already attempted. Check the inbox."}
        state="unknown"
        try:
            self.config.submit(recipient,candidate["email_subject"],candidate["message"])
            state="accepted"
        except (OSError, smtplib.SMTPException, ValueError):
            pass
        try:
            with self.store.connect() as db:
                db.execute("UPDATE merchant_reminder_delivery SET state=%s WHERE draft_id=%s",(state,draft_id))
        except Exception:
            return {"status":"email_unknown","message":"Email status was not recorded. Check the inbox before trying again."}
        if state=="accepted":
            return {"status":"email_accepted","message":"Email accepted for delivery. Check the recipient inbox to confirm arrival."}
        return {"status":"email_unknown","message":"Email delivery could not be confirmed. Check the inbox before trying again."}
