from odoo import api, models
from odoo.fields import Domain


class UnimsgTemplate(models.Model):
    _inherit = "unimsg.template"

    @api.model
    def _search(self, domain, *args, **kwargs):
        """Emulate a domain on the scheduler's Reference field.

        A Reference field cannot carry a domain, so the event views pass the
        context key ``filter_template_on_event``; when set, only approved
        templates of ``event.registration`` are found.
        """
        if self.env.context.get("filter_template_on_event"):
            domain = Domain.AND(
                [
                    [("model", "=", "event.registration")],
                    [("status", "=", "approved")],
                    domain,
                ]
            )
        return super()._search(domain, *args, **kwargs)

    @api.private
    def fetch(self, field_names=None):
        # reading must not be tightened: normal ACLs and rules apply
        return super(
            UnimsgTemplate, self.with_context(filter_template_on_event=False)
        ).fetch(field_names)

    def unlink(self):
        refs = [f"{template._name},{template.id}" for template in self]
        res = super().unlink()
        domain = [("template_ref", "in", refs)]
        self.env["event.mail"].sudo().search(domain).unlink()
        self.env["event.type.mail"].sudo().search(domain).unlink()
        return res

    def _unimsg_event_setup_demo(self, account):
        """Bind the account-less event demo templates to ``account``."""
        demo = self.filtered(
            lambda t: not t.account_id and t.model == "event.registration"
        )
        demo.write({"account_id": account.id})
        return demo
