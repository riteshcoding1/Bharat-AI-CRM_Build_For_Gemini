from unittest import TestCase
from voice_approval import is_cash_voice_approval, is_voice_approval

class VoiceApproval(TestCase):
    def test_cash_requires_explicit_receipt(self):
        for text in ("Cash received.", "कैश मिल गया।", "Cash mil gaya!", "नकद मिल गए"):
            self.assertTrue(is_cash_voice_approval(text), text)
        for text in ("approved", "सही है", "Cash received?", "cash not received", "कैश नहीं मिला", "cash received but make it 2", ""):
            self.assertFalse(is_cash_voice_approval(text), text)

    def test_exact_affirmations_are_accepted(self):
        for text in ("सही है।","Sahi hai!","Approved.","मंज़ूर है","Approve it","Accepted"):
            with self.subTest(text=text):
                self.assertTrue(is_voice_approval(text))
    def test_noise_negations_questions_and_corrections_are_rejected(self):
        for text in ("", "हाँ", "OK", "not approved", "say approved", "approved?",
                     "सही है?", "सही नहीं है", "सही है लेकिन एक किलो कर दो", "राहुल के लिए approved"):
            with self.subTest(text=text):
                self.assertFalse(is_voice_approval(text))
