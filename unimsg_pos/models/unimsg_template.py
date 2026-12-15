from ast import literal_eval

from odoo import api, models


class UnimsgTemplate(models.Model):
    _inherit = "unimsg.template"

    @api.model
    def _find_default_for_model(self, model_name, account=None):
        template = super()._find_default_for_model(model_name, account=account)
        if model_name != "pos.order":
            return template
        # POS orders are only messaged with marketing templates by hand
        return self.search(
            [
                ("model", "=", model_name),
                ("status", "=", "approved"),
                ("template_type", "=", "marketing"),
                "|",
                ("allowed_user_ids", "=", False),
                ("allowed_user_ids", "in", self.env.user.ids),
            ]
            + ([("account_id", "=", account.id)] if account else []),
            limit=1,
        )

    def button_create_action(self):
        actions = super().button_create_action()
        for action in actions:
            if action.binding_model_id.model == "pos.order":
                context = dict(literal_eval(action.context or "{}"))
                action.context = repr(context | {"template_types": ["marketing"]})
        return actions
