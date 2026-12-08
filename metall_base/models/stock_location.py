from odoo import fields, models

ZONES = [
    ('raw', "Xomashyo"),
    ('wholesale', "Ulgurji savdo"),
    ('ready', "Tayyor mahsulot"),
    ('remnant', "Qoldiq bo'laklar"),
    ('waste', "Brak / chiqindilar"),
    ('customer', "Buyurtmachi xomashyosi"),
    ('shop', "Do'kon"),
]


class StockLocation(models.Model):
    _inherit = 'stock.location'

    metall_zone = fields.Selection(ZONES, string="Zona", index=True,
                                   help="Ombor zonasi: hujjatlarda standart joylashuvlarni tanlash va hisobotlar uchun")


class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    def _metall_zone_locations(self):
        """{zona: joylashuv} — ombor ichidagi har zonaning birinchi (eng yuqori) joylashuvi."""
        self.ensure_one()
        res = {}
        locs = self.env['stock.location'].search([
            ('id', 'child_of', self.view_location_id.id),
            ('usage', '=', 'internal'),
            ('metall_zone', '!=', False),
        ], order='parent_path')
        for loc in locs:
            res.setdefault(loc.metall_zone, loc)
        return res
