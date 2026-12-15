from odoo.tests import TransactionCase, tagged

from odoo.addons.unimsg.tools.error_codes import MAX_AUTOMATIC_ATTEMPTS, classify


@tagged("unimsg", "post_install", "-at_install")
class TestErrorCodes(TransactionCase):
    def test_known_codes_are_classified(self):
        for code in (
            100,
            10,
            190,
            130429,
            131000,
            131008,
            131009,
            131016,
            131021,
            131026,
            131031,
            131047,
            131048,
            131050,
            131051,
            131052,
            131053,
            131056,
            132000,
            132001,
            132012,
            133010,
            80008,
        ):
            with self.subTest(code=code):
                result = classify(code, "")
                self.assertTrue(result.failure_type)

    def test_unknown_code(self):
        self.assertEqual(classify(None, "").failure_type, "unknown")
        self.assertEqual(classify(999999, "").failure_type, "unimsg_unrecoverable")

    def test_window_expiry_cancels(self):
        result = classify(131047, "")
        self.assertEqual(
            (result.failure_type, result.state), ("outdated_channel", "cancel")
        )

    def test_rate_limit_retries(self):
        result = classify(130429, "")
        self.assertEqual((result.state, result.retry), ("outgoing", True))

    def test_attempt_cap(self):
        self.assertGreaterEqual(MAX_AUTOMATIC_ATTEMPTS, 1)

    def test_recipient_not_on_platform_bounces(self):
        result = classify(131026, "recipient_not_on_platform")
        self.assertEqual(
            (result.failure_type, result.state), ("phone_invalid", "bounced")
        )
        self.assertFalse(result.retry)
