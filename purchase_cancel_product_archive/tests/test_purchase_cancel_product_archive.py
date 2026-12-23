# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from unittest.mock import patch

from psycopg2.errors import LockNotAvailable

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user


class TestPurchaseCancelProductArchive(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.vendor = cls.env["res.partner"].create({"name": "Vendor"})
        cls.free = cls._create_product("Free")
        cls.stocked = cls._create_product("Stocked")
        cls.archived = cls._create_product("Archived")
        cls.archived.product_tmpl_id.active = False
        cls.env["stock.quant"]._update_available_quantity(
            cls.stocked, cls.env.ref("stock.stock_location_stock"), 1
        )

    @classmethod
    def _create_product(cls, name):
        return cls.env["product.product"].create({"name": name, "type": "product"})

    def _create_order(self, products):
        return self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "order_line": [
                    (
                        0,
                        0,
                        {"product_id": product.id, "product_qty": 1, "price_unit": 1},
                    )
                    for product in products
                ],
            }
        )

    def test_cancel_and_draft_touch_only_free_products(self):
        order = self._create_order(self.free | self.stocked | self.archived)
        order.button_cancel()
        self.assertFalse(self.free.active)
        self.assertTrue(self.stocked.active)
        self.assertEqual(order.cancel_archived_product_ids, self.free)
        order.button_draft()
        self.assertTrue(self.free.active)
        self.assertTrue(self.free.product_tmpl_id.active)
        self.assertFalse(self.archived.active)
        self.assertFalse(order.cancel_archived_product_ids)

    def test_locked_product_left_to_cron(self):
        order = self._create_order(self.free)
        with patch.object(
            type(order), "_lock_archive_products", side_effect=LockNotAvailable
        ):
            order.button_cancel()
        self.assertTrue(self.free.active)
        self.assertTrue(order.product_archive_pending)
        self.env["purchase.order"]._cron_apply_pending_product_archive()
        self.assertFalse(self.free.active)
        self.assertFalse(order.product_archive_pending)

    def test_manual_archive_needs_manager(self):
        groups = "stock.group_stock_manager"
        user = new_test_user(self.env, "stock_manager", groups=groups)
        manager = new_test_user(
            self.env,
            "archive_manager",
            groups=groups
            + ",purchase_cancel_product_archive.group_product_archive_manager",
        )
        with self.assertRaises(AccessError):
            self.free.product_tmpl_id.with_user(user).action_archive()
        self.free.product_tmpl_id.with_user(manager).action_archive()
        self.assertFalse(self.free.active)

    def test_deferred_restore_runs_after_order_left_draft(self):
        order = self._create_order(self.free)
        order.button_cancel()
        with patch.object(
            type(order), "_lock_archive_products", side_effect=LockNotAvailable
        ):
            order.button_draft()
        order.write({"state": "sent"})
        self.env["purchase.order"]._cron_apply_pending_product_archive()
        self.assertTrue(self.free.active)
        self.assertFalse(order.product_archive_pending)

    def test_reset_restores_only_its_own_archiving(self):
        """A product archived by another order's cancellation stays with that order."""
        first = self._create_order(self.free)
        second = self._create_order(self.free)
        first.button_cancel()
        self.assertTrue(self.free.active)
        second.button_cancel()
        self.assertFalse(self.free.active)
        first.button_draft()
        self.assertFalse(self.free.active)
        self.assertEqual(second.cancel_archived_product_ids, self.free)
        second.button_draft()
        self.assertTrue(self.free.active)

    def test_reset_skips_product_changed_by_hand(self):
        order = self._create_order(self.free)
        order.button_cancel()
        self.free.product_tmpl_id.action_unarchive()
        self.free.product_tmpl_id.action_archive()
        self.assertFalse(order.cancel_archived_product_ids)
        order.button_draft()
        self.assertFalse(self.free.active)

    def test_restore_keeps_variant_archived_by_hand(self):
        attribute = self.env["product.attribute"].create(
            {
                "name": "Size",
                "value_ids": [(0, 0, {"name": "S"}), (0, 0, {"name": "M"})],
            }
        )
        template = self.env["product.template"].create(
            {
                "name": "Variants",
                "type": "product",
                "attribute_line_ids": [
                    (
                        0,
                        0,
                        {
                            "attribute_id": attribute.id,
                            "value_ids": [(6, 0, attribute.value_ids.ids)],
                        },
                    )
                ],
            }
        )
        sold, by_hand = template.product_variant_ids
        by_hand.active = False
        order = self._create_order(sold)
        order.button_cancel()
        order.button_draft()
        self.assertTrue(sold.active)
        self.assertFalse(by_hand.active)
