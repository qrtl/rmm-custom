# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models


class ProductProduct(models.Model):
    _inherit = "product.product"

    @api.model
    def _get_archive_blocking_domains(self):
        domains = super()._get_archive_blocking_domains()
        # Kept until the seller's settlement is invoiced and that bill is posted.
        domains["account.invoice.line.agent"] = [
            ("invoice_id.state", "=", "posted"),
            "|",
            "|",
            ("settled", "=", False),
            (
                "settlement_line_ids.settlement_id.state",
                "in",
                ("settled", "except_invoice"),
            ),
            (
                "settlement_line_ids.settlement_id.invoice_line_ids.parent_state",
                "=",
                "draft",
            ),
        ]
        return domains

    @api.model
    def _get_archive_blocking_product_field(self, model):
        if model == "account.invoice.line.agent":
            return "object_id.product_id"
        return super()._get_archive_blocking_product_field(model)
