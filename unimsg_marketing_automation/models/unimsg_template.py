import logging
import re

from urllib3.exceptions import LocationParseError

from odoo import models
from odoo.tools.mail import TEXT_URL_REGEX

_logger = logging.getLogger(__name__)


class UnimsgTemplate(models.Model):
    _inherit = "unimsg.template"

    def _get_additional_button_values(self, button):
        """Keep the ``tracked`` type of a button across a template sync.

        The remote template only knows a dynamic url; the local type and the
        tracked url are restored from the button before the sync.
        """
        values = super()._get_additional_button_values(button)
        if "sequence" not in button or button.get("button_type") != "url":
            return values
        before = self.button_ids.filtered(lambda b: b.sequence == button["sequence"])
        if before[:1].url_type == "tracked":
            values["url_type"] = "tracked"
            values["website_url"] = before[0].website_url
        return values

    def _get_url_button_data(self, button):
        data = super()._get_url_button_data(button)
        if button.url_type == "tracked":
            base_url = self.env["link.tracker"].get_base_url().strip("/")
            data.update({"url": base_url + "/{{1}}", "example": base_url + "/???"})
        return data

    def _get_send_template_vals(self, record, message):
        """Shorten tracked buttons and links of the body before sending."""
        template_vals, attachment = super()._get_send_template_vals(record, message)
        components = template_vals.get("components")
        if not components:
            return template_vals, attachment
        campaign = message.sudo().marketing_trace_ids.activity_id.campaign_id[:1]
        tracker_values = {"campaign_id": campaign.utm_campaign_id.id}
        mixin = self.env["mail.render.mixin"].sudo()
        base_url = self.env["link.tracker"].get_base_url()
        buttons = self.button_ids

        for component in components:
            if component["type"] != "button" or component.get("sub_type") != "url":
                continue
            index = component["index"]
            button = buttons[index] if index < len(buttons) else buttons.browse()
            if button.url_type != "tracked":
                continue
            short = mixin._shorten_links_text(button.website_url, tracker_values)
            short = f"{short}/um/{message.id}"
            component["parameters"][0]["text"] = short.replace(base_url, "").lstrip("/")

        if not campaign:
            return template_vals, attachment
        for component in components:
            if component["type"] != "body":
                continue
            for parameter in component["parameters"]:
                if parameter["type"] != "text" or not re.match(
                    TEXT_URL_REGEX, parameter["text"]
                ):
                    continue
                try:
                    short = mixin._shorten_links_text(parameter["text"], tracker_values)
                    parameter["text"] = f"{short}/um/{message.id}"
                except LocationParseError as err:
                    _logger.warning(
                        "Could not shorten link %s: %s", parameter["text"], err
                    )
        return template_vals, attachment
