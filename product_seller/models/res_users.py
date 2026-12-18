# Copyright 2026 Quartile (https://www.quartile.co)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, models


class ResUsers(models.Model):
    _name = "res.users"
    _inherit = ["res.users", "seller.info.guard.mixin"]

    # partner_id is auto_join: a domain on an inherited partner field skips the
    # partner's _search().
    @api.model
    def _get_seller_info_fields(self):
        return self.env["res.partner"]._get_seller_info_fields()

    @api.model
    def _get_seller_info_owner_path(self):
        return "commercial_partner_id"
