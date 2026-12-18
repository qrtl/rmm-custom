# Copyright 2018-2019 Quartile Limited
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class QuantSaleOrderWizard(models.TransientModel):
    _name = "quant.sale.order.wizard"

    partner_id = fields.Many2one("res.partner", string="Customer", required=True)
    team_id = fields.Many2one("crm.team", string="Sales Channel", required=True)

    @api.model
    def _check_quants(self, quants):
        """Refuse quants that cannot be sold as a new quotation of the current
        company. Run again when the quotation is created, as stock may change."""
        company = self.env.company
        partner = company.partner_id.commercial_partner_id
        source_location = quants[:1].location_id
        if any(q.location_id != source_location for q in quants):
            raise UserError(_("Please select quants that are in the same " "Location."))
        if source_location.usage != "internal":
            raise UserError(
                _(
                    "Please select quants that are in the internal "
                    "location to create the sales order."
                )
            )
        if any(q.company_id != company for q in quants):
            raise UserError(
                _(
                    "You cannot create sales order from stock "
                    "quants that belongs to other company."
                )
            )
        if any(
            q.owner_id and q.owner_id.commercial_partner_id != partner for q in quants
        ):
            raise UserError(
                _("You cannot sell stock owned by a partner other than the company.")
            )
        quantities = defaultdict(float)
        for quant in quants:
            quantities[quant.product_id.id] += quant.quantity
        self.env["product.product"]._check_sale_availability(quantities, company)

    @api.model
    def default_get(self, fields):
        context = dict(self._context or {})
        quants = self.env[context.get("active_model")].browse(
            context.get("active_ids", [])
        )
        self._check_quants(quants)
        return super(QuantSaleOrderWizard, self).default_get(fields)

    def action_create_sale_order(self):
        """This method create a sale order."""
        context = dict(self._context or {})
        active_ids = context.get("active_ids", [])
        stock_quant_obj = self.env["stock.quant"]
        quant_ids = stock_quant_obj.browse(active_ids)
        self._check_quants(quant_ids)
        if self.team_id.company_id and self.team_id.company_id != self.env.company:
            raise UserError(_("Select a sales channel of the current company."))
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
