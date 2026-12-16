"""Template area of the enterprise 20.0 port.

* ``use_default_recipient`` (new): False where the template stored a phone field,
  so existing templates keep their recipient; ``phone_field`` is no longer required.
* ``user_mobile`` variable type renamed ``user_phone``.
* ``header_attachment_ids`` (many2many) becomes ``header_attachment_id`` (many2one):
  the first attachment is kept.

Plain SQL, idempotent: every step checks what is already done.
"""

import logging

_logger = logging.getLogger(__name__)


def _column_exists(cr, table, column):
    cr.execute(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = %s AND column_name = %s",
        (table, column),
    )
    return bool(cr.fetchone())


def _table_exists(cr, table):
    cr.execute("SELECT to_regclass(%s)", (table,))
    return bool(cr.fetchone()[0])


def migrate(cr, version):
    if not _table_exists(cr, "unimsg_template"):
        return

    if not _column_exists(cr, "unimsg_template", "use_default_recipient"):
        cr.execute("ALTER TABLE unimsg_template ADD COLUMN use_default_recipient boolean")
        cr.execute(
            "UPDATE unimsg_template SET use_default_recipient = "
            "(phone_field IS NULL OR phone_field = '')"
        )
        _logger.info("unimsg: use_default_recipient initialised on templates")

    if _table_exists(cr, "unimsg_template_variable"):
        cr.execute(
            "UPDATE unimsg_template_variable SET field_type = 'user_phone' "
            "WHERE field_type = 'user_mobile'"
        )

    if not _column_exists(cr, "unimsg_template", "header_attachment_id"):
        cr.execute(
            "ALTER TABLE unimsg_template ADD COLUMN header_attachment_id integer "
            "REFERENCES ir_attachment(id) ON DELETE SET NULL"
        )
        rel = "ir_attachment_unimsg_template_rel"
        if _table_exists(cr, rel):
            cr.execute(
                f"""
                UPDATE unimsg_template t
                   SET header_attachment_id = r.ir_attachment_id
                  FROM (
                        SELECT DISTINCT ON (unimsg_template_id)
                               unimsg_template_id, ir_attachment_id
                          FROM {rel}
                         ORDER BY unimsg_template_id, ir_attachment_id
                       ) r
                 WHERE r.unimsg_template_id = t.id
                """
            )
