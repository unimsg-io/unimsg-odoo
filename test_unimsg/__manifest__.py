{
    "name": "Unimsg Tests",
    "version": "18.0.1.3.0",
    "category": "Hidden",
    "sequence": 9898,
    "author": "Unicore Technologies LTD",
    "website": "https://unimsg.io",
    "support": "support@unimsg.io",
    "license": "LGPL-3",
    "price": 0.0,
    "currency": "EUR",
    "summary": "Test-only models and behaviour tests of the unimsg module",
    "description": """
Test-only module: it holds models used to exercise unimsg independently of any
real application (composer, discuss channels, server actions, webhook flow).
Never install it in production.
""",
    "images": ["static/description/banner.png"],
    "depends": ["contacts", "mail", "portal", "phone_validation", "unimsg"],
    "data": ["security/ir.model.access.csv"],
    "assets": {
        "web.assets_tests": ["test_unimsg/static/tests/tours/**/*"],
    },
    "installable": True,
    "auto_install": False,
}
