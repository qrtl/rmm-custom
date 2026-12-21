# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models


class AccountMove(models.Model):
    _name = "account.move"
    _inherit = ["account.move", "seller.info.guard.mixin"]

    @api.model
    def _get_seller_info_fields(self):
        return super()._get_seller_info_fields() + ["partner_agent_ids"]


class AccountInvoiceLineAgent(models.Model):
    _name = "account.invoice.line.agent"
    _inherit = ["account.invoice.line.agent", "seller.info.guard.mixin"]

    @api.model
    def _get_seller_info_fields(self):
        return super()._get_seller_info_fields() + ["agent_id"]


class AccountMoveLine(models.Model):
    _name = "account.move.line"
    _inherit = ["account.move.line", "seller.info.guard.mixin"]

    @api.model
    def _get_seller_info_fields(self):
        return super()._get_seller_info_fields() + ["agent_ids", "commission_status"]

    @api.model
    def _get_seller_info_owner_path(self):
        return "agent_ids.agent_id"
