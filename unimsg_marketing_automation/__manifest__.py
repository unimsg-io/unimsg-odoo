{
    "name": "Unimsg in Marketing Automation",
    "version": "20.0.1.3.0",
    "category": "Marketing/Marketing Automation",
    "author": "Unicore Technologies LTD",
    "website": "https://unimsg.io",
    "support": "support@unimsg.io",
    "license": "LGPL-3",
    "price": 0.0,
    "currency": "EUR",
    "summary": "Send unimsg templates from marketing campaigns and react to replies",
    "images": ["static/description/banner.png"],
    "depends": ["unimsg", "marketing_automation"],
    "data": [
        "security/unimsg_marketing_automation_security.xml",
        "views/marketing_activity_views.xml",
        "views/unimsg_template_views.xml",
        "views/marketing_campaign_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "unimsg_marketing_automation/static/src/**/*",
        ],
    },
    "auto_install": True,
}
