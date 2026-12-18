# Copyright 2022-2024 Quartile
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models


class ResPartner(models.Model):
    _name = "res.partner"
    _inherit = ["res.partner", "seller.info.guard.mixin"]

    is_seller_partner = fields.Boolean(
        help="If selected, the partner can be set as a seller in products.",
        groups="product_seller.group_seller_viewer",
    )

    @api.model
    def _get_seller_info_fields(self):
        return super()._get_seller_info_fields() + ["is_seller_partner"]

    @api.model
    def _get_seller_info_owner_path(self):
        return "commercial_partner_id"

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get("is_seller_partner") for vals in vals_list):
            self._check_seller_info_edit()
        return super().create(vals_list)

    def write(self, vals):
        if "is_seller_partner" in vals:
            self._check_seller_info_edit()
        return super().write(vals)
