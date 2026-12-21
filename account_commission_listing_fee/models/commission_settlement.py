# Copyright 2022 Quartile Limited
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class CommissionSettlement(models.Model):
    _inherit = "commission.settlement"

    event_ids = fields.Many2many(
        "event.event", compute="_compute_event_ids", string="Events", store=True
    )
    number_of_items = fields.Integer(compute="_compute_number_of_items", store=True)

    @api.depends("line_ids", "company_id")
    def _compute_event_ids(self):
        for settlement in self:
            events = settlement.env["event.event"]
            for line in settlement.line_ids:
                events |= line._get_listing_fee_events()
            settlement.event_ids = events

    def _get_listing_fee_products(self):
        """Return the seller's products in its events that no other settlement has."""
        self.ensure_one()
        if not self.event_ids:
            return self.env["product.product"]
        # A sold product may be archived before its settlement is computed.
        return (
            self.env["product.product"]
            .with_context(active_test=False)
            .search(
                [
                    ("seller_id", "=", self.agent_id.id),
                    ("event_ids", "in", self.event_ids.ids),
                    ("company_id", "in", [False, self.company_id.id]),
                    ("settlement_id", "in", [False, self.id]),
                ]
            )
        )

    def _claim_listing_fee_products(self, products):
        """Link the products that are still free to the settlement, and return them."""
        self.ensure_one()
        if not products:
            return products
        products.flush(["settlement_id"])
        # The row lock makes a settlement computed at the same time wait, then
        # fail and retry, instead of charging the same products again.
        self.env.cr.execute(
            """
            SELECT id FROM product_product
            WHERE id IN %s AND (settlement_id IS NULL OR settlement_id = %s)
            FOR UPDATE
            """,
            (tuple(products.ids), self.id),
        )
        claimed = products.browse([row[0] for row in self.env.cr.fetchall()])
        claimed.write({"settlement_id": self.id})
        return claimed

    @api.depends("event_ids", "agent_id", "company_id", "state")
    def _compute_number_of_items(self):
        product_model = self.env["product.product"].with_context(active_test=False)
        for settlement in self:
            if not isinstance(settlement.id, int):
                # Never claim products for a record that is not saved.
                settlement.number_of_items = settlement._origin.number_of_items
                continue
            owned = product_model.search([("settlement_id", "=", settlement.id)])
            if settlement.state == "settled":
                products = settlement._get_listing_fee_products()
                (owned - products).write({"settlement_id": False})
                owned = settlement._claim_listing_fee_products(products)
            settlement.number_of_items = len(owned)

    def _recompute_listing_fee_items(self):
        """Recompute the events and charged products of the settled settlements."""
        settled = self.filtered(lambda settlement: settlement.state == "settled")
        settled._compute_event_ids()
        settled._compute_number_of_items()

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
