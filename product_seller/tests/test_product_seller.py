# Copyright 2026 Quartile (https://www.quartile.co)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user


class TestProductSeller(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        partner_model = cls.env["res.partner"]
        cls.seller = partner_model.create(
            {"name": "Seller A", "is_company": True, "is_seller_partner": True}
        )
        cls.other_seller = partner_model.create(
            {"name": "Seller B", "is_company": True, "is_seller_partner": True}
        )
        cls.template = cls.env["product.template"].create(
            {"name": "Product A", "type": "product", "seller_id": cls.seller.id}
        )
        cls.product = cls.template.product_variant_id
        cls.quant = cls.env["stock.quant"].create(
            {
                "product_id": cls.product.id,
                "location_id": cls.env.ref("stock.stock_location_stock").id,
                "quantity": 1,
            }
        )
        cls.plain_user = new_test_user(
            cls.env, "plain", groups="stock.group_stock_user,base.group_allow_export"
        )
        cls.viewer = new_test_user(
            cls.env,
            "viewer",
            groups="stock.group_stock_manager,product_seller.group_seller_viewer",
        )
        cls.editor = new_test_user(
            cls.env,
            "editor",
            groups="stock.group_stock_manager,product_seller.group_seller_editor",
        )

    def test_non_viewer_cannot_get_seller(self):
        self.env["base"].flush()
        self.env["base"].invalidate_cache()
        attempts = [
            lambda: self.template.with_user(self.plain_user).read(["seller_id"]),
            lambda: self.product.with_user(self.plain_user).read(["seller_id"]),
            lambda: self.quant.with_user(self.plain_user).read(["seller_id"]),
            lambda: self.seller.with_user(self.plain_user).read(["is_seller_partner"]),
            lambda: self.template.with_user(self.plain_user).export_data(
                ["seller_id/name"]
            ),
        ]
        for attempt in attempts:
            with self.assertRaises(AccessError):
                attempt()

    def test_only_editor_changes_seller(self):
        self.assertEqual(
            self.template.with_user(self.viewer).read(["seller_id"])[0]["seller_id"][0],
            self.seller.id,
        )
        with self.assertRaises(AccessError):
            self.template.with_user(self.viewer).write(
                {"seller_id": self.other_seller.id}
            )
        self.template.with_user(self.editor).write({"seller_id": self.other_seller.id})
        self.assertEqual(self.template.seller_id, self.other_seller)
