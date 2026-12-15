from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request


class UnimsgMarketingAutomation(http.Controller):
    """Short-link redirection that remembers which message was clicked."""

    @http.route(
        "/r/<string:code>/um/<int:unimsg_message_id>", type="http", auth="public"
    )
    def unimsg_short_link_redirect(self, code, unimsg_message_id, **post):
        message_id = (
            request.env["unimsg.message"].sudo().browse(unimsg_message_id).exists().id
        )
        request.env["link.tracker.click"].sudo().add_click(
            code,
            ip=request.httprequest.remote_addr,
            country_code=request.geoip.country_code,
            unimsg_message_id=message_id,
        )
        redirect_url = request.env["link.tracker"].get_url_from_code(code)
        if not redirect_url:
            raise NotFound()
        return request.redirect(redirect_url, code=301, local=False)
