# Copyright 2026 Quartile (https://www.quartile.co)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import re

from odoo import _, api, models
from odoo.exceptions import AccessError
from odoo.osv import expression
from odoo.osv.query import Query


class SellerInfoGuardMixin(models.AbstractModel):
    """Keep seller information from users without the seller viewer group."""

    # Field groups do not cover domains, read_group() or exports, and cannot be set
    # on fields that business code reads as the user (the commission agents).
    _name = "seller.info.guard.mixin"
    _description = "Seller Information Guard"

    @api.model
    def _get_seller_info_fields(self):
        return []

    @api.model
    def _get_seller_info_owner_path(self):
        """Return the path to the partner whose seller information a record holds."""
        return self._get_seller_info_fields()[0]

    @api.model
    def _can_see_seller_info(self):
        return self.env.su or self.env.user.has_group(
            "product_seller.group_seller_viewer"
        )

    @api.model
    def _check_seller_info_edit(self):
        if not (
            self.env.su or self.env.user.has_group("product_seller.group_seller_editor")
        ):
            raise AccessError(_("Only seller information editors can change it."))

    @api.model
    def _raise_seller_info_access(self):
        raise AccessError(_("Only seller information viewers can access it."))

    @api.model
    def _is_own_seller_partner(self, partners):
        commercial_partner = self.env.user.commercial_partner_id
        return all(
            partner.commercial_partner_id == commercial_partner
            for partner in partners.sudo()
        )

    def _is_own_seller_info(self):
        return self._is_own_seller_partner(
            self.sudo().mapped(self._get_seller_info_owner_path())
        )

    @api.model
    def _is_allowed_seller_info_leaf(self, path, operator, value):
        """Return whether the leaf only tests for a seller, or for the user's own."""
        fname, _dot, subpath = path.partition(".")
        field = self._fields[fname]
        if field.type not in ("many2one", "many2many"):
            return False
        if field.comodel_name != "res.partner":
            return False
        if not subpath and operator in ("=", "!=") and value is False:
            return True
        if isinstance(value, Query):
            # A subquery from a search through a related field: resolve it.
            self.env.cr.execute(*value.select())
            value = [row[0] for row in self.env.cr.fetchall()]
        # The ORM may hand a single value over as a one-element list or tuple.
        ids = value if isinstance(value, (list, tuple)) else [value]
        if subpath == "user_ids":
            return operator in ("=", "in") and list(ids) == [self.env.uid]
        if subpath or operator not in ("=", "in") or not ids:
            return False
        # bool is an int: ('seller_id', '=', True) must not pass as partner id 1.
        if any(type(partner_id) is not int for partner_id in ids):
            return False
        return self._is_own_seller_partner(self.env["res.partner"].browse(ids))

    @api.model
    def _check_seller_info_domain(self, domain):
        fnames = self._get_seller_info_fields()
        for leaf in domain or []:
            if not expression.is_leaf(leaf) or not isinstance(leaf[0], str):
                continue
            path, operator, value = leaf
            if (
                path.split(".")[0] in fnames
                and not self._can_see_seller_info()
                and not self._is_allowed_seller_info_leaf(path, operator, value)
            ):
                self._raise_seller_info_access()

    @api.model
    def _check_seller_info_specs(self, specs):
        """Refuse groupby, aggregate and order specs that name seller information."""
        names = set()
        for spec in specs:
            if isinstance(spec, str):
                names.update(re.findall(r"\w+", spec))
        if (
            names.intersection(self._get_seller_info_fields())
            and not self._can_see_seller_info()
        ):
            self._raise_seller_info_access()

    @api.model
    def _search(
        self,
        args,
        offset=0,
        limit=None,
        order=None,
        count=False,
        access_rights_uid=None,
    ):
        self._check_seller_info_domain(args)
        self._check_seller_info_specs([order])
        return super()._search(
            args,
            offset=offset,
            limit=limit,
            order=order,
            count=count,
            access_rights_uid=access_rights_uid,
        )

    @api.model
    def read_group(
        self, domain, fields, groupby, offset=0, limit=None, orderby=False, lazy=True
    ):
        # read_group() builds its query without _search().
        self._check_seller_info_domain(domain)
        groupbys = [groupby] if isinstance(groupby, str) else list(groupby or [])
        self._check_seller_info_specs(list(fields or []) + groupbys + [orderby])
        return super().read_group(
            domain,
            fields,
            groupby,
            offset=offset,
            limit=limit,
            orderby=orderby,
            lazy=lazy,
        )

    def read(self, fields=None, load="_classic_read"):
        fnames = self._get_seller_info_fields()
        if not fields:
            if not self._can_see_seller_info():
                fields = [
                    fname
                    for fname in self.check_field_access_rights("read", None)
                    if fname not in fnames
                ]
            return super().read(fields=fields, load=load)
        hidden = set(fields).intersection(fnames)
        if not hidden or self._can_see_seller_info():
            return super().read(fields=fields, load=load)
        # Views keep fields hidden by groups in the arch and read them, so blank
        # them instead of refusing the whole read.
        result = super().read(fields=fields, load=load)
        own_ids = {record.id for record in self if record._is_own_seller_info()}
        for values in result:
            if values["id"] in own_ids:
                continue
            for fname in hidden:
                is_x2many = self._fields[fname].type in ("one2many", "many2many")
                values[fname] = [] if is_x2many else False
        return result

    def name_get(self):
        if self._rec_name not in self._get_seller_info_fields() or (
            self._can_see_seller_info()
        ):
            return super().name_get()
        own = self.filtered(lambda record: record._is_own_seller_info())
        names = dict(super(SellerInfoGuardMixin, own).name_get())
        return [(record.id, names.get(record.id, "")) for record in self]

    def _export_rows(self, fields, *, _is_toplevel_call=True):
        # Nested export paths reach a related model here, not in export_data().
        if (
            {path[0] for path in fields if path}.intersection(
                self._get_seller_info_fields()
            )
            and not self._can_see_seller_info()
            and not self._is_own_seller_info()
        ):
            self._raise_seller_info_access()
        return super()._export_rows(fields, _is_toplevel_call=_is_toplevel_call)
