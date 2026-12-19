{
    "name": "Unimsg Stock",
    "version": "20.0.1.0.0",
    "category": "Marketing/Unimsg",
    "author": "Unocore Technologies LTD",
    "website": "https://www.odoopro.ae/modules/unimsg_stock",
    "license": "LGPL-3",
    "summary": "Send unimsg messages when a delivery is validated.",
    "depends": ["stock", "unimsg"],
    "data": [
        "data/unimsg_template_data.xml",
        "views/res_config_settings_views.xml",
    ],
    "uninstall_hook": "_reset_unimsg_text_confirmation",
    "auto_install": True,
    "installable": True,
}
