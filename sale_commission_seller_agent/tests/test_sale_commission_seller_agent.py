# Copyright 2023 Quartile Limited
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import AccessError
from odoo.tests import Form
from odoo.tests.common import TransactionCase, new_test_user


class TestSaleCommissionSellerAgent(TransactionCase):
    def setUp(self):
        super(TestSaleCommissionSellerAgent, self).setUp()
        self.sale_order_model = self.env["sale.order"]
        self.partner = self.env.ref("base.res_partner_2")
        self.agent = self.env.ref("commission.res_partner_pritesh_sale_agent")
        self.agent.write({"is_seller_partner": True})
        self.seller_product = self.env["product.product"].create(
            {
                "name": "Test seller product",
                "list_price": 5,
                "seller_id": self.agent.id,
            }
        )

    def _create_sale_order(self, user=None):
        order_form = Form(self.sale_order_model.with_user(user or self.env.user))
        order_form.partner_id = self.partner
        with order_form.order_line.new() as line_form:
            line_form.product_id = self.seller_product
        order = order_form.save()
        return order

    def test_sale_commission_seller_agent(self):
        order = self._create_sale_order()
        agent = order.order_line.mapped("agent_ids.agent_id")
        self.assertEqual(self.agent, agent)

    def test_agent_hidden_from_non_viewer_salesperson(self):
        """Sales and invoicing still carry the seller as agent for a salesperson who
        may not see it."""
        user = new_test_user(
            self.env,
            "salesperson",
            groups="sales_team.group_sale_manager,account.group_account_invoice",
        )
        order = self._create_sale_order(user)
        order.action_confirm()
        invoice = order._create_invoices()
        self.assertEqual(invoice.invoice_line_ids.agent_ids.agent_id, self.agent)
        self.assertFalse(order.order_line.agent_ids.read(["agent_id"])[0]["agent_id"])
        with self.assertRaises(AccessError):
            self.env["account.invoice.line.agent"].with_user(user).search(
                [("agent_id", "=", self.agent.id)]
            )
        with self.assertRaises(AccessError):
            self.env["res.partner"].with_user(user).search([("agent", "=", True)])

    def _open_form(self, record, view_xmlid):
        """Read what the web client reads to open the form, hidden fields included."""
        record = record.with_user(record.env.user)
        fields_info = record.fields_view_get(
            view_id=self.env.ref(view_xmlid).id, view_type="form"
        )["fields"]
        values = record.read(list(fields_info))[0]
        for fname, info in fields_info.items():
            for subview in info.get("views", {}).values():
                record[fname].read(list(subview["fields"]))
        return values

    def test_non_viewer_opens_forms_without_seller(self):
        """Forms keep fields hidden by view groups and read them: blank, no error."""
        user = new_test_user(
            self.env,
            "accountant",
            groups="sales_team.group_sale_manager,account.group_account_invoice",
        )
        order = self._create_sale_order(user)
        order.action_confirm()
        invoice = order._create_invoices()
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.agent.id,
                "invoice_line_ids": [(0, 0, {"name": "Fee", "price_unit": 10})],
            }
        )
        self.assertFalse(
            self._open_form(self.agent.with_user(user), "base.view_partner_form")[
                "agent_ids"
            ]
        )
        self.assertFalse(self.agent.with_user(user).read(["agent"])[0]["agent"])
        line = invoice.invoice_line_ids.with_user(user)
        values = self._open_form(line, "account.view_move_line_form")
        self.assertFalse(values["agent_ids"])
        self.assertFalse(line.read(["commission_status"])[0]["commission_status"])
        self.assertFalse(
            line.agent_ids.read(["agent_id"])[0]["agent_id"],
        )
        self._open_form(invoice.with_user(user), "account.view_move_form")
        self._open_form(bill.with_user(user), "account.view_move_form")
