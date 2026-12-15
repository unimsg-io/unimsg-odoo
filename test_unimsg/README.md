# Unimsg Tests (`test_unimsg`)

Test-only module (`auto_install` is False, never install it in production).
It defines the `unimsg.test.*` models and the behaviour tests of the core
`unimsg` module.

    odoo-bin -d <db> -i unimsg,test_unimsg --test-tags /test_unimsg
