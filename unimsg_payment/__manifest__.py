{
    "name": "Unimsg - Payment",
    "version": "19.0.1.1.1",
    "category": "Marketing/Unimsg",
    "author": "Unicore Technologies LTD",
    "website": "https://www.odoopro.ae/modules/unimsg_payment",
    "license": "LGPL-3",
    "summary": "Send payment links to customers through unimsg",
    "description": "Adds a Send by Unimsg button to the payment link wizard.",
    "images": ["static/description/banner.png"],
    "depends": ["unimsg", "payment"],
    "data": [
        "data/unimsg_template_data.xml",
        "data/ir_actions_server_data.xml",
        "views/payment_link_wizard_views.xml",
    ],
    "auto_install": True,
    "installable": True,
}
