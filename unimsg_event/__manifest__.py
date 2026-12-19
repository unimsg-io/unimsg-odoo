{
    "name": "Unimsg Events",
    "version": "20.0.1.4.0",
    "category": "Marketing/Events",
    "author": "Unicore Technologies LTD",
    "website": "https://www.odoopro.ae/modules/unimsg_event",
    "license": "LGPL-3",
    "summary": "Send event tickets and reminders through Unimsg",
    "description": """
Send event registration messages (tickets, reminders) through unimsg
templates, from the event communication schedulers.
""",
    "images": ["static/description/banner.png"],
    "depends": ["unimsg", "event"],
    "data": [
        "data/unimsg_template_data.xml",
        "data/ir_actions_server_data.xml",
        "views/unimsg_template_views.xml",
    ],
    "demo": ["data/event_mail_demo.xml"],
    "assets": {
        "web.assets_backend": [
            "unimsg_event/static/src/template_reference_field/*",
        ],
    },
    "auto_install": True,
    "installable": True,
}
