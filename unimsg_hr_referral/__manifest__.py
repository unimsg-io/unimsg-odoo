{
    "name": "Unimsg - Employee Referral",
    "version": "19.0.1.2.0",
    "category": "Marketing/Unimsg",
    "author": "Unicore Technologies LTD",
    "website": "https://www.odoopro.ae/modules/unimsg_hr_referral",
    "license": "LGPL-3",
    "summary": "Share job positions with friends through unimsg",
    "description": "Adds a Send Unimsg button to the referral job kanban.",
    "images": ["static/description/banner.png"],
    "depends": ["unimsg", "hr_referral"],
    "data": [
        "views/hr_job_views.xml",
        "data/unimsg_template_data.xml",
        "data/ir_actions_server_data.xml",
    ],
    "auto_install": True,
    "installable": True,
}
