{
    "name": "Unimsg",
    "version": "18.0.1.2.1",
    "category": "Marketing/Unimsg",
    "author": "Unicore Technologies LTD",
    "website": "https://unimsg.io",
    "support": "support@unimsg.io",
    "license": "LGPL-3",
    "price": 0.0,
    "currency": "EUR",
    "summary": (
        "Chat with customers on WhatsApp, Telegram, Instagram, Bale, "
        "Rubika, Eitaa and live chat through unimsg"
    ),
    "description": """
Unimsg
======

Send and receive messages on every channel supported by unimsg
(WhatsApp, Telegram, Instagram, Bale, Rubika, Eitaa, web chat) using
its WhatsApp-Cloud compatible Graph API.

- Conversations are Discuss channels, with a platform icon.
- Message templates with rules-based review, variables and buttons.
- Send templates from any record, automated actions or in batch.
- Queued sending, retries, opt-out handling and webhook processing.
""",
    "depends": ["mail", "phone_validation", "base_setup"],
    "external_dependencies": {"python": ["phonenumbers"]},
    "data": [
        # data
        "data/ir_module_category_data.xml",
        # security
        "security/res_groups.xml",
        "security/ir.model.access.csv",
        "security/ir_rules.xml",
        # data
        "data/unimsg_platform_data.xml",
        "data/ir_cron_data.xml",
        "data/ir_actions_server_data.xml",
        "data/unimsg_templates_preview.xml",
        # wizards
        "wizard/unimsg_preview_views.xml",
        "wizard/unimsg_composer_views.xml",
        # views
        "views/unimsg_account_views.xml",
        "views/unimsg_message_views.xml",
        "views/unimsg_template_views.xml",
        "views/unimsg_template_button_views.xml",
        "views/unimsg_template_variable_views.xml",
        "views/unimsg_webhook_event_views.xml",
        "views/discuss_channel_views.xml",
        "views/ir_actions_server_views.xml",
        "views/res_partner_views.xml",
        "views/res_config_settings_views.xml",
        "views/res_users_views.xml",
        # menus
        "views/unimsg_menus.xml",
    ],
    "demo": [
        "data/unimsg_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "unimsg/static/src/scss/*.scss",
            "unimsg/static/src/core/common/**/*",
            "unimsg/static/src/core/web/**/*",
            "unimsg/static/src/core/public_web/**/*",
            "unimsg/static/src/**/common/**/*",
            "unimsg/static/src/**/web/**/*",
            "unimsg/static/src/components/**/*",
            "unimsg/static/src/views/**/*",
            # Dark mode files must not load in light mode
            ("remove", "unimsg/static/src/**/*.dark.scss"),
        ],
        "web.assets_web_dark": [
            "unimsg/static/src/**/*.dark.scss",
        ],
        "web.assets_unit_tests": [
            "unimsg/static/tests/**/*",
        ],
    },
    "images": ["static/description/banner.png"],
    "application": True,
    "installable": True,
}
