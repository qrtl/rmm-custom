# Copyright 2024 Quartile
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Product Seller",
    "category": "Stock",
    "version": "15.0.1.0.0",
    "author": "Quartile Limited",
    "website": "https://www.quartile.co",
    "license": "LGPL-3",
    "depends": ["product", "stock"],
    "data": [
        "security/product_seller_security.xml",
        "views/product_template_views.xml",
        "views/res_partner_views.xml",
    ],
    "installable": True,
}
