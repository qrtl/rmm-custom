# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models


class CommissionSettlement(models.Model):
    _name = "commission.settlement"
    _inherit = ["commission.settlement", "seller.info.guard.mixin"]

    @api.model
    def _get_seller_info_fields(self):
        return super()._get_seller_info_fields() + ["agent_id"]


class CommissionSettlementLine(models.Model):
    _name = "commission.settlement.line"
    _inherit = ["commission.settlement.line", "seller.info.guard.mixin"]

    @api.model
    def _get_seller_info_fields(self):
        return super()._get_seller_info_fields() + ["agent_id"]
