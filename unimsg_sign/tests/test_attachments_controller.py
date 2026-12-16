import io
import zipfile

from odoo.tests import HttpCase, tagged

from odoo.addons.sign.tests.sign_request_common import SignRequestCommon
from odoo.addons.unimsg_sign.tests.common import UnimsgSignCommon


@tagged("unimsg", "unimsg_sign", "post_install", "-at_install")
class TestAttachmentsDownload(SignRequestCommon, UnimsgSignCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sign_request = cls.env["sign.request"].create(
            {
                "template_id": cls.template_3_roles.id,
                "reference": "Contract",
                "request_item_ids": [
                    (0, 0, {"partner_id": partner.id, "role_id": role.id})
                    for partner, role in (
                        (cls.partner_1, cls.role_signer_1),
                        (cls.partner_2, cls.role_signer_2),
                        (cls.partner_3, cls.role_signer_3),
                    )
                ],
            }
        )
        cls.attachment_1 = cls._attachment("first.pdf", b"first")
        cls.attachment_2 = cls._attachment("second.pdf", b"second")

    @classmethod
    def _attachment(cls, name, content):
        return cls.env["ir.attachment"].create(
            {"name": name, "raw": content, "mimetype": "application/pdf"}
        )

    def _url(self, token=None, attachment=None, request_id=None):
        url = "/sign/unimsg/download/attachments/%s/%s" % (
            request_id or self.sign_request.id,
            token or self.sign_request.access_token,
        )
        if attachment:
            url += f"/{attachment.id}"
        return url

    def test_invalid_token(self):
        self.sign_request.attachment_ids = self.attachment_1
        self.assertEqual(self.url_open(self._url(token="wrong")).status_code, 404)

    def test_unknown_request(self):
        self.assertEqual(self.url_open(self._url(request_id=999999)).status_code, 404)

    def test_no_attachment(self):
        self.sign_request.attachment_ids = False
        self.assertEqual(self.url_open(self._url()).status_code, 404)

    def test_single_attachment(self):
        self.sign_request.attachment_ids = self.attachment_1
        response = self.url_open(self._url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"first")
        self.assertIn("attachment", response.headers["Content-Disposition"])

    def test_zip_of_several_attachments(self):
        self.sign_request.attachment_ids = self.attachment_1 | self.attachment_2
        response = self.url_open(self._url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "application/zip")
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            contents = {name.split("/")[-1]: archive.read(name) for name in archive.namelist()}
        self.assertEqual(contents, {"first.pdf": b"first", "second.pdf": b"second"})

    def test_specific_attachment(self):
        self.sign_request.attachment_ids = self.attachment_1 | self.attachment_2
        response = self.url_open(self._url(attachment=self.attachment_2))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"second")

    def test_attachment_of_another_request_is_refused(self):
        self.sign_request.attachment_ids = self.attachment_1
        other = self._attachment("other.pdf", b"other")
        self.assertEqual(self.url_open(self._url(attachment=other)).status_code, 404)

    def test_download_link_uses_the_unimsg_route(self):
        self.sign_request.attachment_ids = self.attachment_1
        item = self.sign_request.request_item_ids[0]
        self.assertEqual(
            item.sudo().attachments_download_link,
            f"{item.get_base_url()}{self._url()}",
        )
