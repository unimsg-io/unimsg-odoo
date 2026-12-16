from odoo import api, fields, models

# Artwork shipped in static/img/platforms (copied from the unimsg UI).
# Platforms with a flat glyph tuned for small sizes (static/img/platforms/small);
# the others use the full artwork at every size.
SMALL_ARTWORK = {"whatsapp", "telegram", "instagram"}
PLATFORM_ARTWORK = {
    "whatsapp": "whatsapp",
    "telegram": "telegram",
    "instagram": "instagram",
    "bale": "bale",
    "rubika": "rubika",
    "eitaa": "eitaa",
    "webchat": "livechat",
}
DEFAULT_ICON_URL = "/unimsg/static/img/logo/logo-150x150.png"


class UnimsgPlatform(models.Model):
    """Static capability table of the channels unimsg can bridge.

    Records are shipped as data (``data/unimsg_platform_data.xml``). The values
    mirror the seed capabilities of the unimsg platform; the live values come
    from each adapter and are confirmed in P0.
    """

    _name = "unimsg.platform"
    _description = "Unimsg Platform"
    _order = "sequence, id"

    key = fields.Char(required=True, index=True)
    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    icon = fields.Char(help="Font Awesome class, e.g. fa-whatsapp.")
    icon_url = fields.Char(
        string="Icon",
        compute="_compute_icon_url",
        help="Platform icon URL, the compact variant when one exists.",
    )
    recipient_kind = fields.Selection(
        [
            ("phone", "Phone number"),
            ("mixed", "Phone or user id"),
            ("username", "Username / identifier"),
        ],
        required=True,
        default="phone",
    )
    max_text = fields.Integer(string="Max text length")
    max_file_mb = fields.Integer(string="Max file size (MB)")
    max_attachments = fields.Integer(default=1)
    interactive = fields.Boolean(string="Interactive buttons")
    reactions = fields.Boolean(string="Send reactions")
    read_receipts = fields.Boolean(string="Delivery/read receipts")
    formatting = fields.Boolean(
        string="Text markup",
        help="The channel renders *bold*/_italic_ markup.",
    )
    template_media_header = fields.Boolean(
        string="Media header in templates",
        default=True,
        help="The channel delivers the image/video/document header of a template "
        "together with its text. When off, the file is sent as a separate "
        "message right after the text.",
    )
    window_default = fields.Boolean(
        string="24h window by default",
        help="Default of the account window policy: enforce for this platform.",
    )

    _sql_constraints = [("key_unique", "unique(key)", "The platform key is unique.")]

    @api.depends("key")
    def _compute_icon_url(self):
        for platform in self:
            name = PLATFORM_ARTWORK.get(platform.key)
            if not name:
                platform.icon_url = DEFAULT_ICON_URL
            elif name in SMALL_ARTWORK:
                platform.icon_url = f"/unimsg/static/img/platforms/small/{name}.svg"
            else:
                platform.icon_url = f"/unimsg/static/img/platforms/{name}.svg"

    @api.model
    def _get_by_key(self, key):
        """Return the platform record for ``key`` (empty recordset if unknown)."""
        return self.search([("key", "=", key)], limit=1)

    def supports(self, feature: str) -> bool:
        """Return whether the platform supports ``feature``.

        Args:
            feature: ``interactive``, ``reactions``, ``read_receipts`` or
                ``formatting``.
        """
        self.ensure_one()
        return bool(self[feature]) if feature in self._fields else False
