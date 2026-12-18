# Copyright 2026 Quartile (https://www.quartile.co)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, models


class ProductProduct(models.Model):
    _name = "product.product"
    _inherit = ["product.product", "seller.info.guard.mixin"]

    # product_tmpl_id is auto_join: a domain on the inherited seller_id joins the
    # template table without going through the template's _search().
    @api.model
    def _get_seller_info_fields(self):
        return super()._get_seller_info_fields() + ["seller_id"]
