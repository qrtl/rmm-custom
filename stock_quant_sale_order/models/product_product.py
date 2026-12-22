# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from collections import defaultdict

from psycopg2.errors import LockNotAvailable

from odoo import _, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, mute_logger


class ProductProduct(models.Model):
    _inherit = "product.product"

    def _lock_for_sale(self):
        """Make other sales of these products wait for this transaction."""
        try:
            with mute_logger("odoo.sql_db"), self.env.cr.savepoint():
                self.env.cr.execute(
                    "SELECT id FROM product_product WHERE id IN %s "
                    "FOR NO KEY UPDATE NOWAIT",
                    (tuple(self.ids),),
                )
                # Locking alone does not make a sale that started earlier see this
                # one once it commits; an update makes that sale fail and retry.
                # Neither touches the key, so rows referencing the product can
                # still be inserted meanwhile.
                self.env.cr.execute(
                    "UPDATE product_product SET write_date = write_date WHERE id IN %s",
                    (tuple(self.ids),),
                )
        except LockNotAvailable as exc:
            raise UserError(
                _(
                    "Another operation is selling these products. "
                    "Please try again in a moment."
                )
            ) from exc

    def _get_on_hand_qty_all_companies(self):
        quants = (
            self.env["stock.quant"]
            .sudo()
            .search(
                [
                    ("product_id", "in", self.ids),
                    ("location_id.usage", "=", "internal"),
                ]
            )
        )
        qty = defaultdict(float)
        for quant in quants:
            qty[quant.product_id.id] += quant.quantity
        return qty

    def _get_sellable_qty(self, company):
        """Return the free stock of the company, less what open sales still need."""
        partner = company.partner_id.commercial_partner_id
        quants = (
            self.env["stock.quant"]
            .sudo()
            .search(
                [
                    ("product_id", "in", self.ids),
                    ("company_id", "=", company.id),
                    ("location_id.usage", "=", "internal"),
                    "|",
                    ("owner_id", "=", False),
                    ("owner_id.commercial_partner_id", "=", partner.id),
                ]
            )
        )
        qty = defaultdict(float)
        for quant in quants:
            qty[quant.product_id.id] += quant.quantity - quant.reserved_quantity
        # Quotations reserve nothing.
        lines = (
            self.env["sale.order.line"]
            .sudo()
            .search(
                [
                    ("product_id", "in", self.ids),
                    ("company_id", "=", company.id),
                    ("state", "in", ("draft", "sent")),
                ]
            )
        )
        for line in lines:
            qty[line.product_id.id] -= line.product_uom._compute_quantity(
                line.product_uom_qty, line.product_id.uom_id
            )
        moves = (
            self.env["stock.move"]
            .sudo()
            .search(
                [
                    ("product_id", "in", self.ids),
                    ("company_id", "=", company.id),
                    ("sale_line_id", "!=", False),
                    ("state", "not in", ("draft", "done", "cancel")),
                ]
            )
        )
        for move in moves:
            reserved = sum(move.move_line_ids.mapped("product_qty"))
            qty[move.product_id.id] -= max(move.product_qty - reserved, 0.0)
        return qty

    def _check_sale_availability(self, quantities, company):
        """Lock the products and refuse quantities ({product id: qty}) that the
        company cannot sell.

        A product with at most one unit on hand in all companies is a single item:
        it can be sold once, by one open sale line in any company.
        """
        products = self.browse(list(quantities))
        products._lock_for_sale()
        on_hand = products._get_on_hand_qty_all_companies()
        sellable = products._get_sellable_qty(company)
        singles = products.filtered(lambda p: on_hand[p.id] <= 1)
        open_lines = (
            self.env["sale.order.line"]
            .sudo()
            .search(
                [
                    ("product_id", "in", singles.ids),
                    ("state", "in", ("draft", "sent", "sale", "done")),
                ]
            )
            # A confirmed line, locked (done) or not, holds the item until it is
            # delivered. The delivered quantity cannot tell: a return may set it
            # back to zero.
            .filtered(
                lambda line: line.state not in ("sale", "done")
                or any(
                    move.state != "done"
                    for move in line._get_outgoing_incoming_moves()[0]
                )
            )
        )
        errors = [
            _("%(product)s is already on %(order)s.")
            % {"product": line.product_id.display_name, "order": line.order_id.name}
            for line in open_lines
        ]
        for product in products:
            rounding = product.uom_id.rounding
            qty = quantities[product.id]
            if (
                product in singles
                and float_compare(qty, 1, precision_rounding=rounding) > 0
            ):
                errors.append(
                    _("%s is a single item and can only be sold once.")
                    % product.display_name
                )
            elif (
                float_compare(qty, sellable[product.id], precision_rounding=rounding)
                > 0
            ):
                errors.append(
                    _("%(product)s: %(qty)s requested, %(sellable)s can be sold.")
                    % {
                        "product": product.display_name,
                        "qty": qty,
                        "sellable": max(sellable[product.id], 0.0),
                    }
                )
        if errors:
            raise UserError("\n".join(errors))
