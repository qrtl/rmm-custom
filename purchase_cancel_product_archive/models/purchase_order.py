# Copyright 2024 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import logging

from psycopg2.errors import LockNotAvailable, SerializationFailure

from odoo import api, fields, models
from odoo.tools import mute_logger

_logger = logging.getLogger(__name__)


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    cancel_archived_product_ids = fields.Many2many(
        "product.product",
        "purchase_order_cancel_archived_product_rel",
        "order_id",
        "product_id",
        string="Products Archived by Cancellation",
        context={"active_test": False},
        copy=False,
        readonly=True,
    )
    product_archive_pending = fields.Selection(
        [("archive", "Archive"), ("restore", "Restore")],
        string="Pending Product Archiving",
        copy=False,
        readonly=True,
    )

    @api.model
    def _get_archive_blocking_domains(self):
        return {
            "stock.quant": [
                ("location_id.usage", "in", ("internal", "transit")),
                "|",
                ("quantity", "!=", 0),
                ("reserved_quantity", "!=", 0),
            ],
            "stock.move": [("state", "not in", ("done", "cancel"))],
            "stock.warehouse.orderpoint": [
                ("active", "=", True),
                "|",
                ("product_min_qty", ">", 0),
                ("product_max_qty", ">", 0),
            ],
            "purchase.order.line": [("state", "in", ("draft", "sent", "to approve"))],
            "sale.order.line": [("state", "in", ("draft", "sent"))],
            "account.move.line": [("parent_state", "=", "draft")],
        }

    @api.model
    def _get_archive_blocked_product_ids(self, products):
        """Return the ids of the products that something in any company still uses."""
        blocked = set()
        for model, domain in self._get_archive_blocking_domains().items():
            records = (
                self.env[model]
                .sudo()
                .with_context(active_test=False)
                .search([("product_id", "in", products.ids)] + domain)
            )
            blocked.update(records.product_id.ids)
        return blocked

    def _lock_archive_products(self):
        # NOWAIT so that a product in use elsewhere is left to the cron instead of
        # waited for.
        templates = (
            self.order_line.product_id | self.cancel_archived_product_ids
        ).product_tmpl_id
        if not templates:
            return
        self.env.cr.execute(
            "SELECT id FROM product_template WHERE id IN %s FOR UPDATE NOWAIT",
            (tuple(templates.ids),),
        )
        self.env.cr.execute(
            "SELECT id FROM product_product WHERE product_tmpl_id IN %s "
            "FOR UPDATE NOWAIT",
            (tuple(templates.ids),),
        )

    def _archive_cancelled_products(self):
        self.ensure_one()
        # Archiving a template archives all its variants, so check them all.
        templates = self.order_line.product_id.product_tmpl_id.filtered("active")
        variants = templates.with_context(active_test=False).product_variant_ids
        blocked = self._get_archive_blocked_product_ids(variants)
        free = templates.filtered(
            lambda t: not blocked.intersection(
                t.with_context(active_test=False).product_variant_ids.ids
            )
        )
        archived = free.with_context(active_test=False).product_variant_ids.filtered(
            "active"
        )
        free.write({"active": False})
        self.cancel_archived_product_ids |= archived

    def _restore_cancelled_products(self):
        self.ensure_one()
        lines_products = self.order_line.product_id
        products = self.cancel_archived_product_ids
        # Another order's later cancellation archived a product this order had kept
        # in use: this order uses it again.
        others = self.search(
            [
                ("id", "!=", self.id),
                ("cancel_archived_product_ids", "in", lines_products.ids),
            ]
        )
        for other in others:
            taken = other.cancel_archived_product_ids & lines_products
            other.cancel_archived_product_ids -= taken
            products |= taken
        products = products.filtered(lambda p: not p.active)
        # Variants first: an unarchived template with no active variant
        # recreates all its variants, those archived by hand included.
        products.write({"active": True})
        products.product_tmpl_id.filtered(lambda t: not t.active).write(
            {"active": True}
        )
        self.cancel_archived_product_ids = False

    def _apply_product_archive(self, action=None):
        """Archive or restore the orders' products as the action, or the pending one, says."""
        for order in self.sudo().with_context(active_test=False):
            order_action = action or order.product_archive_pending
            try:
                with mute_logger("odoo.sql_db"), self.env.cr.savepoint():
                    order._lock_archive_products()
                    if order_action == "archive" and order.state == "cancel":
                        order._archive_cancelled_products()
                    elif order_action == "restore":
                        order._restore_cancelled_products()
                    order.product_archive_pending = False
            except (LockNotAvailable, SerializationFailure):
                self.env["product.template"].invalidate_cache()
                self.env["product.product"].invalidate_cache()
                order.invalidate_cache(ids=order.ids)
                order.product_archive_pending = order_action
                _logger.info(
                    "Products of purchase order %s are in use; their archiving or "
                    "restoration is left to the next run.",
                    order.id,
                )

    def button_cancel(self):
        res = super().button_cancel()
        self._apply_product_archive("archive")
        return res

    def button_draft(self):
        res = super().button_draft()
        self._apply_product_archive("restore")
        return res

    @api.model
    def _cron_apply_pending_product_archive(self):
        orders = self.search([("product_archive_pending", "!=", False)])
        orders._apply_product_archive()
