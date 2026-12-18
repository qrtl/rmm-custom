# Copyright 2024 Quartile
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models


class StockQuant(models.Model):
    _name = "stock.quant"
    _inherit = ["stock.quant", "seller.info.guard.mixin"]

    # We assume that there is just a single (internal) quant per product;
    # the performance risk of `store=True` is minimal.
    seller_id = fields.Many2one(related="product_id.seller_id", store=True)

    @api.model
    def _get_seller_info_fields(self):
        return super()._get_seller_info_fields() + ["seller_id"]
