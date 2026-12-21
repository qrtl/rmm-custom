# Copyright 2022 Quartile Limited
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class SettlementLine(models.Model):
    _inherit = "commission.settlement.line"

    product_id = fields.Many2one(
        comodel_name="product.product",
        related="invoice_line_id.product_id",
        store=True,
    )
    case_number = fields.Char(
        related="product_id.case_number",
    )

    def _get_listing_fee_events(self):
        """Return the events of the line's product that its settlement covers."""
        self.ensure_one()
        company = self.settlement_id.company_id
        events = self.product_id.event_ids.filtered(
            lambda event: not event.company_id or event.company_id == company
        )
        # A relisted product keeps the events it went unsold in.
        sold_events = self.invoice_line_id.sale_line_ids.source_event_id
        return events & sold_events if sold_events else events
