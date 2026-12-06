import os
from unittest import TestCase, skipUnless
from unittest.mock import patch

from reminder_email import MailConfig, ReminderEmail
from sales import Conversation, Store

DSN=os.getenv("MERCHANT_TEST_DATABASE_URL")
CONFIG=MailConfig("smtp.example.test",587,"test-user","test-secret","store@example.test","owner@example.com",False,True)

@skipUnless(DSN,"Run isolated PostgreSQL tests")
class EmailDelivery(TestCase):
    def setUp(self):
        self.store=Store(DSN)
        self.store.initialize()
        self.drafts=Conversation(self.store).reminders
        with self.store.connect() as db:
            db.execute("DELETE FROM merchant_reminder_delivery")
        self.addCleanup(self.cleanup)
        self.delivery=ReminderEmail(self.store,CONFIG)

    def cleanup(self):
        with self.store.connect() as db:
            db.execute("DELETE FROM merchant_reminder_delivery")

    def prepare(self,name="Rahul Verma"):
        draft=self.drafts.prepare(name,"en")
        return draft,self.delivery.preview(self.drafts.pending)

    def test_explicit_send_only_and_no_repeat(self):
        with patch.object(MailConfig,"submit") as submit:
            draft,preview=self.prepare()
            self.assertEqual(preview,{"email_to":"owner@example.com","email_from":"store@example.test","email_subject":"Payment reminder · Merchant AI","email_demo_route":True})
            submit.assert_not_called()
            self.assertEqual(self.delivery.send(self.drafts,"wrong")["status"],"stale")
            self.assertEqual(self.delivery.send(self.drafts,draft["draft_id"])["status"],"email_accepted")
            submit.assert_called_once_with(preview["email_to"],preview["email_subject"],draft["message"])
            self.assertIn("₹850",draft["message"])
            self.assertEqual(self.delivery.send(self.drafts,draft["draft_id"])["status"],"stale")
            second,_=self.prepare()
            self.assertEqual(self.delivery.send(self.drafts,second["draft_id"])["status"],"email_duplicate")
            self.assertEqual(submit.call_count,1)

    def test_disabled_or_not_allowlisted_never_sends(self):
        draft=self.drafts.prepare("Rahul Verma","en")
        off=ReminderEmail(self.store,None)
        self.assertEqual(off.preview(self.drafts.pending),{})
        self.assertEqual(off.send(self.drafts,draft["draft_id"])["status"],"email_unavailable")
        no_route=ReminderEmail(self.store,MailConfig("smtp.example.test",587,"test","test","store@example.test","owner@example.com",False))
        self.assertEqual(no_route.preview(self.drafts.pending),{})
        self.assertEqual(no_route.send(self.drafts,draft["draft_id"])["status"],"email_unavailable")

    def test_demo_can_be_limited_to_one_customer(self):
        only_sharma=ReminderEmail(self.store,MailConfig("smtp.example.test",587,"test","test","store@example.test","owner@example.com",False,True,"Rahul Sharma"))
        self.drafts.prepare("Rahul Verma","en")
        self.assertEqual(only_sharma.preview(self.drafts.pending),{})
        self.drafts.prepare("Rahul Sharma","en")
        self.assertEqual(only_sharma.preview(self.drafts.pending)["email_to"],"owner@example.com")

    def test_balance_or_contact_change_blocks_before_transport(self):
        with patch.object(MailConfig,"submit") as submit:
            draft,_=self.prepare()
            with patch.object(self.store,"extra",return_value=50):
                self.assertEqual(self.delivery.send(self.drafts,draft["draft_id"])["status"],"changed")
            draft,_=self.prepare()
            with patch.object(self.delivery,"_contact",return_value=None):
                self.assertEqual(self.delivery.send(self.drafts,draft["draft_id"])["status"],"changed")
            submit.assert_not_called()

    def test_unconfirmed_attempt_is_not_retried(self):
        with patch.object(MailConfig,"submit",side_effect=TimeoutError) as submit:
            draft,_=self.prepare()
            self.assertEqual(self.delivery.send(self.drafts,draft["draft_id"])["status"],"email_unknown")
            draft,_=self.prepare()
            self.assertEqual(self.delivery.send(self.drafts,draft["draft_id"])["status"],"email_duplicate")
            self.assertEqual(submit.call_count,1)

class Transport(TestCase):
    def test_starts_tls_and_sends_exact_reviewed_content(self):
        with patch("reminder_email.smtplib.SMTP") as smtp:
            client=smtp.return_value
            client.send_message.return_value={}
            CONFIG.submit("owner@example.com","Payment reminder","The exact preview was ₹850.")
            client.starttls.assert_called_once()
            client.login.assert_called_once()
            message=client.send_message.call_args.args[0]
            self.assertEqual(str(message["To"]),"owner@example.com")
            self.assertEqual(str(message["Subject"]),"Payment reminder")
            self.assertEqual(message.get_content().strip(),"The exact preview was ₹850.")
