# Copyright 2018 Quartile Limited
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.osv import expression

PURCHASE_INFO_FIELDS = ("shop_id", "purchased_by_id", "evaluated_by_id")


class ProductTemplate(models.Model):
    _inherit = "product.template"

    shop_id = fields.Many2one(
        "stock.warehouse",
        string="Shop Purchased",
        company_dependent=True,
        check_company=True,
    )
    evaluated_by_id = fields.Many2one("hr.employee", company_dependent=True)
    purchased_by_id = fields.Many2one("hr.employee", company_dependent=True)

    def _get_purchase_info_property_sql(self, fname, alias, column):
        """Return SQL for a column of the field's value of the record ``alias``.

        It picks the property as ir.property._get_multi() does: the record's own
        value before the default, the current company's before a shared one.
        """
        field = self._fields[fname]
        comodel = self.env[field.comodel_name]
        field_id = self.env["ir.model.fields"]._get(self._name, fname).id
        return (
            "(SELECT r.%s FROM ir_property p LEFT JOIN %s r"
            " ON r.id = substr(p.value_reference, %d)::integer"
            " WHERE p.fields_id = %d"
            " AND (p.company_id = %d OR p.company_id IS NULL)"
            " AND (p.res_id = '%s,' || \"%s\".id OR p.res_id IS NULL)"
            # Lowercase: search() strips every "ORDER BY " from the clause.
            " order by p.res_id IS NULL, p.company_id IS NULL LIMIT 1)"
        ) % (
            column,
            comodel._table,
            len(comodel._name) + 2,
            field_id,
            self.env.company.id,
            self._name,
            alias,
        )

    def _get_purchase_info_order_columns(self, fname):
        """Return the (column, direction) pairs that sort the field's comodel."""
        comodel = self.env[self._fields[fname].comodel_name]
        columns = []
        for part in comodel._order.split(","):
            name, *direction = part.split()
            field = comodel._fields.get(name)
            # As core does for a many2one, fall back to the id when the comodel
            # sorts on something a single column cannot reproduce.
            if not (field and field.store and field.column_type) or field.type in (
                "many2one",
                "many2many",
            ):
                return [("id", "")]
            columns.append((name, direction[0].upper() if direction else ""))
        return columns

    @api.model
    def _generate_order_by_inner(
        self, alias, order_spec, query, reverse_direction=False, seen=None
    ):
        if not any(
            part.split()[0] in PURCHASE_INFO_FIELDS
            for part in order_spec.split(",")
            if part.strip()
        ):
            return super()._generate_order_by_inner(
                alias, order_spec, query, reverse_direction, seen
            )
        self._check_qorder(order_spec)
        elements = []
        for part in order_spec.split(","):
            fname, *direction = part.split()
            if fname not in PURCHASE_INFO_FIELDS:
                elements += super()._generate_order_by_inner(
                    alias, part, query, reverse_direction, seen
                )
                continue
            descending = bool(direction) and direction[0].upper() == "DESC"
            for column, column_direction in self._get_purchase_info_order_columns(
                fname
            ):
                column_descending = (column_direction == "DESC") != descending
                if reverse_direction:
                    column_descending = not column_descending
                elements.append(
                    "%s %s"
                    % (
                        self._get_purchase_info_property_sql(fname, alias, column),
                        "DESC" if column_descending else "ASC",
                    )
                )
        return elements

    def _get_purchase_info_group_values(self, fname, descending):
        """Return the field's values in the current company, in group order."""
        field = self._fields[fname]
        field_id = self.env["ir.model.fields"]._get(self._name, fname).id
        self.env["ir.property"].flush(["value_reference", "fields_id", "company_id"])
        self.env.cr.execute(
            """
            SELECT DISTINCT substr(value_reference, %s)::integer FROM ir_property
            WHERE fields_id = %s AND value_reference IS NOT NULL
                AND (company_id = %s OR company_id IS NULL)
            """,
            (len(field.comodel_name) + 2, field_id, self.env.company.id),
        )
        comodel = self.env[field.comodel_name].sudo().with_context(active_test=False)
        values = comodel.search(
            [("id", "in", [row[0] for row in self.env.cr.fetchall()])]
        )
        values = list(reversed(values)) if descending else list(values)
        # As PostgreSQL sorts NULL: last ascending, first descending.
        return (
            [comodel.browse()] + values if descending else values + [comodel.browse()]
        )

    def _read_group_purchase_info(
        self, domain, fields, groupby, index, offset, limit, orderby, lazy
    ):
        """Group by a purchase info field, one domain per value of the field."""
        fname = groupby[index]
        others = groupby[:index] + groupby[index + 1 :]
        descending = any(
            part.split()[0] == fname and part.split()[-1].upper() == "DESC"
            for part in (orderby or "").split(",")
            if part.strip()
        )
        rows = []
        for value in self._get_purchase_info_group_values(fname, descending):
            value_domain = expression.AND([domain, [(fname, "=", value.id)]])
            label = (value.id, value.display_name) if value else False
            if lazy:
                count = self.search_count(value_domain)
                if not count:
                    continue
                row = super().read_group(value_domain, fields, [], lazy=True)[0]
                row.pop("__count", None)
                row.pop("id", None)
                row.update(
                    {fname: label, "%s_count" % fname: count, "__domain": value_domain}
                )
                if groupby[1:]:
                    row["__context"] = {"group_by": groupby[1:]}
                rows.append(row)
                continue
            for row in self.read_group(value_domain, fields, others, lazy=False):
                if not row.get("__count"):
                    continue
                row.pop("id", None)
                row[fname] = label
                row.setdefault("__domain", value_domain)
                rows.append(row)
        if not lazy and index:
            # Keep the order of the groupbys before the field.
            prefix = groupby[:index]
            rank = {}
            for row in self.read_group(domain, ["__count"], prefix, lazy=False):
                rank.setdefault(self._get_group_key(row, prefix), len(rank))
            rows.sort(key=lambda row: rank.get(self._get_group_key(row, prefix), 0))
        offset = offset or 0
        return rows[offset : offset + limit] if limit else rows[offset:]

    @api.model
    def _get_group_key(self, row, groupby):
        return tuple(
            row[gb][0] if isinstance(row[gb], tuple) else row[gb] for gb in groupby
        )

    @api.model
    def fields_get(self, allfields=None, attributes=None):
        res = super().fields_get(allfields=allfields, attributes=attributes)
        # The web client offers sorting and grouping only on sortable fields.
        for fname in PURCHASE_INFO_FIELDS:
            if fname in res and (not attributes or "sortable" in attributes):
                res[fname]["sortable"] = True
        return res

    @api.model
    def read_group(
        self, domain, fields, groupby, offset=0, limit=None, orderby=False, lazy=True
    ):
        groupby = [groupby] if isinstance(groupby, str) else list(groupby)
        groupby_list = groupby[:1] if lazy else groupby
        index = next(
            (i for i, gb in enumerate(groupby_list) if gb in PURCHASE_INFO_FIELDS),
            None,
        )
        if index is None:
            return super().read_group(
                domain,
                fields,
                groupby,
                offset=offset,
                limit=limit,
                orderby=orderby,
                lazy=lazy,
            )
        return self._read_group_purchase_info(
            domain, fields, groupby, index, offset, limit, orderby, lazy
        )
