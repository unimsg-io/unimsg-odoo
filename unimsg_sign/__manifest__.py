{
    "name": "Unimsg Sign",
    "version": "20.0.1.0.0",
    "category": "Marketing/Unimsg",
    "author": "OdooPro",
    "website": "https://www.odoopro.ae/modules/unimsg_sign",
    "license": "AGPL-3",
    "summary": "Send signature requests through unimsg templates.",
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
