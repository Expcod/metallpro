from odoo import fields, models


class MetallDowntimeReason(models.Model):
    _name = 'metall.downtime.reason'
    _description = "Stanok to'xtab turish sababi"
    _order = 'sequence, id'

    name = fields.Char("Sabab", required=True)
    code = fields.Char("Kod", help="Shlyuz / datchik yuboradigan kod")
    sequence = fields.Integer(default=10)
    category = fields.Selection([
        ('planned', "Rejali (TO, sozlash)"),
        ('technical', "Texnik nosozlik"),
        ('organizational', "Tashkiliy (material, operator, buyurtma yo'q)"),
        ('external', "Tashqi (elektr, gaz)"),
    ], string="Toifa", required=True, default='organizational')
    color = fields.Integer()
    active = fields.Boolean(default=True)
