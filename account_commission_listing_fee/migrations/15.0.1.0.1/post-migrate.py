# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    # Settlements not invoiced yet still hold the products the old event filter
    # over-counted; invoiced ones keep what they billed.
    env = api.Environment(cr, SUPERUSER_ID, {})
    settlements = env["commission.settlement"].search([("state", "=", "settled")])
    settlements._recompute_listing_fee_items()
