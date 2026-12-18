# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    @api.model
    def _get_seller_info_fields(self):
        return super()._get_seller_info_fields() + [
            "agent",
            "agent_type",
            "agent_ids",
            "commission_id",
            "settlement",
            "settlement_ids",
        ]
