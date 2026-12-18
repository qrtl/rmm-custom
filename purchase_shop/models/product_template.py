# Copyright 2018 Quartile Limited
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from collections import defaultdict

from odoo import api, fields, models

# Product field: purchase order field it is taken from.
PURCHASE_INFO_FIELDS = {
    "shop_id": "shop_id",
    "purchased_by_id": "purchased_by_id",
    "evaluated_by_id": "employee_id",
}


class ProductTemplate(models.Model):
    _inherit = "product.template"

    shop_id = fields.Many2one(
        "stock.warehouse",
        string="Shop Purchased",
        compute="_compute_purchase_info",
        search="_search_shop_id",
    )
    evaluated_by_id = fields.Many2one(
        "hr.employee",
        compute="_compute_purchase_info",
        search="_search_evaluated_by_id",
    )
    purchased_by_id = fields.Many2one(
        "hr.employee",
        compute="_compute_purchase_info",
        search="_search_purchased_by_id",
    )

    @api.model
    def _get_purchase_info_line_domain(self):
        return [
            ("order_id.state", "in", ("purchase", "done")),
            ("order_id.company_id", "=", self.env.company.id),
        ]

    @api.depends_context("company")
    def _compute_purchase_info(self):
        lines = (
            self.env["purchase.order.line"]
            .sudo()
            .with_context(active_test=False)
            .search(
                [("product_id.product_tmpl_id", "in", self.ids)]
                + self._get_purchase_info_line_domain()
            )
        )
        orders_by_template = defaultdict(lambda: self.env["purchase.order"])
        for line in lines:
            orders_by_template[line.product_id.product_tmpl_id.id] |= line.order_id
        for template in self:
            orders = orders_by_template[template.id]
            for fname, order_fname in PURCHASE_INFO_FIELDS.items():
                values = orders.mapped(order_fname)
                # Several orders that disagree identify no one.
                template[fname] = values if len(values) == 1 else False

    def _search_purchase_info(self, fname, operator, value):
        lines = (
            self.env["purchase.order.line"]
            .sudo()
            .with_context(active_test=False)
            .search(
                [("order_id." + PURCHASE_INFO_FIELDS[fname], operator, value)]
                + self._get_purchase_info_line_domain()
            )
        )
        return [("id", "in", lines.product_id.product_tmpl_id.ids)]

    def _search_shop_id(self, operator, value):
        return self._search_purchase_info("shop_id", operator, value)

    def _search_evaluated_by_id(self, operator, value):
        return self._search_purchase_info("evaluated_by_id", operator, value)

    def _search_purchased_by_id(self, operator, value):
        return self._search_purchase_info("purchased_by_id", operator, value)
