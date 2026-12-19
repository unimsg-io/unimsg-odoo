{
    "name": "Unimsg CRM",
    "version": "20.0.1.1.0",
    "category": "Marketing/Unimsg",
    "author": "Unicore Technologies LTD",
    "website": "https://www.odoopro.ae/modules/unimsg_crm",
    "license": "LGPL-3",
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
