# Copyright 2017-2018 Quartile Limited
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    employee_id = fields.Many2one("hr.employee", "Received By")
    shop_id = fields.Many2one("stock.warehouse", "Shop")
    purchased_by_id = fields.Many2one("hr.employee", "Buyer")

    @api.onchange("purchased_by_id")
    def onchange_purchased_by_id(self):
        if (not self.shop_id and self.purchased_by_id) or (
            self.shop_id
            and self.purchased_by_id
            and self.purchased_by_id.shop_id != self.shop_id
        ):
            self.shop_id = self.purchased_by_id.shop_id

    @api.onchange("shop_id")
    def onchange_shop_id(self):
        ids = []
        if self.shop_id:
            # Update domain filter on delivery staff
            staffs = self.env["hr.employee"].search([("shop_id", "=", self.shop_id.id)])
            ids.append(("id", "in", staffs.ids))
            # Clear the delivery staff value
            if (
                self.purchased_by_id
                and self.purchased_by_id.shop_id
                and self.purchased_by_id.shop_id != self.shop_id
            ):
                self.purchased_by_id = False
            # Update picking_type_id
            picking_type = self.env["stock.picking.type"].search(
                [
                    ("code", "=", "incoming"),
                    ("warehouse_id", "=", self.shop_id.id),
                    ("company_id", "=", self.company_id.id),
                ],
                limit=1,
            )
            if picking_type:
                self.picking_type_id = picking_type
        return {"domain": {"purchased_by_id": ids}}

    @api.constrains("shop_id", "picking_type_id", "company_id")
    def _check_shop_picking_type(self):
        for order in self.filtered("shop_id"):
            if (
                order.shop_id.company_id != order.company_id
                or order.picking_type_id.warehouse_id != order.shop_id
            ):
                raise ValidationError(
                    _(
                        "The shop of purchase order %(order)s must belong to its "
                        "company, and the order must be received in the shop.",
                        order=order.name,
                    )
                )

    def write(self, vals):
        res = super().write(vals)
        if (
            "order_line" in vals
            or "shop_id" in vals
            or "purchased_by_id" in vals
            or "evaluated_by_id" in vals
        ):
            for order in self:
                products = order.order_line.mapped("product_id")
                values = {
                    "purchased_by_id": order.purchased_by_id.id,
                    "evaluated_by_id": order.employee_id.id,
                }
                # Old orders may have a shop of another company, which products refuse
                # and the user may not be allowed to read.
                shop = order.shop_id.sudo()
                if not shop or shop.company_id == order.company_id:
                    values["shop_id"] = shop.id
                products.with_company(order.company_id).write(values)
        return res
