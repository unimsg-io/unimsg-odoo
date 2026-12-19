{
    "name": "Unimsg - Point of Sale",
    "version": "19.0.1.1.1",
    "category": "Marketing/Unimsg",
    "author": "Unicore Technologies LTD",
    "website": "https://unimsg.io",
    "support": "support@unimsg.io",
    "license": "LGPL-3",
    "price": 0.0,
    "currency": "EUR",
    "summary": "Send Point of Sale receipts and invoices through unimsg",
    "images": ["static/description/banner.png"],
    "depends": ["unimsg", "point_of_sale"],
    "data": [
        "data/unimsg_template_data.xml",
        "views/res_config_settings_views.xml",
        "views/pos_order_views.xml",
    ],
    "demo": ["data/point_of_sale_demo.xml"],
    "assets": {
        "point_of_sale._assets_pos": ["unimsg_pos/static/src/overrides/*"],
    },
    "auto_install": True,
}
