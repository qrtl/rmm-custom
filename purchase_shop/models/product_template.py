# Copyright 2018 Quartile Limited
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import fields, models
from odoo.osv.query import Query


class CompanyMany2one(fields.Many2one):
    """Company-dependent many2one that can be sorted and grouped.

    The models that have it must inherit ``company.many2one.mixin``.
    """

    groupable = True
    _description_sortable = True

    def _search_company_dependent(self, records, operator, value):
        if operator == "=" and not value:
            # The core search excludes a list of all products with a value, which is
            # slow each time the group of products without a value is opened.
            query = Query(records.env.cr, records._table)
            column = records._inherits_join_calc(records._table, self.name, query)
            query.add_where("%s IS NULL" % column)
            return [("id", "in", query)]
        return super()._search_company_dependent(records, operator, value)


class CompanyMany2oneMixin(models.AbstractModel):
    """Shared by product.template and product.product.

    A variant list sorts and groups by the template's fields with the methods of
    product.product.
    """

    _name = "company.many2one.mixin"
    _description = "Sort and group by company-dependent many2one fields"

    def _join_company_many2one(self, alias, fname, query):
        """Join the field's comodel by the current company's value; return its alias."""
        field = self._fields[fname]
        if field.inherited:
            parent_link = field.related.split(".")[0]
            parent = self.env[field.related_field.model_name]
            alias = query.left_join(
                alias, parent_link, parent._table, "id", parent_link
            )
            return parent._join_company_many2one(alias, fname, query)
        self.env["ir.property"].flush()
        prop, value = "%s__%s_prop" % (alias, fname), "%s__%s" % (alias, fname)
        # Query.left_join() only compares columns. The expressions are those of
        # ir_property_unique_index: without it, PostgreSQL may scan all properties
        # for each product.
        query._joins[prop] = (
            "LEFT JOIN",
            "ir_property",
            """"{prop}".fields_id = %s AND COALESCE("{prop}".company_id, 0) = %s
            AND COALESCE("{prop}".res_id, '') = %s || "{alias}".id""".format(
                prop=prop, alias=alias
            ),
            [
                self.env["ir.model.fields"]._get(self._name, fname).id,
                self.env.company.id,
                "%s," % self._name,
            ],
        )
        query._joins[value] = (
            "LEFT JOIN",
            self.env[field.comodel_name]._table,
            '"%s".id = substr("%s".value_reference, %%s)::integer' % (value, prop),
            [len(field.comodel_name) + 2],
        )
        return value

    def _inherits_join_calc(self, alias, fname, query):
        if isinstance(self._fields[fname].base_field, CompanyMany2one):
            return '"%s"."id"' % self._join_company_many2one(alias, fname, query)
        return super()._inherits_join_calc(alias, fname, query)

    def _generate_order_by_inner(
        self, alias, order_spec, query, reverse_direction=False, seen=None
    ):
        self._check_qorder(order_spec)
        seen = set() if seen is None else seen
        elements = []
        for part in order_spec.split(","):
            fname, *direction = part.split()
            field = self._fields.get(fname)
            if not field or not isinstance(field.base_field, CompanyMany2one):
                elements += super()._generate_order_by_inner(
                    alias, part.strip(), query, reverse_direction, seen
                )
                continue
            comodel = self.env[field.comodel_name]
            descending = direction[:1] in (["desc"], ["DESC"])
            elements += comodel._generate_order_by_inner(
                self._join_company_many2one(alias, fname, query),
                comodel._order,
                query,
                descending != reverse_direction,
                seen,
            )
        return elements


class ProductTemplate(models.Model):
    _name = "product.template"
    _inherit = ["product.template", "company.many2one.mixin"]

    # Copied, as unsold products are duplicated to be listed again.
    shop_id = CompanyMany2one(
        "stock.warehouse",
        string="Shop Purchased",
        company_dependent=True,
        check_company=True,
        copy=True,
    )
    evaluated_by_id = CompanyMany2one("hr.employee", company_dependent=True, copy=True)
    purchased_by_id = CompanyMany2one("hr.employee", company_dependent=True, copy=True)


class ProductProduct(models.Model):
    _name = "product.product"
    _inherit = ["product.product", "company.many2one.mixin"]
