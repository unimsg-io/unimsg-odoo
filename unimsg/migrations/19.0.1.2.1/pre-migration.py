"""Odoo 19: ``res.users.mobile`` is gone, the variable type is ``user_phone``."""


def migrate(cr, version):
    cr.execute("SELECT to_regclass('unimsg_template_variable')")
    if not cr.fetchone()[0]:
        return
    cr.execute(
        "UPDATE unimsg_template_variable SET field_type = 'user_phone' "
        "WHERE field_type = 'user_mobile'"
    )
