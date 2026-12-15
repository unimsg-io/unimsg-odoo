from odoo import fields, models


class UnimsgContactIdentity(models.Model):
    """How a partner is known on one unimsg account (phone, user id, username).

    Replaces enterprise's BSUID table: Telegram, Bale, Rubika, Instagram and
    live-chat senders have no phone number, so the identifier seen in ``from``
    is the only link between a conversation and a partner.
    """

    _name = "unimsg.contact.identity"
    _description = "Unimsg Contact Identity"
    _rec_name = "identifier"

    account_id = fields.Many2one(
        "unimsg.account", required=True, ondelete="cascade", index=True
    )
    partner_id = fields.Many2one(
        "res.partner", required=True, ondelete="cascade", index=True
    )
    identifier = fields.Char(required=True, index=True)
    identifier_kind = fields.Selection(
        [("phone", "Phone"), ("user_id", "User id"), ("username", "Username")],
        default="username",
        required=True,
    )
    wa_id = fields.Char(string="Remote id", index="btree_not_null")
    display_name_remote = fields.Char(string="Remote name")
    last_inbound_at = fields.Datetime()
    opted_out = fields.Boolean(default=False)

    _sql_constraints = [
        (
            "account_identifier_unique",
            "unique(account_id, identifier)",
            "This identifier already exists on the account.",
        ),
    ]
