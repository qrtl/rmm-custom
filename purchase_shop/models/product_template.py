# Copyright 2018 Quartile Limited
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.osv import expression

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
        groups="purchase.group_purchase_user",
    )
    evaluated_by_id = fields.Many2one(
        "hr.employee",
        compute="_compute_purchase_info",
        search="_search_evaluated_by_id",
        groups="purchase.group_purchase_user",
    )
    purchased_by_id = fields.Many2one(
        "hr.employee",
        compute="_compute_purchase_info",
        search="_search_purchased_by_id",
        groups="purchase.group_purchase_user",
    )

    @api.model
    def _get_purchase_info_line_domain(self):
        return [
            ("order_id.state", "in", ("purchase", "done")),
            ("order_id.company_id", "=", self.env.company.id),
        ]

    def _get_purchase_info_lines(self, domain):
        return (
            self.env["purchase.order.line"]
            .sudo()
            .with_context(active_test=False)
            .search(domain + self._get_purchase_info_line_domain())
        )

    def _can_read_purchase_info(self):
        return self.env.su or self.user_has_groups("purchase.group_purchase_user")

    @api.depends_context("company", "uid")
    def _compute_purchase_info(self):
        # Field groups do not stop computing the value, as an export does.
        if not self._can_read_purchase_info():
            self.update(dict.fromkeys(PURCHASE_INFO_FIELDS, False))
            return
        lines = self._get_purchase_info_lines(
            [("product_id.product_tmpl_id", "in", self.ids)]
        )
        orders_by_template = defaultdict(lambda: self.env["purchase.order"])
        for line in lines:
            orders_by_template[line.product_id.product_tmpl_id.id] |= line.order_id
        for template in self:
            orders = orders_by_template[template.id]
            for fname, order_fname in PURCHASE_INFO_FIELDS.items():
                # Old orders may carry a shop or employee of another company.
                # sudo: purchase users without HR rights may not read employees.
                values = orders.mapped(order_fname).filtered(
                    lambda value: value.sudo().company_id == self.env.company
                )
                # Several orders that disagree identify no one.
                template[fname] = values if len(values) == 1 else False

    def _get_own_company_value_domain(self, order_fname):
        return [("order_id.%s.company_id" % order_fname, "=", self.env.company.id)]

    def _get_purchase_info_template_ids(self, fname, operator, value):
        order_fname = PURCHASE_INFO_FIELDS[fname]
        lines = self._get_purchase_info_lines(
            [("order_id." + order_fname, operator, value)]
            + self._get_own_company_value_domain(order_fname)
        )
        return set(lines.product_id.product_tmpl_id.ids)

    def _get_identified_template_ids(self, fname):
        """Return the ids of the templates that show a value for the field."""
        order_fname = PURCHASE_INFO_FIELDS[fname]
        lines = self._get_purchase_info_lines(
            self._get_own_company_value_domain(order_fname)
        )
        values = defaultdict(set)
        for line in lines:
            values[line.product_id.product_tmpl_id.id].add(
                line.order_id[order_fname].id
            )
        return {tmpl_id for tmpl_id, ids in values.items() if len(ids) == 1}

    def _search_purchase_info(self, fname, operator, value):
        # Field groups do not stop a search domain.
        if not self._can_read_purchase_info():
            raise AccessError(
                _("Only purchase users can search by the purchase information.")
            )
        # Empty and negative conditions follow the shown value, which is empty when
        # there is no order or the orders disagree.
        if operator in ("=", "!=") and not value:
            identified = self._get_identified_template_ids(fname)
            return [("id", "not in" if operator == "=" else "in", list(identified))]
        if operator in expression.NEGATIVE_TERM_OPERATORS:
            matching = self._get_purchase_info_template_ids(
                fname, expression.TERM_OPERATORS_NEGATION[operator], value
            )
            identified = self._get_identified_template_ids(fname)
            return [("id", "not in", list(matching & identified))]
        matching = self._get_purchase_info_template_ids(fname, operator, value)
        return [("id", "in", list(matching))]

    def _search_shop_id(self, operator, value):
        return self._search_purchase_info("shop_id", operator, value)

    def _search_evaluated_by_id(self, operator, value):
        return self._search_purchase_info("evaluated_by_id", operator, value)

    def _search_purchased_by_id(self, operator, value):
        return self._search_purchase_info("purchased_by_id", operator, value)
