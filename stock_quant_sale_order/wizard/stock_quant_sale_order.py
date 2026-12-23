# Copyright 2018-2019 Quartile Limited
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero


class QuantSaleOrderWizard(models.TransientModel):
    _name = "quant.sale.order.wizard"

    partner_id = fields.Many2one("res.partner", string="Customer", required=True)
    team_id = fields.Many2one("crm.team", string="Sales Channel", required=True)

    def _check_quants(self, quant_ids):
        """Raise to warning in
        - selected quants not in same location.
        - selected quants are already create sale order.
        - selected quants company is not one of the selected companies.
        - selected quants are reserved or out of stock.
        """
        source_location = quant_ids[0].location_id
        if any(q.location_id != source_location for q in quant_ids):
            raise UserError(_("Please select quants that are in the same " "Location."))
        if source_location.usage != "internal":
            raise UserError(
                _(
                    "Please select quants that are in the internal "
                    "location to create the sales order."
                )
            )
        order_line_list = self.env["sale.order.line"].search(
            [
                ("state", "not in", ["done", "cancel"]),
                ("product_id", "in", [q.product_id.id for q in quant_ids]),
            ]
        )
        if order_line_list:
            error_msg = ""
            for order_line in order_line_list:
                error_msg += "\n{}: {}".format(
                    order_line.order_id.name,
                    order_line.product_id.display_name,
                )
            raise UserError(
                _(
                    "There is at least one active sales order "
                    "that uses the product of a selected quant: "
                    "%s"
                )
                % error_msg
            )
        if any(q.company_id not in self.env.companies for q in quant_ids):
            raise UserError(
                _(
                    "You cannot create sales order from stock "
                    "quants that belongs to other company."
                )
            )
        unavailable = quant_ids.filtered(
            lambda q: float_compare(
                q.quantity, 0, precision_rounding=q.product_uom_id.rounding
            )
            <= 0
            or not float_is_zero(
                q.reserved_quantity, precision_rounding=q.product_uom_id.rounding
            )
        )
        if unavailable:
            raise UserError(
                _("The following products are reserved or out of stock: %s")
                % ", ".join(unavailable.product_id.mapped("display_name"))
            )

    @api.model
    def default_get(self, fields):
        context = dict(self._context or {})
        active_ids = context.get("active_ids", [])
        active_model = context.get("active_model")
        self._check_quants(self.env[active_model].browse(active_ids))
        return super(QuantSaleOrderWizard, self).default_get(fields)

    def action_create_sale_order(self):
        """This method create a sale order."""
        context = dict(self._context or {})
        active_ids = context.get("active_ids", [])
        stock_quant_obj = self.env["stock.quant"]
        quant_ids = stock_quant_obj.browse(active_ids)
        self._check_quants(quant_ids)
        self = self.with_company(quant_ids.company_id)
        warehouse_id = self.get_warehouse_id(quant_ids[0].location_id)
        sale_order_obj = self.env["sale.order"]
        sale_order_line_obj = self.env["sale.order.line"]
        order_vals = {
            "partner_id": self.partner_id.id,
            "team_id": self.team_id.id,
            "company_id": self.env.company.id,
            "state": "draft",
            "warehouse_id": warehouse_id.id,
        }
        sale_order = sale_order_obj.sudo().create(order_vals)
        sale_order.onchange_partner_id()
        sale_order.team_id = self.team_id.id
        sale_order.user_id = self.env.uid
        for quant in quant_ids:
            line_vals = {
                "product_id": quant.product_id.id,
                "product_uom_qty": quant.quantity,
                "order_id": sale_order.id,
            }
            sale_order_line_obj.sudo().create(line_vals)

        action = self.env.ref("sale.action_quotations")
        action = self.env["ir.actions.act_window"]._for_xml_id("sale.action_quotations")
        action["domain"] = str([("id", "=", sale_order.id)])
        return action

    def get_warehouse_id(self, location_id):
        stock_warehouse_obj = self.env["stock.warehouse"]

        location_list = []
        location = location_id
        while location:
            location_list.append(location.id)
            location = location.location_id

        warehouse_id = stock_warehouse_obj.search(
            [
                ("view_location_id", "in", location_list),
                ("company_id", "=", self.env.company.id),
            ],
            limit=1,
        )
        if not warehouse_id:
            raise UserError(
                _("The stock location does not belong to any " "warehouse.")
            )
        return warehouse_id
