# Copyright 2022-2024 Quartile
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models


class ProductTemplate(models.Model):
    _name = "product.template"
    _inherit = ["product.template", "seller.info.guard.mixin"]

    seller_id = fields.Many2one(
        "res.partner",
        domain="[('is_seller_partner','=',True)]",
        groups="product_seller.group_seller_viewer",
    )

    @api.model
    def _get_seller_info_fields(self):
        return super()._get_seller_info_fields() + ["seller_id"]

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get("seller_id") for vals in vals_list):
            self._check_seller_info_edit()
        return super().create(vals_list)

    def write(self, vals):
        if "seller_id" in vals:
            self._check_seller_info_edit()
        return super().write(vals)
