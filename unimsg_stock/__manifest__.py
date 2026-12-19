{
    "name": "Unimsg Stock",
    "version": "20.0.1.1.0",
    "category": "Marketing/Unimsg",
    "author": "Unicore Technologies LTD",
    "website": "https://www.odoopro.ae/modules/unimsg_stock",
    "license": "LGPL-3",
    "summary": "Send unimsg messages when a delivery is validated.",
    "images": ["static/description/banner.png"],
    "depends": ["stock", "unimsg"],
    "data": [
        "data/unimsg_template_data.xml",
        "views/res_config_settings_views.xml",
    ],
    "uninstall_hook": "_reset_unimsg_text_confirmation",
    "auto_install": True,
    "installable": True,
}
