# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models


class SaleOrder(models.Model):
    _name = "sale.order"
    _inherit = ["sale.order", "seller.info.guard.mixin"]

    @api.model
    def _get_seller_info_fields(self):
        return super()._get_seller_info_fields() + ["partner_agent_ids"]


class SaleOrderLineAgent(models.Model):
    _name = "sale.order.line.agent"
    _inherit = ["sale.order.line.agent", "seller.info.guard.mixin"]

    @api.model
    def _get_seller_info_fields(self):
        return super()._get_seller_info_fields() + ["agent_id"]
