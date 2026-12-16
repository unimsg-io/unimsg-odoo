from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import SQL, split_every


class Website(models.Model):
    _inherit = "website"

    unimsg_sale_template_id = fields.Many2one(
        comodel_name="unimsg.template",
        string="Order Confirmation Template",
        domain=[("model", "=", "sale.order"), ("status", "=", "approved")],
        help="Sent to the customer when an order of this website is confirmed.",
    )
    unimsg_sale_cart_recovery_template_id = fields.Many2one(
        comodel_name="unimsg.template",
        string="Abandoned Cart Template",
        domain=[("model", "=", "sale.order"), ("status", "=", "approved")],
        help="Sent to the customer to recover an abandoned cart.",
    )
    send_abandoned_cart_unimsg_activation_time = fields.Datetime(
        string="Abandoned cart Unimsg follow-up activation time",
        help="Only carts created after this time receive the Unimsg follow-up.",
        compute="_compute_send_abandoned_cart_unimsg_activation_time",
        store=True,
    )

    def write(self, vals):
        res = super().write(vals)
        if (
            "send_abandoned_cart_followup" in vals
            or "unimsg_sale_cart_recovery_template_id" in vals
        ):
            self._toggle_abandoned_cart_unimsg_cron()
        return res

    @api.depends("send_abandoned_cart_followup", "unimsg_sale_cart_recovery_template_id")
    def _compute_send_abandoned_cart_unimsg_activation_time(self):
        for website in self:
            if (
                website.send_abandoned_cart_followup
                and website.unimsg_sale_cart_recovery_template_id
            ):
                website.send_abandoned_cart_unimsg_activation_time = (
                    fields.Datetime.now()
                )

    @api.model
    def _toggle_abandoned_cart_unimsg_cron(self):
        """Enable the cron if a website uses the feature, disable it otherwise."""
        cron = self.env.ref(
            "unimsg_website_sale.ir_cron_send_abandoned_cart_unimsg",
            raise_if_not_found=False,
        )
        if not cron:
            return
        cron.sudo().active = bool(
            self.sudo().search_count(
                [
                    ("send_abandoned_cart_followup", "=", True),
                    ("unimsg_sale_cart_recovery_template_id", "!=", False),
                ],
                limit=1,
            )
        )

    @api.model
    def _cron_send_abandoned_cart_unimsg(self):
        """Send the Unimsg follow-up of abandoned carts (batches of 10).

        Only carts created after the website's activation time are considered.
        Carts whose customer has no phone are flagged as handled, not retried.
        """
        website_domain = Domain(
            [
                ("send_abandoned_cart_followup", "=", True),
                ("unimsg_sale_cart_recovery_template_id", "!=", False),
            ]
        )
        all_abandoned_carts = self.env["sale.order"]._read_group(
            Domain(
                [
                    ("is_abandoned_cart", "=", True),
                    ("website_id", "in", website_domain),
                    ("cart_recovery_unimsg_sent", "=", False),
                ]
            )
            & Domain.custom(
                to_sql=lambda table: SQL(
                    "%s >= %s",
                    table.date_order,
                    table._join("website_id").send_abandoned_cart_unimsg_activation_time,
                )
            ),
            groupby=["website_id"],
            aggregates=["id:recordset", "id:count"],
        )
        if not all_abandoned_carts:
            return

        self.env["ir.cron"]._commit_progress(
            remaining=sum(count for _website, _carts, count in all_abandoned_carts)
        )
        for _website, cart_group, _count in all_abandoned_carts:
            abandoned_carts = cart_group._filter_can_send_abandoned_cart_followup()
            abandoned_carts = abandoned_carts.filtered("partner_id.phone")
            failed_carts = cart_group - abandoned_carts
            failed_carts.write({"cart_recovery_unimsg_sent": True})
            self.env["ir.cron"]._commit_progress(len(failed_carts))
            for carts_batch in split_every(
                10, abandoned_carts.ids, self.env["sale.order"].browse
            ):
                carts_batch._cart_recovery_unimsg_send()
                self.env["ir.cron"]._commit_progress(len(carts_batch))

    @api.model
    def _get_settings_to_copy_onto_new_default_website(self):
        return super()._get_settings_to_copy_onto_new_default_website() + [
            "unimsg_sale_template_id"
        ]
