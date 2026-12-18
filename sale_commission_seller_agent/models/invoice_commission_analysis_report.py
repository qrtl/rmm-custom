# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models


class InvoiceCommissionAnalysisReport(models.Model):
    _name = "invoice.commission.analysis.report"
    _inherit = ["invoice.commission.analysis.report", "seller.info.guard.mixin"]

    @api.model
    def _get_seller_info_fields(self):
        return super()._get_seller_info_fields() + ["agent_id"]
