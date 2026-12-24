# Copyright 2022-2024 Quartile
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    seller_id = fields.Many2one(
        "res.partner",
        domain="[('is_seller_partner','=',True)]",
        groups="product_seller.group_seller_viewer",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get("seller_id") for vals in vals_list):
            self.env["res.partner"]._check_seller_info_edit()
        return super().create(vals_list)

    def write(self, vals):
        if "seller_id" in vals:
            self.env["res.partner"]._check_seller_info_edit()
        return super().write(vals)
