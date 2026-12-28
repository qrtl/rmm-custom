# Copyright 2022 Quartile Limited
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl).

from odoo import api, models


class ProductProduct(models.Model):
    _inherit = "product.product"

    @api.model
    def _get_sold_product_ids(self):
        # The query reads the database: write pending changes first.
        self.flush()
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
                AND NOT EXISTS (
                    SELECT 1
                    FROM sale_order_line open_sol
                    WHERE open_sol.product_id = pp.id
                    AND (
                        open_sol.state in ('draft', 'sent')
                        OR open_sol.invoice_status = 'to invoice'
                    )
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM stock_quant sq
                    JOIN stock_location sl ON sq.location_id = sl.id
                    WHERE sq.product_id = pp.id
                    AND sl.usage in ('internal', 'transit')
                    AND (sq.quantity != 0 OR sq.reserved_quantity != 0)
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM stock_move sm
                    WHERE sm.product_id = pp.id
                    AND sm.state not in ('done', 'cancel')
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM purchase_order_line pol
                    WHERE pol.product_id = pp.id
                    AND pol.state in ('draft', 'sent', 'to approve')
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM account_move_line aml
                    WHERE aml.product_id = pp.id
                    AND aml.parent_state = 'draft'
                )
            GROUP BY
                sol.product_id
        """
        )
        return [r[0] for r in self.env.cr.fetchall()]

    @api.model
    def _process_product_archive(self):
        self.browse(self._get_sold_product_ids()).product_tmpl_id.write(
            {"active": False}
        )
