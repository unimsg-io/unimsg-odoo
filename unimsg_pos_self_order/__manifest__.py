{
    "name": "Unimsg - PoS Self Order",
    "version": "20.0.1.1.0",
    "category": "Marketing/Unimsg",
    "author": "Unicore Technologies LTD",
    "website": "https://unimsg.io",
    "support": "support@unimsg.io",
    "license": "LGPL-3",
    "price": 0.0,
    "currency": "EUR",
    "summary": "Send self order confirmations and receipts through unimsg.",
    "images": ["static/description/banner.png"],
    "depends": ["pos_self_order", "unimsg_pos"],
    "data": [
        "data/preset_data.xml",
        "views/pos_preset_views.xml",
    ],
    "assets": {
        "pos_self_order.assets": [
            "unimsg_pos_self_order/static/src/**/*",
        ],
    },
    "auto_install": True,
    "installable": True,
}
