import base64

import itertools
import json
from contextlib import contextmanager
from unittest.mock import patch

from odoo.addons.unimsg.tests.common import MockIncomingUnimsg, UnimsgCommon
from odoo.addons.unimsg.tools.unimsg_api import UnimsgApi
from odoo.addons.unimsg.tools.unimsg_exception import UnimsgError

__all__ = ["MockIncomingUnimsg", "UnimsgFullCase"]

_counter = itertools.count(1)


class UnimsgFullCase(UnimsgCommon, MockIncomingUnimsg):
    maxDiff = None
    """Shared fixtures and helpers of the ``test_unimsg`` tests.

    Extends the core :class:`UnimsgCommon` with test-model records, a template
    on the base test model, a report, a media store and assertion helpers
    working on messages, composers and discuss channels.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_unimsg_admin = cls.user_admin_unimsg
        cls.company_admin.country_id = cls.env.ref("base.us")
        cls.user_admin.country_id = cls.env.ref("base.be")
        for index, user in enumerate(
            cls.user_admin
            + cls.user_employee
            + cls.user_unimsg_admin
            + cls.user_employee_unimsg
        ):
            user.phone = f"+32 485 00 11 {index:02d}"
        cls.account_2 = cls.env["unimsg.account"].create(
            {
                "name": "Test WA 2",
                "platform": "whatsapp",
                "app_uid": "1005",
                "app_secret": "other-s3cr3t" * 3,
                "account_uid": "2005",
                "graph_base_url": "https://graph.unimsg.example",
                "phone_uid": "3005",
                "token": "tok_test_2",
                "notify_user_ids": [(6, 0, cls.user_admin_unimsg.ids)],
            }
        )
        country_be = cls.env.ref("base.be")
        cls.test_partner = cls.env["res.partner"].create(
            {
                "country_id": country_be.id,
                "email": "unimsg.customer@test.example.com",
                "name": "Unimsg Customer",
                "phone": "0485221100",
            }
        )
        cls.test_base_records = cls.env["unimsg.test.base"].create(
            [
                {
                    "country_id": country_be.id,
                    "name": "Test <b>Without Partner</b>r",
                    "phone": "+32499123456",
                },
                {
                    "country_id": country_be.id,
                    "customer_id": cls.test_partner.id,
                    "name": "Test <b>With partner</b>",
                },
            ]
        )
        cls.test_base_record_nopartner, cls.test_base_record_partner = (
            cls.test_base_records
        )
        cls.unimsg_template = cls.env["unimsg.template"].create(
            {
                "body": "Hello World",
                "model_id": cls.env["ir.model"]._get_id("unimsg.test.base"),
                "name": "Unimsg Template",
                "template_name": "unimsg_template",
                "status": "approved",
                "account_id": cls.account.id,
            }
        )

        cls.test_report = cls.env["ir.actions.report"].create(
            {
                "model": "unimsg.test.base",
                "name": "Test Report",
                "print_report_name": "'TestReport for %s' % object.name",
                "report_type": "qweb-pdf",
                "report_name": "test_unimsg.unimsg_base_template_report",
            }
        )
        view = cls.env["ir.ui.view"].create(
            {
                "arch_db": '<div><p t-foreach="docs" t-as="doc">External report '
                'for <t t-out="doc.name"/></p></div>',
                "key": "test_unimsg.unimsg_base_template_report",
                "name": "test_unimsg.unimsg_base_template_report",
                "type": "qweb",
            }
        )
        cls.env["ir.model.data"].create(
            {
                "model": "ir.ui.view",
                "module": "test_unimsg",
                "name": "unimsg_base_template_report",
                "res_id": view.id,
            }
        )

        # attachments usable as template headers / composer attachments
        png = (
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA"
            "60e6kgAAAABJRU5ErkJggg=="
        )
        cls.image_attachment = cls.env["ir.attachment"].create(
            {"name": "image.png", "raw": base64.b64decode(png), "mimetype": "image/png"}
        )
        cls.video_attachment = cls.env["ir.attachment"].create(
            {
                "name": "video.mp4",
                "raw": b"\x00\x00\x00\x18ftypmp42video",
                "mimetype": "video/mp4",
            }
        )
        cls.document_attachment = cls.env["ir.attachment"].create(
            {
                "name": "document.pdf",
                "raw": b"%PDF-1.4 unimsg test document",
                "mimetype": "application/pdf",
            }
        )
        cls.audio_attachment = cls.env["ir.attachment"].create(
            {
                "name": "audio.ogg",
                "raw": b"OggS unimsg test audio",
                "mimetype": "audio/ogg",
            }
        )
        # readable by employees through the template they are linked to
        (
            cls.image_attachment
            + cls.video_attachment
            + cls.document_attachment
            + cls.audio_attachment
        ).write({"res_model": "unimsg.template", "res_id": cls.unimsg_template.id})
        cls.env.flush_all()

    # ------------------------------------------------------------
    # GATEWAY
    # ------------------------------------------------------------

    @contextmanager
    def mockUnimsgGateway(self, responses=None, flush=True):
        """Core gateway mock + media upload/download backed by a store.

        Sending is asynchronous: unless ``flush`` is False, what the block queued
        is sent (by the cron, as superuser) when it ends.
        """
        self._media_store = getattr(self, "_media_store", {})
        self._um_max_msg_id = self._max_id("unimsg.message")

        def _upload_media(api, attachment):
            return f"test_media_{attachment.id}"

        def _get_media(api, media_id):
            if media_id not in self._media_store:
                raise UnimsgError("media not found")
            return self._media_store[media_id], "application/octet-stream"

        queue = list(responses or [])
        self._sent = []

        def _send_message(api, to, message_type, send_vals, **kwargs):
            self._sent.append(
                {
                    "account": api.account,
                    "to": to,
                    "type": message_type,
                    "vals": send_vals,
                    **kwargs,
                }
            )
            if queue:
                item = queue.pop(0)
                if isinstance(item, Exception):
                    raise item
                return item
            return {
                "msg_uid": f"test_um_{next(_counter)}",
                "wa_id": to,
                "degraded": False,
                "degraded_note": "",
            }

        with patch.object(UnimsgApi, "send_message", _send_message), patch.object(
            UnimsgApi, "mark_read", lambda *a, **k: True
        ), patch.object(UnimsgApi, "upload_media", _upload_media), patch.object(
            UnimsgApi, "get_media", _get_media
        ):
            self._gateway_active = True
            try:
                yield
            finally:
                self._gateway_active = False
            if flush:
                self.env["unimsg.message"].sudo()._send_cron()

    def _max_id(self, model):
        return (
            self.env[model]
            .sudo()
            .with_context(active_test=False)
            .search([], order="id desc", limit=1)
            .id
            or 0
        )

    @property
    def _new_um_msg(self):
        """``unimsg.message`` created since the last gateway mock started."""
        return (
            self.env["unimsg.message"]
            .sudo()
            .search([("id", ">", getattr(self, "_um_max_msg_id", 0))], order="id")
        )

    # ------------------------------------------------------------
    # INCOMING
    # ------------------------------------------------------------

    def _receive_unimsg_message(
        self,
        account,
        body,
        sender,
        message_type="text",
        additional_message_values=None,
        content_values=None,
        sender_name=None,
        use_http=False,
        secret=None,
    ):
        """Simulate a callback with one inbound message and process it.

        Inside a gateway block the queued messages are sent first: the customer
        answers *after* the cron delivered what the agent sent.

        Without ``use_http`` the change is handed to the account directly; with
        it, the signed request goes through the controller and the event cron.
        """
        if getattr(self, "_gateway_active", False):
            self.env["unimsg.message"].sudo()._send_cron()
        self._max_partner_id = self._max_id("res.partner")
        self._max_mail_msg_id = self._max_id("mail.message")
        msg_uid = f"wamid.test_{next(_counter)}"
        value = self._text_value(sender, body, msg_uid, name=sender_name)
        message = value["messages"][0]
        if message_type != "text":
            message["type"] = message_type
            message.pop("text", None)
            if content_values is not None:
                message[message_type] = content_values
        message.update(additional_message_values or {})
        if use_http:
            res = self._post_webhook(account, "messages", value, secret=secret)
            self.assertEqual(res.status_code, 200)
            self.env["unimsg.webhook.event"]._cron_process()
        else:
            account._process_webhook_event("messages", value)
        return msg_uid

    def _receive_unimsg_status(self, account, msg_uid, status, errors=None):
        """Apply a status callback on ``msg_uid``."""
        item = {"id": msg_uid, "status": status, "recipient_id": "0"}
        if errors:
            item["errors"] = errors
        account._process_webhook_event("messages", {"statuses": [item]})

    @property
    def _new_partners(self):
        return (
            self.env["res.partner"]
            .sudo()
            .search([("id", ">", getattr(self, "_max_partner_id", 0))])
        )

    @property
    def _new_msgs(self):
        return (
            self.env["mail.message"]
            .sudo()
            .search([("id", ">", getattr(self, "_max_mail_msg_id", 0))])
        )

    # ------------------------------------------------------------
    # COMPOSER
    # ------------------------------------------------------------

    def _instanciate_unimsg_composer_from_records(
        self, template, records, with_user=False
    ):
        """Create a composer on ``records`` as ``with_user`` (default: env user)."""
        user = with_user or self.env.user
        records = records.with_user(user)
        return (
            self.env["unimsg.composer"]
            .with_user(user)
            .with_context(active_model=records._name, active_ids=records.ids)
            .create(
                {
                    "res_model": records._name,
                    "res_ids": json.dumps(records.ids),
                    "template_id": template.id,
                }
            )
        )

    def send_template(self, template, records, with_user=False):
        """Send ``template`` on ``records`` through a composer."""
        composer = self._instanciate_unimsg_composer_from_records(
            template, records, with_user=with_user
        )
        with self.mockUnimsgGateway():
            return composer.action_send_unimsg_template()

    # ------------------------------------------------------------
    # ASSERTIONS
    # ------------------------------------------------------------

    def _assertRecordValues(self, record, values, label=""):
        for fname, expected in (values or {}).items():
            with self.subTest(field=fname, label=label):
                current = record[fname]
                if fname == "raw":
                    current = current.content
                self.assertEqual(current, expected, f"{fname} mismatch")

    def _assertUnimsgMessage(
        self,
        message,
        status="sent",
        fields_values=None,
        attachment_values=None,
        mail_message_values=None,
    ):
        """Check a ``unimsg.message`` (state, fields, mail message, attachment)."""
        if status:
            self.assertEqual(
                message.state,
                status,
                f"{message.failure_type} / {message.failure_reason}",
            )
        self._assertRecordValues(message, fields_values, "message")
        self._assertRecordValues(
            message.mail_message_id, mail_message_values, "mail.message"
        )
        if attachment_values:
            attachments = message.mail_message_id.attachment_ids
            name = attachment_values.get("name")
            if name:
                attachments = attachments.filtered(lambda a: a.name == name)
            self.assertEqual(len(attachments), 1, "one matching attachment expected")
            self._assertRecordValues(attachments, attachment_values, "attachment")

    def assertUnimsgMessageFromRecord(self, record, status="sent", **kwargs):
        """Check the latest message logged on ``record``."""
        messages = (
            self.env["unimsg.message"]
            .sudo()
            .search(
                [
                    ("mail_message_id.model", "=", record._name),
                    ("mail_message_id.res_id", "=", record.id),
                ],
                order="id desc",
            )
        )
        self.assertTrue(messages, f"no unimsg message for {record}")
        self._assertUnimsgMessage(messages[0], status=status, **kwargs)
        return messages[0]

    def assertUnimsgMessage(self, status, fields_values=None, **kwargs):
        """Check the newest message created since the gateway was mocked."""
        message = self._new_um_msg[-1:] or self.env["unimsg.message"].sudo().search(
            [], order="id desc", limit=1
        )
        self._assertUnimsgMessage(
            message, status=status, fields_values=fields_values, **kwargs
        )
        return message

    def assertUnimsgDiscussChannel(
        self,
        identifier,
        account=None,
        new_partner_values=None,
        channel_values=None,
        msg_count=None,
        um_msg_count=None,
        um_message_fields_values=None,
        um_mail_message_values=None,
        channel_domain=None,
    ):
        """Find the single channel of ``identifier`` and check its content."""
        domain = [
            ("channel_type", "=", "unimsg"),
            ("unimsg_identifier", "=", identifier),
            ("unimsg_account_id", "=", (account or self.account).id),
        ] + (channel_domain or [])
        channel = self.env["discuss.channel"].sudo().search(domain)
        self.assertEqual(len(channel), 1, f"one channel expected for {identifier}")
        if new_partner_values is not None:
            self.assertEqual(len(self._new_partners), 1)
            self._assertRecordValues(self._new_partners, new_partner_values, "partner")
        self._assertRecordValues(channel, channel_values, "channel")
        if msg_count is not None:
            self.assertEqual(
                len(channel.message_ids),
                msg_count,
                [(m.message_type, m.body) for m in channel.message_ids],
            )
        messages = (
            self.env["unimsg.message"]
            .sudo()
            .search([("mail_message_id", "in", channel.message_ids.ids)], order="id")
        )
        if um_msg_count is not None:
            self.assertEqual(len(messages), um_msg_count)
        if um_message_fields_values or um_mail_message_values:
            self.assertTrue(messages)
            self._assertUnimsgMessage(
                messages[-1],
                status=None,
                fields_values=um_message_fields_values,
                mail_message_values=um_mail_message_values,
            )
        return channel

    def simulate_conversation(
        self,
        template,
        record,
        sender,
        template_with_user=False,
        exp_channel_domain=None,
        exp_msg_count=None,
        exp_um_msg_count=None,
        receive_message_values=None,
    ):
        """Optionally send ``template`` on ``record``, then receive an answer."""
        if template:
            composer = self._instanciate_unimsg_composer_from_records(
                template, record, with_user=template_with_user
            )
            with self.mockUnimsgGateway():
                composer.action_send_unimsg_template()
                self._last_template_msg = self._new_um_msg[:1]
        with self.mockUnimsgGateway():
            self._receive_unimsg_message(
                self.account,
                "Hello",
                sender,
                additional_message_values=receive_message_values,
            )
        self._last_inbound_msg = self._new_um_msg[:1]
        return self.assertUnimsgDiscussChannel(
            sender,
            channel_domain=exp_channel_domain,
            msg_count=exp_msg_count,
            um_msg_count=exp_um_msg_count,
        )
