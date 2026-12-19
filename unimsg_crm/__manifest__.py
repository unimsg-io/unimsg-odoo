{
    "name": "Unimsg CRM",
    "version": "20.0.1.1.0",
    "category": "Marketing/Unimsg",
    "author": "Unicore Technologies LTD",
    "website": "https://unimsg.io",
    "support": "support@unimsg.io",
    "license": "LGPL-3",
    "price": 0.0,
    "currency": "EUR",
    "summary": "Continue unimsg conversations directly from CRM leads.",
    "images": ["static/description/banner.png"],
    "depends": ["crm", "unimsg"],
    "data": [
        "data/utm_data.xml",
        "views/crm_lead_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "unimsg_crm/static/src/core/common/thread_action_patch.js",
        ],
    },
    "auto_install": True,
    "installable": True,
}
