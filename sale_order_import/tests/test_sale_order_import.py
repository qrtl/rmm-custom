# Copyright 2023 Quartile Limited
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import base64
import os

from odoo.exceptions import UserError
from odoo.tests import common
from odoo.tools.misc import file_open
from odoo.tools.safe_eval import safe_eval

from odoo.addons.queue_job.job import Job


class TestSaleOrderImport(common.TransactionCase):
    """
    This tests class perform the tests for the following points:
        - Checking the success while import file
        test_regular_sale_order.csv(/sale_order_import/
        tests/test_regular_sale_order.csv) and add the sale order from file.
        - Checking the error while import file error_regular_sale_order.csv
    """

    def setUp(self):
        super(TestSaleOrderImport, self).setUp()
        # Create Test Partner
        self.partner_01 = self.env["res.partner"].create(
            {"name": "Test Partner 01", "phone": "1234567890", "mobile": "1234567890"}
        )
        self.partner_02 = self.env["res.partner"].create(
            {"name": "Test Partner 02", "phone": "9876543210", "mobile": "9876543210"}
        )

        # Create Test Product
        self.product_01 = self.env["product.product"].create(
            {"name": "Product A", "type": "product", "default_code": "ABC"}
        )
        self.product_02 = self.env["product.product"].create(
            {"name": "Product B", "type": "product", "default_code": "XYZ"}
        )
        self.product_03 = self.env["product.product"].create(
            {"name": "Product C", "type": "product", "default_code": "ZYX"}
        )

        self.public_pricelist = self.env.ref("product.list0")
        self.warehouse = self.env.ref("stock.warehouse0")
        self.team = self.env.ref("sales_team.team_sales_department")
        self.free_delivery_id = self.env["ir.model.data"]._xmlid_to_res_id(
            "delivery.free_delivery_carrier"
        )
        self.cash_journal_cash = self.env["account.journal"].create(
            {"name": "Cash", "type": "cash", "code": "CASH"}
        )
        self.note = "<p>Test Note</p>"
        self.route = self.env["sale.import.route"].create(
            {
                "name": "Test Route",
                "team_id": self.team.id,
                "warehouse_id": self.warehouse.id,
                "picking_policy": "direct",
                "customer_invoice_journal_id": self.env["account.journal"]
                .search(
                    [("company_id", "=", self.env.company.id), ("type", "=", "sale")],
                    limit=1,
                )
                .id,
                "customer_payment_journal_id": self.cash_journal_cash.id,
            }
        )
        for product in self.product_01 | self.product_02 | self.product_03:
            self._stock(product, 10)

    def _stock(self, product, qty):
        self.env["stock.quant"]._update_available_quantity(
            product, self.warehouse.lot_stock_id, qty
        )

    def _import(self, file_name, env=None, asynchronous=False):
        file_path = os.path.join("sale_order_import", "tests", file_name)
        with file_open(file_path, "rb") as csv_file:
            data = csv_file.read()
        wizard = (env or self.env)["import.sale"].create(
            {
                "route_id": self.route.id,
                "asynchronous": asynchronous,
                "input_file": base64.encodebytes(data),
                "datas_fname": file_path,
            }
        )
        res = wizard.import_sale_data()
        return self.env["data.import.log"].browse(safe_eval(res["domain"])[0][2])

    def test_01_get_order_dict_flow(self):
        """
        This test evaluates the import test sales order CSV
         file and compares the values with test records.
        """

        # Check the file path and load the test_regular_sale_order.csv
        file_path = os.path.join(
            "sale_order_import", "tests", "test_regular_sale_order.csv"
        )
        generated_file = file_open(file_path, "rb")
        generated_file = generated_file.read()

        # Note: Here I have called `import_sale_data` method which is the main
        # method of sale order CSV file. This method covers the
        # '  get_order_dict' method flow and their values.
        # And here I am not going to call the method get_order_dict because
        # this method many arguments and contains the dynamic value
        # which is not possible to make in a short time. so, for now,
        # I have called `import_sale_data` method which covers this method and
        # dynamic values
        # Create wizard where the add test_regular_sale_order.csv
        # and allow to import sale order data.
        wizard_sale = self.env["import.sale"].create(
            {
                "route_id": self.route.id,
                "asynchronous": False,
                "input_file": base64.encodebytes(generated_file),
                "datas_fname": file_path,
            }
        )

        # The Main Method called import_sale_data.
        res = wizard_sale.import_sale_data()

        # `import_sale_data method returns the actions
        # So here I am taking the domain which
        # contains the `ids` of data.import.log object.
        res_domain = safe_eval(res.get("domain", {}))[0][2]

        # Browse the data.import.log object ids which return in res_domain
        import_data_log = self.env["data.import.log"].browse(res_domain)
        sale_order = import_data_log.sale_order_ids
        # Sample data from test_regular_sale_order.csv file
        # Line Product,Line Description,Line Unit Price,Line Qty,Customer,\
        # Pricelist,Warehouse,Notes,Carrier,Team,Customer Phone/Mobile
        # ABC,Product A,200,2,,Test Partner,Public Pricelist,\
        # San Francisco,Test Note,Free delivery charges,Sales,+1234567890

        # Compares the values with test_regular_sale_order.csv file.
        self.assertEqual(sale_order[0].partner_id, self.partner_01)
        self.assertEqual(sale_order[1].partner_id, self.partner_02)
        self.assertEqual(
            sale_order[0].partner_invoice_id,
            self.partner_01,
            "Partner Invoice field id is incorrect for sale_order[0]",
        )
        self.assertEqual(
            sale_order[1].partner_invoice_id,
            self.partner_02,
            "Partner Invoice field id is incorrect for sale_order[1]",
        )
        self.assertEqual(
            sale_order[0].pricelist_id,
            self.public_pricelist,
            "From test Sale Order file the pricelist"
            " field data does not match with records",
        )
        self.assertEqual(
            sale_order[0].partner_shipping_id,
            self.partner_01,
            "Partner shipping field does not match with Test Partner",
        )
        self.assertEqual(
            sale_order[1].partner_shipping_id,
            self.partner_02,
            "Partner shipping field does not match with Test Partner",
        )
        self.assertEqual(
            sale_order[0].payment_term_id,
            self.partner_01.property_payment_term_id,
            "Sale Order Payment term field data does not match"
            " with Test Partner Payment term condition",
        )
        self.assertEqual(
            sale_order[0].picking_policy,
            "direct",
            'Sale order picking policy value does not match with "direct"',
        )
        self.assertEqual(
            sale_order[0].team_id,
            self.team,
            "From test Sale Order file the 'Team' does not match with test records",
        )
        self.assertEqual(
            sale_order[0].carrier_id.id,
            self.free_delivery_id,
            'From test Sale Order file the "Carrier"'
            " does not match with test records",
        )
        self.assertEqual(
            sale_order[0].warehouse_id,
            self.warehouse,
            'From test Sale Order file the "warehouse" '
            "does not match with test records",
        )
        self.assertEqual(
            sale_order[0].note,
            self.note,
            "From test Sale Order file the customer does not match with records",
        )

    def test_02_update_error_log(self):
        """
        Importing test_error_sale_order.csv file which has
         some errors and compares their errors..
        """

        # Check the file path and load the test_regular_sale_order.csv
        file_path = os.path.join(
            "sale_order_import", "tests", "test_error_sale_order.csv"
        )
        generated_file = file_open(file_path, "rb")
        generated_file = generated_file.read()

        wizard_sale = self.env["import.sale"].create(
            {
                "route_id": self.route.id,
                "asynchronous": False,
                "input_file": base64.encodebytes(generated_file),
                "datas_fname": file_path,
            }
        )

        # The Main Method called import_sale_data.
        wizard_sale.import_sale_data()

        # Search the data import log which is created by `_update_data_import_log`
        data_import_log_id = self.env["data.import.log"].search(
            [("state", "=", "failed")]
        )

        # Compare the errors name while importing the test_error_sale_order.csv.
        self.assertEqual(
            data_import_log_id.error_ids[0].error_message, "Product: NPD not found!\n"
        )

        # Compare the row no from the error sale order csv file..
        self.assertEqual(data_import_log_id.error_ids[0].row_no, 2)

        # Compare the group number from the error sale order csv file..
        self.assertEqual(data_import_log_id.error_ids[0].reference, "1")

        # Compare the errors name while importing the test_error_sale_order.csv.
        self.assertEqual(
            data_import_log_id.error_ids[1].error_message, "Product: JKL not found!\n"
        )

        # Compare the row no from the error sale order csv file..
        self.assertEqual(data_import_log_id.error_ids[1].row_no, 3)

        # Compare the group number from the error sale order csv file..
        self.assertEqual(data_import_log_id.error_ids[1].reference, "2")

        # Compare the length of error log lines records.
        self.assertEqual(
            len(data_import_log_id.error_ids), 2, "Check number of records for log line"
        )

    def test_group_restarts_and_stock_check_stops_double_import(self):
        """The Group restarts in every file: only the stock check may refuse an
        order, and an order that failed can be imported again."""
        products = self.product_01 | self.product_02 | self.product_03
        for product, qty in zip(products, (1, 0, 1)):
            self.env["stock.quant"].search(
                [("product_id", "=", product.id)]
            ).quantity = qty
        log = self._import("test_single_items_day1.csv")
        self.assertEqual(log.sale_order_ids.mapped("order_ref"), ["1"])
        self.assertEqual(log.error_ids.reference, "2")
        self.assertFalse(
            self.env["sale.order.line"].search(
                [("product_id", "=", self.product_02.id)]
            )
        )
        self.env["stock.quant"].search(
            [("product_id", "=", self.product_02.id)]
        ).quantity = 1
        log = self._import("test_single_items_day1.csv")
        self.assertEqual(log.sale_order_ids.mapped("order_ref"), ["2"])
        self.assertEqual(log.error_ids.reference, "1")
        log = self._import("test_single_items_day2.csv")
        self.assertEqual(log.state, "done")
        self.assertEqual(log.sale_order_ids.order_line.product_id, self.product_03)

    def test_row_differing_from_route_refused(self):
        self.route.team_id = self.env["crm.team"].create({"name": "Other Team"})
        log = self._import("test_regular_sale_order.csv")
        self.assertEqual(log.state, "failed")
        self.assertFalse(log.sale_order_ids)

    def test_route_of_another_company_refused(self):
        other_company = self.env["res.company"].create({"name": "Other Company"})
        import_wizard = self.env["import.sale"].create(
            {
                "route_id": self.route.id,
                "asynchronous": False,
                "input_file": base64.encodebytes(b"Group"),
                "datas_fname": "empty.csv",
            }
        )
        with self.assertRaises(UserError):
            import_wizard.with_company(other_company).import_sale_data()

    def test_import_stays_in_current_company(self):
        """Lookups and the queued order use the current company, not the other
        selected company or the user's default one."""
        company = self.env.company
        other_company = self.env["res.company"].create({"name": "Other Company"})
        self.env["stock.warehouse"].search(
            [("company_id", "=", other_company.id)]
        ).name = self.warehouse.name
        user = common.new_test_user(
            self.env,
            "importer",
            groups="sales_team.group_sale_manager,stock.group_stock_user,"
            "account.group_account_invoice,base_data_import.group_data_import_log",
            company_id=other_company.id,
            company_ids=[(6, 0, (company | other_company).ids)],
        )
        self._import(
            "test_single_items_day2.csv",
            env=self.env(
                user=user,
                context={"allowed_company_ids": (company | other_company).ids},
            ),
            asynchronous=True,
        )
        job = self.env["queue.job"].search([("model_name", "=", "import.sale")])
        Job.load(self.env, job.uuid).perform()
        order = self.env["sale.order"].search([("import_route_id", "=", self.route.id)])
        self.assertEqual(order.company_id, company)
        self.assertEqual(order.warehouse_id, self.warehouse)
