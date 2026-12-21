# Copyright 2022 Quartile Limited
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl).

import logging

from psycopg2.errors import LockNotAvailable, SerializationFailure

from odoo import api, models
from odoo.tools import mute_logger

_logger = logging.getLogger(__name__)


class ProductProduct(models.Model):
    _inherit = "product.product"

    @api.model
    def _get_sold_product_ids(self):
        # The query reads the database: write pending changes first.
        self.env["sale.order.line"].flush(["product_id", "state", "qty_delivered"])
        self.flush(["active", "product_tmpl_id"])
        self.env["product.template"].flush(["type"])
        self.env.cr.execute(
            """
            SELECT
                sol.product_id
            FROM
                sale_order_line sol
            JOIN
                product_product pp ON sol.product_id = pp.id
            JOIN
                product_template pt ON pp.product_tmpl_id = pt.id
            WHERE
                sol.state in ('sale', 'done')
                AND sol.qty_delivered > 0
                AND pp.active = True
                AND pt.type in ('product','consu')
            GROUP BY
                sol.product_id
        """
        )
        return [r[0] for r in self.env.cr.fetchall()]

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
    def _get_archive_blocking_product_field(self, model):
        """Return the path from a blocking model's records to their product."""
        return "product_id"

    def _get_archive_blocked_product_ids(self):
        """Return the ids of the products that something in any company still uses."""
        blocked = set()
        for model, domain in self._get_archive_blocking_domains().items():
            field = self._get_archive_blocking_product_field(model)
            records = (
                self.env[model]
                .sudo()
                .with_context(active_test=False)
                .search([(field, "in", self.ids)] + domain)
            )
            blocked.update(records.mapped(field).ids)
        return blocked

    def _lock_for_archive(self):
        # NOWAIT so that a product in use elsewhere is skipped instead of waited for.
        templates = self.product_tmpl_id
        self.env.cr.execute(
            "SELECT id FROM product_template WHERE id IN %s FOR UPDATE NOWAIT",
            (tuple(templates.ids),),
        )
        self.env.cr.execute(
            "SELECT id FROM product_product WHERE product_tmpl_id IN %s "
            "FOR UPDATE NOWAIT",
            (tuple(templates.ids),),
        )

    def _archive_sold_product(self):
        self.ensure_one()
        try:
            with mute_logger("odoo.sql_db"), self.env.cr.savepoint():
                self._lock_for_archive()
                self.orderpoint_ids.write({"active": False})
                self.product_tmpl_id.write({"active": False})
        except (LockNotAvailable, SerializationFailure):
            self.invalidate_cache(ids=self.ids)
            self.product_tmpl_id.invalidate_cache(ids=self.product_tmpl_id.ids)
            _logger.info(
                "Product %s is in use; its archiving is left to the next run.", self.id
            )

    @api.model
    def _process_product_archive(self):
        products = self.browse(self._get_sold_product_ids())
        # Archiving a template archives all its variants, so check them all.
        templates = products.product_tmpl_id.with_context(active_test=False)
        blocked = templates.product_variant_ids._get_archive_blocked_product_ids()
        for product in products:
            variant_ids = templates.browse(
                product.product_tmpl_id.id
            ).product_variant_ids.ids
            if not blocked.intersection(variant_ids):
                product._archive_sold_product()
