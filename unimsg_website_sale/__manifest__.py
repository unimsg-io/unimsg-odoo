{
    "name": "Unimsg - Website Sale",
    "version": "19.0.1.2.0",
    "category": "Marketing/Unimsg",
    "author": "Unicore Technologies LTD",
    "website": "https://www.odoopro.ae/modules/unimsg_website_sale",
    "license": "LGPL-3",
    "summary": "Send order details through unimsg when a web order is confirmed",
    "description": "Pick a unimsg template per website, sent on order confirmation.",
    "images": ["static/description/banner.png"],
    "depends": ["unimsg", "website_sale"],
    "data": [
        "views/res_config_settings_views.xml",
        "data/website_data.xml",
    ],
    "auto_install": True,
    "installable": True,
}
