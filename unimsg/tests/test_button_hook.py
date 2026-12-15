from unittest.mock import patch

from odoo.addons.unimsg.models.unimsg_template_button import UnimsgTemplateButton
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import UnimsgCommon


@tagged("unimsg", "post_install", "-at_install")
class TestButtonDynamicHook(UnimsgCommon):
    """``_filter_dynamic_buttons`` is the single source of truth for placeholders."""

    def _button_vals(self, **kwargs):
        vals = {
            "name": "Site",
            "button_type": "url",
            "url_type": "static",
            "website_url": "https://example.com/",
        }
        vals.update(kwargs)
        return [(0, 0, vals)]

    def test_static_button_has_no_placeholder(self):
        template = self._make_template(button_ids=self._button_vals())
        self.assertFalse(template.button_ids.variable_ids)

    def test_extended_filter_allows_placeholder(self):
        """A bridge extending the hook gets its placeholder without a constraint error."""
        original = UnimsgTemplateButton._filter_dynamic_buttons

        def _extended(buttons):
            return original(buttons) + buttons.filtered(
                lambda b: b.button_type == "url" and b.website_url
            )

        with patch.object(UnimsgTemplateButton, "_filter_dynamic_buttons", _extended):
            template = self._make_template(button_ids=self._button_vals())
            self.assertEqual(len(template.button_ids.variable_ids), 1)

    def test_placeholder_on_static_button_is_refused(self):
        template = self._make_template(button_ids=self._button_vals())
        with self.assertRaises(ValidationError):
            template.button_ids.write(
                {
                    "variable_ids": [
                        (
                            0,
                            0,
                            {
                                "name": "{{1}}",
                                "demo_value": "x",
                                "line_type": "button",
                                "template_id": template.id,
                            },
                        )
                    ]
                }
            )
