from . import models


def _reset_unimsg_text_confirmation(env):
    """Disable the text confirmation of the companies that used unimsg."""
    companies = env["res.company"].search(
        [
            ("stock_text_confirmation", "=", True),
            ("stock_confirmation_type", "=", "unimsg"),
        ]
    )
    companies.write({"stock_text_confirmation": False})
