from odoo import api, fields, models


class MetallWasteEntry(models.Model):
    """Har bir bosqichdan keyingi chiqindi va brak (operator terminalidan yoki qo'lda)."""
    _name = 'metall.waste.entry'
    _description = "Bosqich chiqindisi / braki"
    _order = 'date desc, id desc'

    date = fields.Datetime("Sana", default=fields.Datetime.now, required=True, index=True)
    entry_type = fields.Selection([
        ('waste', "Texnologik chiqindi"),
        ('defect', "Brak"),
    ], string="Turi", required=True, default='waste')
    workorder_id = fields.Many2one('mrp.workorder', "Bosqich", index=True)
    production_id = fields.Many2one('mrp.production', "Ishlab chiqarish buyurtmasi", index=True,
                                    compute='_compute_production', store=True, readonly=False)
    workcenter_id = fields.Many2one('mrp.workcenter', "Stanok", compute='_compute_production', store=True,
                                    readonly=False)
    sale_order_id = fields.Many2one('sale.order', "Mijoz buyurtmasi", compute='_compute_sale_order', store=True)
    product_id = fields.Many2one('product.product', "Material / buyum")
    qty_kg = fields.Float("Og'irlik, kg", digits=(12, 3), required=True)
    defect_qty = fields.Float("Brak, dona", digits=(12, 2))
    reason_id = fields.Many2one('stock.scrap.reason.tag', "Sabab")
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')
    value = fields.Monetary("Qiymati", compute='_compute_value', store=True,
                            help="Material o'rtacha 1 kg tannarxi bo'yicha")
    operator_id = fields.Many2one('res.users', "Operator", default=lambda self: self.env.user)
    note = fields.Char("Izoh")

    @api.depends('workorder_id')
    def _compute_production(self):
        for rec in self:
            if rec.workorder_id:
                rec.production_id = rec.workorder_id.production_id
                rec.workcenter_id = rec.workorder_id.workcenter_id
            else:
                rec.production_id = rec.production_id
                rec.workcenter_id = rec.workcenter_id

    @api.depends('production_id.metall_sale_order_id')
    def _compute_sale_order(self):
        for rec in self:
            rec.sale_order_id = rec.production_id.metall_sale_order_id

    @api.depends('qty_kg', 'product_id', 'production_id')
    def _compute_value(self):
        for rec in self:
            product = rec.product_id
            if not product and rec.production_id:
                product = rec.production_id.move_raw_ids[:1].product_id
            price = product.standard_price if product else 0.0
            rec.value = rec.qty_kg * price if product and product.product_tmpl_id.metall_is_kg else 0.0
