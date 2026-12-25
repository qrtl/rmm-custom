# Copyright 2018 Quartile Limited
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.models import VALID_AGGREGATE_FUNCTIONS, regex_field_agg
from odoo.osv import expression

PURCHASE_INFO_FIELDS = ("shop_id", "purchased_by_id", "evaluated_by_id")
LIKE_OPERATORS = ("like", "ilike", "=like", "=ilike", "not like", "not ilike")


class PurchaseInfoMany2one(fields.Many2one):
    """Company-dependent many2one searched in SQL.

    The core search reads every matching ir.property record, which takes seconds
    on tens of thousands of products.
    """

    def _search_company_dependent(self, records, operator, value):
        return records._search_purchase_info(self, operator, value)


class ProductTemplate(models.Model):
    _inherit = "product.template"

    shop_id = PurchaseInfoMany2one(
        "stock.warehouse",
        string="Shop Purchased",
        company_dependent=True,
        check_company=True,
    )
    evaluated_by_id = PurchaseInfoMany2one("hr.employee", company_dependent=True)
    purchased_by_id = PurchaseInfoMany2one("hr.employee", company_dependent=True)

    def _get_purchase_info_value_sql(self, fname):
        """Return SQL giving each product (rid) its value id (vid) in the company.

        It picks the property as ir.property._get_multi() does: the product's own
        value before the default, the current company's before a shared one.
        """
        field = self._fields[fname]
        self.env["ir.property"].flush()
        params = {
            "rpos": len(self._name) + 2,
            "vpos": len(field.comodel_name) + 2,
            "fid": self.env["ir.model.fields"]._get(self._name, fname).id,
            "cid": self.env.company.id,
        }
        self.env.cr.execute(
            "SELECT 1 FROM ir_property WHERE fields_id = %s AND company_id IS NULL"
            " AND res_id IS NOT NULL LIMIT 1",
            (params["fid"],),
        )
        if self.env.cr.fetchone():
            own = """
                SELECT DISTINCT ON (1) substr(res_id, %(rpos)d)::integer AS rid,
                    substr(value_reference, %(vpos)d)::integer AS vid
                FROM ir_property
                WHERE fields_id = %(fid)d AND res_id IS NOT NULL
                    AND (company_id = %(cid)d OR company_id IS NULL)
                ORDER BY 1, company_id NULLS LAST
            """
        else:
            # The unique index allows one property per product and company, so
            # without shared ones there is nothing to pick from.
            own = """
                SELECT substr(res_id, %(rpos)d)::integer AS rid,
                    substr(value_reference, %(vpos)d)::integer AS vid
                FROM ir_property
                WHERE fields_id = %(fid)d AND res_id IS NOT NULL
                    AND company_id = %(cid)d
            """
        return (
            (
                """
            SELECT t.id AS rid, CASE WHEN e.rid IS NULL THEN d.vid ELSE e.vid END AS vid
            FROM product_template t
            LEFT JOIN (%s) e ON e.rid = t.id
            LEFT JOIN (
                SELECT substr(value_reference, %%(vpos)d)::integer AS vid
                FROM ir_property
                WHERE fields_id = %%(fid)d AND res_id IS NULL
                    AND (company_id = %%(cid)d OR company_id IS NULL)
                ORDER BY company_id NULLS LAST LIMIT 1
            ) d ON TRUE
            """
                % own
            )
            % params
        )

    @api.model
    def _search_purchase_info(self, field, operator, value):
        values = value if isinstance(value, (list, tuple)) else [value]
        if operator in LIKE_OPERATORS:
            positive = operator.replace("not ", "")
            comodel = self.env[field.comodel_name]
            values = [
                rec_id
                for rec_id, __ in comodel.name_search(
                    value, operator=positive, limit=None
                )
            ]
        elif operator not in ("=", "!=", "in", "not in") or any(
            isinstance(v, str) for v in values
        ):
            return fields.Many2one._search_company_dependent(
                field, self, operator, value
            )
        ids = tuple(v for v in values if v)
        conditions = ["vid IN %s"] if ids else []
        if len(ids) < len(values) or (not values and operator in ("=", "!=")):
            conditions.append("vid IS NULL")
        query = "SELECT rid FROM (%s) v WHERE %s" % (
            self._get_purchase_info_value_sql(field.name),
            " OR ".join(conditions) or "FALSE",
        )
        negative = operator in expression.NEGATIVE_TERM_OPERATORS
        return [
            (
                "id",
                "not inselect" if negative else "inselect",
                (query, [ids] if ids else []),
            )
        ]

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
            value_alias = query.left_join(
                alias, "id", self._get_purchase_info_value_sql(fname), "rid", fname
            )
            record_alias = query.left_join(
                value_alias,
                "vid",
                self.env[self._fields[fname].comodel_name]._table,
                "id",
                "value",
            )
            for column, column_direction in self._get_purchase_info_order_columns(
                fname
            ):
                column_descending = (column_direction == "DESC") != descending
                if reverse_direction:
                    column_descending = not column_descending
                elements.append(
                    '"%s"."%s" %s'
                    % (record_alias, column, "DESC" if column_descending else "ASC")
                )
        return elements

    def _read_group_purchase_info_totals(self, domain, fields, fname):
        """Return {value id or None: {"__count": n, aggregates}} in one query."""
        query = self._where_calc(domain)
        self._apply_ir_rules(query, "read")
        value_alias = query.left_join(
            self._table, "id", self._get_purchase_info_value_sql(fname), "rid", fname
        )
        terms, fnames = [], []
        for fspec in fields:
            if fspec in ("sequence", "__count"):
                continue
            match = regex_field_agg.match(fspec)
            if not match:
                raise UserError(_("Invalid field specification %r.", fspec))
            name, func, agg_fname = match.groups()
            if func:
                agg_fname = agg_fname or name
                field = self._fields.get(agg_fname)
                if not (
                    field and field.base_field.store and field.base_field.column_type
                ):
                    raise UserError(_("Cannot aggregate field %r.", agg_fname))
                if func not in VALID_AGGREGATE_FUNCTIONS:
                    raise UserError(_("Invalid aggregation function %r.", func))
            else:
                field = self._fields.get(name)
                if not (
                    field
                    and field.base_field.store
                    and field.base_field.column_type
                    and field.group_operator
                ):
                    continue
                func, agg_fname = field.group_operator, name
            if name in fnames:
                raise UserError(_("Output name %r is used twice.", name))
            fnames.append(name)
            column = self._inherits_join_calc(self._table, agg_fname, query)
            if func.lower() == "count_distinct":
                terms.append('COUNT(DISTINCT %s) AS "%s"' % (column, name))
            else:
                terms.append('%s(%s) AS "%s"' % (func, column, name))
        self._flush_search(domain, fields=fnames)
        from_clause, where_clause, params = query.get_sql()
        self.env.cr.execute(
            'SELECT "%s".vid AS vid, COUNT(*) AS "__count"%s FROM %s WHERE %s GROUP BY 1'
            % (
                value_alias,
                "".join(", " + term for term in terms),
                from_clause,
                where_clause or "TRUE",
            ),
            params,
        )
        return {row.pop("vid"): row for row in self.env.cr.dictfetchall()}

    def _get_purchase_info_group_values(self, fname, value_ids, descending):
        """Return the records of the value ids in group order, empty for None."""
        comodel = self.env[self._fields[fname].comodel_name]
        comodel = comodel.sudo().with_context(active_test=False)
        values = list(comodel.search([("id", "in", [v for v in value_ids if v])]))
        if descending:
            values.reverse()
        if None in value_ids:
            # As PostgreSQL sorts NULL: last ascending, first descending.
            values = (
                [comodel.browse()] + values
                if descending
                else values + [comodel.browse()]
            )
        return values

    def _read_group_purchase_info(
        self, domain, fields, groupby, index, offset, limit, orderby, lazy
    ):
        """Group by a purchase info field, joining its value in the company."""
        fname = groupby[index]
        others = groupby[:index] + groupby[index + 1 :]
        descending = any(
            part.split()[0] == fname and part.split()[-1].upper() == "DESC"
            for part in (orderby or "").split(",")
            if part.strip()
        )
        totals = self._read_group_purchase_info_totals(
            domain, fields if lazy else [], fname
        )
        rows = []
        for value in self._get_purchase_info_group_values(fname, totals, descending):
            value_domain = expression.AND([domain, [(fname, "=", value.id)]])
            label = (value.id, value.display_name) if value else False
            if lazy:
                row = totals[value.id or None]
                row.update(
                    {
                        fname: label,
                        "%s_count" % fname: row.pop("__count"),
                        "__domain": value_domain,
                    }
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
