from odoo import fields, models


class MetallGrade(models.Model):
    _name = 'metall.grade'
    _description = "Metall markasi"
    _order = 'sequence, name'

    name = fields.Char("Marka", required=True)
    sequence = fields.Integer(default=10)
    density = fields.Float("Zichlik, g/sm³", default=7.85, digits=(6, 3),
                           help="Nazariy og'irlikni hisoblash uchun. Uglerodli po'lat — 7.85, zanglamas — 7.93")
    standard = fields.Char("Standart (GOST/ISO)")
    note = fields.Char("Izoh")
    active = fields.Boolean(default=True)

    _name_uniq = models.Constraint('UNIQUE(name)', "Bu marka allaqachon mavjud.")
