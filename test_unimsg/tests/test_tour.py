from odoo.tests import HttpCase, tagged

from .common import UnimsgFullCase


@tagged("unimsg", "unimsg_test_models", "post_install", "-at_install")
class TestUnimsgTours(UnimsgFullCase, HttpCase):
    def test_unimsg_partner_tour(self):
        """The partner form counts its conversations and opens them.

        Partner 32499123456 must show one conversation. [The tour needs a
        headless browser: it is skipped where none is installed.]
        """
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(
                self.account, "Testing message from 32499123456", "32499123456"
            )
        self.start_tour("/web", "unimsg_partner_tour", login="admin")
