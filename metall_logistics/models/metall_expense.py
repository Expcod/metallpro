from odoo import api, fields, models

DIRECTIONS = [
    ('wholesale', "Ulgurji savdo"),
    ('retail', "Chakana savdo"),
    ('production', "Ishlab chiqarish"),
    ('general', "Umumiy (ma'muriy)"),
]


class MetallExpense(models.Model):
    """Operatsion xarajatlar va yoqilg'i (AYoQSh) jurnali — yo'nalishlar bo'yicha (TZ 7)."""
    _name = 'metall.expense'
    _description = "Xarajat / yoqilg'i"
    _order = 'date desc, id desc'

    date = fields.Date("Sana", default=fields.Date.context_today, required=True, index=True)
    name = fields.Char("Tavsif")
    category = fields.Selection([
        ('fuel', "Yoqilg'i (AYoQSh)"),
        ('driver', "Haydovchi haqi"),
        ('road', "Yo'l xarajatlari"),
        ('salary', "Ish haqi"),
        ('rent', "Ijara"),
        ('energy', "Elektr / gaz"),
        ('repair', "Ta'mir va ehtiyot qismlar"),
        ('other', "Boshqa"),
    ], string="Xarajat moddasi", required=True, default='fuel', index=True)
    direction = fields.Selection(DIRECTIONS, string="Yo'nalish", required=True, default='general', index=True)
    fuel_object = fields.Selection([
        ('transport', "Transport"),
        ('machinery', "Texnika (yuklagich, kran)"),
        ('machine', "Stanoklar"),
        ('heating', "Isitish tizimi"),
    ], string="Yoqilg'i iste'molchisi")
    fuel_type = fields.Selection([
        ('diesel', "Dizel"),
        ('petrol', "Benzin AI-92"),
        ('methane', "Metan"),
        ('propane', "Propan"),
        ('gas', "Tabiiy gaz"),
    ], string="Yoqilg'i turi")
    vehicle_id = fields.Many2one('fleet.vehicle', "Transport / texnika")
    workcenter_id = fields.Many2one('mrp.workcenter', "Stanok")
    liters = fields.Float("Miqdor (l / m³)", digits=(12, 2))
    price_unit = fields.Float("Narx, birlik", digits=(12, 0))
    amount = fields.Monetary("Summa", compute='_compute_amount', store=True, readonly=False)
    partner_id = fields.Many2one('res.partner', "Yetkazib beruvchi")
    trip_id = fields.Many2one('metall.trip', "Qatnov", index='btree_not_null', ondelete='cascade')
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')

    @api.depends('liters', 'price_unit', 'category')
    def _compute_amount(self):
        for rec in self:
            if rec.category == 'fuel' and rec.liters and rec.price_unit:
                rec.amount = rec.liters * rec.price_unit
            else:
                rec.amount = rec.amount

    @api.onchange('fuel_object')
    def _onchange_fuel_object(self):
        if self.fuel_object in ('machine', 'heating'):
            self.direction = 'production' if self.fuel_object == 'machine' else self.direction
