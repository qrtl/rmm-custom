# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import _, models
from odoo.exceptions import AccessError


def _check_archive_manager(records):
    if not (
        records.env.su
        or records.env.user.has_group(
            "purchase_cancel_product_archive.group_product_archive_manager"
        )
    ):
        raise AccessError(_("Only product archive managers can archive products."))


class ProductTemplate(models.Model):
    _inherit = "product.template"

    def action_archive(self):
        _check_archive_manager(self)
        return super().action_archive()

    def action_unarchive(self):
        _check_archive_manager(self)
        return super().action_unarchive()

    def toggle_active(self):
        _check_archive_manager(self)
        return super().toggle_active()


class ProductProduct(models.Model):
    _inherit = "product.product"

    def action_archive(self):
        _check_archive_manager(self)
        return super().action_archive()

    def action_unarchive(self):
        _check_archive_manager(self)
        return super().action_unarchive()

    def toggle_active(self):
        _check_archive_manager(self)
        return super().toggle_active()
