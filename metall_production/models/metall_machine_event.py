from odoo import api, fields, models

from .mrp_workcenter import MACHINE_STATES


class MetallMachineEvent(models.Model):
    """Stanok holat jurnali (TZ 6).

    Manba: Bodor API shlyuzi, tok datchigi, operator terminali yoki ishlab chiqarish buyurtmasi (Shop Floor).
    Buyurtma bo'yicha ishlash = unumli vaqt; buyurtmasiz ishlash = salt yurish;
    to'xtab turish = sababi ko'rsatilgan bekor turish.
    """
    _name = 'metall.machine.event'
    _description = "Stanok holat jurnali"
    _order = 'date_start desc, id desc'
    _rec_name = 'workcenter_id'

    workcenter_id = fields.Many2one('mrp.workcenter', "Stanok", required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', related='workcenter_id.company_id', store=True)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')
    state = fields.Selection([s for s in MACHINE_STATES if s[0] != 'off'], string="Holat", required=True, index=True)
    date_start = fields.Datetime("Boshlandi", required=True, index=True, default=fields.Datetime.now)
    date_end = fields.Datetime("Tugadi", index=True)
    duration_hours = fields.Float("Davomiyligi, soat", compute='_compute_duration', store=True, digits=(12, 3))
    duration_display = fields.Char("Davomiylik", compute='_compute_duration_display')
    reason_id = fields.Many2one('metall.downtime.reason', "To'xtash sababi", index=True)
    reason_category = fields.Selection(related='reason_id.category', store=True, string="Sabab toifasi")
    production_id = fields.Many2one('mrp.production', "Ishlab chiqarish buyurtmasi", index='btree_not_null')
    workorder_id = fields.Many2one('mrp.workorder', "Bosqich (ish)", index='btree_not_null')
    sale_order_id = fields.Many2one('sale.order', "Mijoz buyurtmasi", compute='_compute_sale_order', store=True)
    operator_id = fields.Many2one('res.users', "Operator", default=lambda self: self.env.user)
    source = fields.Selection([
        ('api', "Bodor API (shlyuz)"),
        ('sensor', "Tok datchigi"),
        ('operator', "Operator terminali"),
        ('mes', "Ishlab chiqarish buyurtmasi"),
        ('manual', "Qo'lda"),
    ], string="Manba", default='manual', required=True)
    external_uid = fields.Char("Tashqi ID", copy=False, index='btree_not_null',
                               help="Shlyuz hodisasi identifikatori — qayta yuborilganda dublikat yaratilmaydi")
    program_name = fields.Char("Dastur (NC fayl)")
    cut_time_hours = fields.Float("Kesish vaqti, soat", digits=(12, 3), help="Bodor: lazer haqiqatda kesgan vaqt")
    parts_count = fields.Integer("Detallar soni")
    processed_kg = fields.Float("Qayta ishlangan, kg", digits=(12, 2))
    energy_kwh = fields.Float("Elektr, kVt·soat", digits=(12, 2))
    gas_m3 = fields.Float("Gaz (N₂/O₂), m³", digits=(12, 2))
    cost = fields.Monetary("Xarajat", compute='_compute_cost', store=True,
                           help="Davomiylik × stanok soatlik tannarxi (to'xtab turishda — faqat amortizatsiya)")
    note = fields.Char("Izoh")

    _uid_uniq = models.Constraint('UNIQUE(workcenter_id, external_uid)',
                                  "Bu hodisa allaqachon qabul qilingan (tashqi ID takrorlanmas bo'lishi kerak).")

    @api.depends('date_start', 'date_end')
    def _compute_duration(self):
        for ev in self:
            if ev.date_start and ev.date_end:
                ev.duration_hours = max((ev.date_end - ev.date_start).total_seconds(), 0) / 3600.0
            else:
                ev.duration_hours = 0.0

    @api.depends('duration_hours', 'date_start', 'date_end')
    def _compute_duration_display(self):
        now = fields.Datetime.now()
        for ev in self:
            hours = ev.duration_hours
            if not ev.date_end and ev.date_start:
                hours = (now - ev.date_start).total_seconds() / 3600.0
            h, m = divmod(int(round(hours * 60)), 60)
            ev.duration_display = f"{h} soat {m:02d} daq" if h else f"{m} daq"

    @api.depends('production_id.metall_sale_order_id', 'workorder_id')
    def _compute_sale_order(self):
        for ev in self:
            mo = ev.production_id or ev.workorder_id.production_id
            ev.sale_order_id = mo.metall_sale_order_id

    @api.depends('duration_hours', 'state', 'workcenter_id.costs_hour', 'workcenter_id.metall_cost_depreciation')
    def _compute_cost(self):
        for ev in self:
            wc = ev.workcenter_id
            if ev.state == 'down':
                rate = wc.metall_cost_depreciation
            elif ev.state == 'idle':
                rate = wc.metall_cost_machine  # salt yurish: energiya sarflanadi, mehnat buyurtmaga yozilmaydi
            else:
                rate = wc.costs_hour
            ev.cost = ev.duration_hours * rate
