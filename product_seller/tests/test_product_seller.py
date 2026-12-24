# Copyright 2026 Quartile (https://www.quartile.co)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import json

from lxml import etree

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user


class TestProductSeller(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.seller = cls.env["res.partner"].create(
            {"name": "Seller A", "is_company": True, "is_seller_partner": True}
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

    def test_only_editor_views_edit_seller(self):
        for model, view, view_type, fname in (
            (
                "product.template",
                "product.product_template_only_form_view",
                "form",
                "seller_id",
            ),
            (
                "product.template",
                "product.product_template_tree_view",
                "tree",
                "seller_id",
            ),
            ("res.partner", "base.view_partner_form", "form", "is_seller_partner"),
        ):
            for user, readonly in ((self.viewer, True), (self.editor, False)):
                arch = (
                    self.env[model]
                    .with_user(user)
                    .fields_view_get(view_id=self.env.ref(view).id, view_type=view_type)
                )["arch"]
                node = etree.fromstring(arch).xpath("//field[@name='%s']" % fname)[0]
                self.assertEqual(
                    json.loads(node.get("modifiers")).get("readonly", False),
                    readonly,
                    (view, user.login),
                )
