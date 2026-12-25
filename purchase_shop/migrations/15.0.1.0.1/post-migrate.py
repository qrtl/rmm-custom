# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from psycopg2 import sql

from odoo.tools.sql import column_exists

# Field: (comodel table, comodel name).
FIELDS = {
    "shop_id": ("stock_warehouse", "stock.warehouse"),
    "purchased_by_id": ("hr_employee", "hr.employee"),
    "evaluated_by_id": ("hr_employee", "hr.employee"),
}


def migrate(cr, version):
    """Copy the old columns, which are kept, to per-company values.

    A product with a shop gets all its values in the shop's company, as a purchase
    order writes them; without a shop, an employee goes to their own company.
    """
    for fname, (table, comodel) in FIELDS.items():
        if not column_exists(cr, "product_template", fname):
            continue
        query = sql.SQL(
            """
            INSERT INTO ir_property (
                name, res_id, company_id, fields_id, value_reference, type,
                create_uid, create_date, write_uid, write_date
            )
            SELECT f.name, 'product.template,' || t.id,
                COALESCE(w.company_id, v.company_id), f.id,
                %s || t.{column}, 'many2one',
                1, now() AT TIME ZONE 'UTC', 1, now() AT TIME ZONE 'UTC'
            FROM product_template t
            JOIN {table} v ON v.id = t.{column}
            LEFT JOIN stock_warehouse w ON w.id = t.shop_id
            JOIN ir_model_fields f
                ON f.model = 'product.template' AND f.name = %s
            WHERE NOT EXISTS (
                SELECT 1 FROM ir_property p
                WHERE p.fields_id = f.id
                    AND p.res_id = 'product.template,' || t.id
                    AND p.company_id = COALESCE(w.company_id, v.company_id)
            )
            """
        ).format(column=sql.Identifier(fname), table=sql.Identifier(table))
        cr.execute(query, (comodel + ",", fname))
