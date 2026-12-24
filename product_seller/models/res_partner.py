# Copyright 2022-2024 Quartile
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class ResPartner(models.Model):
    _inherit = "res.partner"

    is_seller_partner = fields.Boolean(
        help="If selected, the partner can be set as a seller in products.",
        groups="product_seller.group_seller_viewer",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get("is_seller_partner") for vals in vals_list):
            self._check_seller_info_edit()
        return super().create(vals_list)

    def write(self, vals):
        if "is_seller_partner" in vals:
            self._check_seller_info_edit()
        return super().write(vals)

    @api.model
    def _check_seller_info_edit(self):
        if not (
            self.env.su or self.env.user.has_group("product_seller.group_seller_editor")
        ):
            raise AccessError(_("Only seller information editors can change it."))
