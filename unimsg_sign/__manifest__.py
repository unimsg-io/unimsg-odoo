{
    "name": "Unimsg Sign",
    "version": "20.0.1.1.0",
    "category": "Marketing/Unimsg",
    "author": "Unicore Technologies LTD",
    "website": "https://www.odoopro.ae/modules/unimsg_sign",
    "license": "LGPL-3",
    "summary": "Send signature requests through unimsg templates.",
    "images": ["static/description/banner.png"],
    "depends": ["sign", "unimsg"],
    "data": [
        "data/unimsg_template_data.xml",
        "wizard/sign_send_request_views.xml",
        "views/res_config_settings_views.xml",
        "report/sign_log_reports.xml",
    ],
    "auto_install": True,
    "installable": True,
}
