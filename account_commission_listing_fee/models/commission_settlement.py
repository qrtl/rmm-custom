# Copyright 2022 Quartile Limited
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class CommissionSettlement(models.Model):
    _inherit = "commission.settlement"

    event_ids = fields.Many2many(
        "event.event", compute="_compute_event_ids", string="Events", store=True
    )
    number_of_items = fields.Integer(compute="_compute_number_of_items", store=True)

    @api.depends("line_ids")
    def _compute_event_ids(self):
        for settlement in self:
            events = settlement.line_ids.product_id.event_ids
            settlement.event_ids = events

    def _get_listing_fee_products(self):
        """Return the products of the lines to charge: listed in an event, sold and
        not charged by another settlement.
        """
        self.ensure_one()
        # The amount alone does not tell the return of a product sold for nothing.
        lines = self.line_ids.filtered(
            lambda x: x.settled_amount >= 0
            and x.invoice_line_id.move_id.move_type != "out_refund"
        )
        products = lines.product_id.filtered(
            lambda x: not x.settlement_id or x.settlement_id == self
        )
        # Reading event_ids would miss archived events, and those of a company that
        # is not selected when the user's own read is still in cache.
        return products.with_context(active_test=False).search(
            [("id", "in", products.ids), ("event_ids", "!=", False)]
        )

    @api.depends("line_ids.product_id", "line_ids.settled_amount", "state")
    def _compute_number_of_items(self):
        product_model = self.env["product.product"].with_context(active_test=False)
        for settlement in self:
            # Keep what was billed, and never claim products from an unsaved form.
            if settlement.state != "settled" or not isinstance(settlement.id, int):
                settlement.number_of_items = settlement._origin.number_of_items
                continue
            products = settlement._get_listing_fee_products()
            claimed = product_model.search([("settlement_id", "=", settlement.id)])
            (claimed - products).write({"settlement_id": False})
            products.write({"settlement_id": settlement.id})
            settlement.number_of_items = len(products)

    def _prepare_listing_fee_product(self):
        return {
            "product_id": self.agent_id.listing_fee_product_id.id,
            "quantity": sum(settlement.number_of_items for settlement in self),
            "price_unit": self.agent_id.listing_fee_product_id.list_price * -1,
            "tax_ids": [
                (6, 0, self.agent_id.listing_fee_product_id.supplier_taxes_id.ids)
            ],
        }

    def _prepare_invoice(self, journal, product, date=False):
        res = super()._prepare_invoice(journal, product, date)
        if res["invoice_line_ids"]:
            commission = self.agent_id.commission_id
            if commission.calculate_listing_fee:
                res["invoice_line_ids"].append(
                    (0, 0, self._prepare_listing_fee_product())
                )
            # Clear line_ids because invoice_line_ids will be cleared if line_ids
            # is available in _move_autocomplete_invoice_lines_create() that is
            # called in create method.
            if "line_ids" in res:
                res.pop("line_ids", None)
        return res

    def action_cancel(self):
        products = (
            self.env["product.product"]
            .with_context(active_test=False)
            .search([("settlement_id", "in", self.ids)])
        )
        products.write({"settlement_id": False})
        return super().action_cancel()
