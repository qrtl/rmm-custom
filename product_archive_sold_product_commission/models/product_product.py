# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models


class ProductProduct(models.Model):
    _inherit = "product.product"

    @api.model
    def _get_archive_blocking_domains(self):
        domains = super()._get_archive_blocking_domains()
        domains["account.invoice.line.agent"] = [
            ("settled", "=", False),
            ("invoice_id.state", "=", "posted"),
        ]
        return domains

    @api.model
    def _get_archive_blocking_product_field(self, model):
        if model == "account.invoice.line.agent":
            return "object_id.product_id"
        return super()._get_archive_blocking_product_field(model)
