from odoo.addons.marketing_automation.tests.common import MarketingAutomationCommon
from odoo.addons.unimsg.tests.common import MockIncomingUnimsg, UnimsgCommon


class UnimsgMaCommon(MarketingAutomationCommon, UnimsgCommon, MockIncomingUnimsg):
    """Marketing automation fixtures plus the unimsg account and gateway mock."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tracked_btn_url = "https://www.tracked.button.com"
        cls.tracked_body_url = "https://www.tracked.body.com"
        cls.dynamic_btn_url = "https://www.dynamic.com"
        cls.ma_partner = cls.env["res.partner"].create(
            {
                "name": "MA Unimsg Partner",
                "mobile": "+32 499 12 34 56",
                "country_id": cls.env.ref("base.be").id,
            }
        )

    @classmethod
    def _make_ma_template(cls, **kwargs):
        vals = {
            "name": "MA Template",
            "template_name": "ma_template",
            "account_id": cls.account.id,
            "model_id": cls.env["ir.model"]._get_id("res.partner"),
            "phone_field": "mobile",
            "status": "approved",
            "template_uid": "tpl_ma",
            "body": "Hello {{1}}",
            "variable_ids": [
                (
                    0,
                    0,
                    {
                        "name": "{{1}}",
                        "line_type": "body",
                        "field_type": "free_text",
                        "demo_value": cls.tracked_body_url,
                    },
                )
            ],
            "button_ids": [
                (
                    0,
                    0,
                    {
                        "sequence": 0,
                        "name": "url_tracked",
                        "button_type": "url",
                        "url_type": "tracked",
                        "website_url": cls.tracked_btn_url,
                    },
                ),
                (
                    0,
                    0,
                    {
                        "sequence": 1,
                        "name": "url_dynamic",
                        "button_type": "url",
                        "url_type": "dynamic",
                        "website_url": cls.dynamic_btn_url,
                    },
                ),
            ],
        }
        vals.update(kwargs)
        return cls.env["unimsg.template"].create(vals)
