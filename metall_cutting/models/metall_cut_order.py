from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero, float_round

KG_DIGITS = 3


def _kg_of(product, product_qty):
    """Asosiy birlikdagi miqdorni kg ga o'tkazish."""
    tmpl = product.product_tmpl_id
    if tmpl.metall_is_kg:
        return product_qty
    return product_qty * (tmpl.kg_per_piece or product.weight or 0.0)


class MetallCutOrder(models.Model):
    _name = 'metall.cut.order'
    _description = "Bichish hujjati"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char("Raqam", default="/", copy=False, readonly=True, tracking=True)
    date = fields.Datetime("Sana", default=fields.Datetime.now, required=True, tracking=True)
    state = fields.Selection([
        ('draft', "Qoralama"),
        ('done', "Bajarildi"),
        ('cancel', "Bekor qilindi"),
    ], default='draft', string="Holat", tracking=True, copy=False)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    sale_order_id = fields.Many2one('sale.order', "Mijoz buyurtmasi", tracking=True, check_company=True)
    partner_id = fields.Many2one('res.partner', "Mijoz", related='sale_order_id.partner_id', store=True)
    workcenter_id = fields.Many2one('mrp.workcenter', "Stanok", tracking=True, check_company=True)
    user_id = fields.Many2one('res.users', "Mas'ul", default=lambda self: self.env.user, tracking=True)
    program_name = fields.Char("Bichish dasturi / fayl", help="Nesting dasturidagi fayl nomi (masalan Bodor CypCut)")
    cut_file = fields.Binary("Bichish fayli", attachment=True)
    cut_file_name = fields.Char()
    note = fields.Html("Izoh")

    warehouse_id = fields.Many2one('stock.warehouse', "Ombor", required=True, check_company=True,
                                   default=lambda self: self.env['stock.warehouse'].search(
                                       [('company_id', '=', self.env.company.id)], limit=1))
    location_src_id = fields.Many2one('stock.location', "Xomashyo joylashuvi", required=True, check_company=True,
                                      domain="[('usage', '=', 'internal')]")
    location_dest_id = fields.Many2one('stock.location', "Tayyor buyumlar joylashuvi", required=True,
                                       check_company=True, domain="[('usage', '=', 'internal')]")
    location_remnant_id = fields.Many2one('stock.location', "Qoldiqlar joylashuvi", required=True,
                                          check_company=True, domain="[('usage', '=', 'internal')]")
    location_waste_id = fields.Many2one('stock.location', "Chiqindi joylashuvi", required=True,
                                        check_company=True, domain="[('usage', '=', 'internal')]")

    input_ids = fields.One2many('metall.cut.input', 'cut_order_id', "Kirim materiali", copy=True)
    output_ids = fields.One2many('metall.cut.output', 'cut_order_id', "Natija", copy=True)
    move_ids = fields.One2many('stock.move', 'metall_cut_order_id', "Ombor harakatlari", readonly=True)
    move_count = fields.Integer(compute='_compute_move_count')

    input_kg = fields.Float("Kirim, kg", digits=(16, KG_DIGITS), compute='_compute_totals', store=True)
    product_kg = fields.Float("Buyumlar, kg", digits=(16, KG_DIGITS), compute='_compute_totals', store=True)
    remnant_kg = fields.Float("Qoldiq, kg", digits=(16, KG_DIGITS), compute='_compute_totals', store=True)
    waste_kg = fields.Float("Chiqindi, kg", digits=(16, KG_DIGITS), compute='_compute_totals', store=True)
    defect_kg = fields.Float("Brak, kg", digits=(16, KG_DIGITS), compute='_compute_totals', store=True)
    balance_kg = fields.Float("Hisobga olinmagan, kg", digits=(16, KG_DIGITS), compute='_compute_totals', store=True,
                              help="Kirim − (buyumlar + qoldiq + chiqindi + brak). Tasdiqlashda chiqindiga qo'shiladi.")
    yield_pct = fields.Float("Chiqish (buyum), %", digits=(5, 1), compute='_compute_totals', store=True,
                             aggregator='avg')
    waste_pct = fields.Float("Chiqindi + brak, %", digits=(5, 1), compute='_compute_totals', store=True,
                             aggregator='avg')
    balance_html = fields.Html("Og'irlik balansi", compute='_compute_balance_html', sanitize=False)
    input_value = fields.Monetary("Material tannarxi", compute='_compute_values', store=True)
    product_value = fields.Monetary("Buyumlar tannarxi", compute='_compute_values', store=True)
    remnant_value = fields.Monetary("Qoldiq qiymati", compute='_compute_values', store=True)
    waste_value = fields.Monetary("Chiqindi (lom) qiymati", compute='_compute_values', store=True)
    defect_value = fields.Monetary("Brak zarari", compute='_compute_values', store=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                vals['name'] = self.env['ir.sequence'].next_by_code('metall.cut.order') or '/'
        return super().create(vals_list)

    @api.onchange('warehouse_id')
    def _onchange_warehouse_id(self):
        if self.warehouse_id:
            locs = self.warehouse_id._metall_zone_locations()
            self.location_src_id = locs.get('raw') or self.warehouse_id.lot_stock_id
            self.location_dest_id = locs.get('ready') or self.warehouse_id.lot_stock_id
            self.location_remnant_id = locs.get('remnant') or locs.get('raw') or self.warehouse_id.lot_stock_id
            self.location_waste_id = locs.get('waste') or self.warehouse_id.lot_stock_id

    @api.depends('move_ids')
    def _compute_move_count(self):
        for rec in self:
            rec.move_count = len(rec.move_ids)

    @api.depends('input_ids.qty_kg', 'output_ids.qty_kg', 'output_ids.output_type')
    def _compute_totals(self):
        for rec in self:
            rec.input_kg = sum(rec.input_ids.mapped('qty_kg'))
            by_type = {t: 0.0 for t in ('product', 'remnant', 'waste', 'defect')}
            for line in rec.output_ids:
                by_type[line.output_type] += line.qty_kg
            rec.product_kg = by_type['product']
            rec.remnant_kg = by_type['remnant']
            rec.waste_kg = by_type['waste']
            rec.defect_kg = by_type['defect']
            rec.balance_kg = float_round(rec.input_kg - sum(by_type.values()), KG_DIGITS)
            rec.yield_pct = rec.product_kg / rec.input_kg * 100 if rec.input_kg else 0.0
            rec.waste_pct = (rec.waste_kg + rec.defect_kg + max(rec.balance_kg, 0)) / rec.input_kg * 100 \
                if rec.input_kg else 0.0

    @api.depends('input_kg', 'product_kg', 'remnant_kg', 'waste_kg', 'defect_kg', 'balance_kg')
    def _compute_balance_html(self):
        parts = [
            ('product_kg', "Buyumlar", '#2e9d5b'),
            ('remnant_kg', "Qoldiq", '#2f7fc1'),
            ('waste_kg', "Chiqindi", '#e8833a'),
            ('defect_kg', "Brak", '#d64545'),
        ]
        for rec in self:
            total = rec.input_kg
            if not total:
                rec.balance_html = False
                continue
            segs, legend = [], []
            items = [(getattr(rec, f), label, color) for f, label, color in parts]
            if rec.balance_kg > 0:
                items.append((rec.balance_kg, "Hisobga olinmagan", '#9aa5b1'))
            for kg, label, color in items:
                if kg <= 0:
                    continue
                pct = kg / total * 100
                segs.append(f'<div title="{label}: {kg:,.1f} kg" style="width:{pct:.2f}%;background:{color};'
                            f'color:#fff;font-size:11px;line-height:22px;text-align:center;overflow:hidden;'
                            f'white-space:nowrap">{pct:.1f}%</div>')
                legend.append(f'<span style="margin-right:14px;white-space:nowrap"><span style="display:inline-block;'
                              f'width:10px;height:10px;border-radius:2px;background:{color};margin-right:5px"></span>'
                              f'{label}: <b>{kg:,.1f} kg</b></span>')
            rec.balance_html = (
                '<div style="display:flex;height:22px;border-radius:6px;overflow:hidden;'
                'background:#eef1f4;margin:4px 0 8px">' + ''.join(segs) + '</div>'
                '<div style="font-size:12px">' + ''.join(legend) + '</div>')

    @api.depends('input_ids.value', 'output_ids.value', 'output_ids.output_type')
    def _compute_values(self):
        for rec in self:
            rec.input_value = sum(rec.input_ids.mapped('value'))
            vals = {t: 0.0 for t in ('product', 'remnant', 'waste', 'defect')}
            for line in rec.output_ids:
                vals[line.output_type] += line.value
            rec.product_value = vals['product']
            rec.remnant_value = vals['remnant']
            rec.waste_value = vals['waste']
            rec.defect_value = vals['defect']

    # ------------------------------------------------------------------ actions
    def action_view_moves(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Ombor harakatlari"),
            'res_model': 'stock.move',
            'view_mode': 'list,form',
            'domain': [('metall_cut_order_id', '=', self.id)],
        }

    def action_cancel(self):
        for rec in self:
            if rec.state == 'done':
                raise UserError(self.env._("Bajarilgan bichish hujjatini bekor qilib bo'lmaydi — teskari hujjat bilan to'g'rilang."))
        self.state = 'cancel'

    def action_draft(self):
        self.filtered(lambda r: r.state == 'cancel').state = 'draft'

    def _get_waste_product(self):
        product = self.env.ref('metall_cutting.product_metallolom_tmpl', raise_if_not_found=False).product_variant_id
        if not product:
            raise UserError(self.env._("«Metallolom» mahsuloti topilmadi."))
        return product

    def _check_before_done(self):
        for rec in self:
            if not rec.input_ids:
                raise UserError(self.env._("Kirim materialini kiriting."))
            if not rec.output_ids.filtered(lambda l: l.output_type in ('product', 'remnant')):
                raise UserError(self.env._("Kamida bitta tayyor buyum yoki qoldiq qatori bo'lishi kerak."))
            if float_compare(rec.balance_kg, 0.0, precision_digits=KG_DIGITS) < 0:
                raise UserError(self.env._(
                    "Natija og'irligi kirimdan %(diff).3f kg ko'p. Kirim — %(inp).3f kg, natija — %(out).3f kg. "
                    "Miqdorlarni tekshiring.", diff=-rec.balance_kg, inp=rec.input_kg,
                    out=rec.input_kg - rec.balance_kg))
            for line in rec.input_ids:
                if line.product_id.tracking and not line.lot_id:
                    raise UserError(self.env._("«%s» uchun partiya / qoldiq bo'lagini tanlang.", line.product_id.display_name))
            for line in rec.output_ids.filtered(lambda l: l.output_type == 'remnant'):
                if not line.length:
                    raise UserError(self.env._("Qoldiq qatorida uzunlik (va list uchun kenglik) majburiy."))

    def action_done(self):
        self._check_before_done()
        for rec in self:
            rec._action_done_one()
        return True

    def _production_location(self):
        self.ensure_one()
        loc = self.env['stock.location'].search([
            ('usage', '=', 'production'), ('company_id', 'in', [self.company_id.id, False])], limit=1)
        if not loc:
            raise UserError(self.env._("Ishlab chiqarish (virtual) joylashuvi topilmadi."))
        return loc

    def _action_done_one(self):
        self.ensure_one()
        prod_loc = self._production_location()
        Move = self.env['stock.move'].sudo()

        # 1) Hisobga olinmagan og'irlik → texnologik chiqindi
        if float_compare(self.balance_kg, 0.0, precision_digits=KG_DIGITS) > 0:
            reason = self.env.ref('metall_cutting.scrap_reason_tech', raise_if_not_found=False)
            self.env['metall.cut.output'].create({
                'cut_order_id': self.id,
                'output_type': 'waste',
                'product_id': self._get_waste_product().id,
                'product_uom_qty': self.balance_kg,
                'scrap_reason_ids': [(6, 0, reason.ids)] if reason else False,
                'auto_created': True,
            })

        # 2) Kirim materialini hisobdan chiqarish (FIFO)
        in_moves = Move
        for line in self.input_ids:
            move = Move.create({
                'product_id': line.product_id.id,
                'product_uom_qty': line.product_uom_qty,
                'uom_id': line.uom_id.id,
                'location_id': self.location_src_id.id,
                'location_dest_id': prod_loc.id,
                'company_id': self.company_id.id,
                'origin': self.name,
                'reference': self.name,
                'metall_cut_order_id': self.id,
                'description_picking': self.env._("Bichish: %s", self.name),
            })
            move._action_confirm()
            move.write({'move_line_ids': [(5, 0, 0), (0, 0, {
                'product_id': line.product_id.id,
                'lot_id': line.lot_id.id or False,
                'quantity': line.product_uom_qty,
                'uom_id': line.uom_id.id,
                'location_id': line.lot_id and line._lot_location().id or self.location_src_id.id,
                'location_dest_id': prod_loc.id,
            })]})
            move.picked = True
            line.move_id = move
            in_moves |= move
        in_moves._action_done()
        for line in self.input_ids:
            line.value = abs(line.move_id.value)

        # 3) Tannarxni taqsimlash
        self._allocate_cost()

        # 4) Natijalarni kirim qilish
        out_moves = Move
        scrap_moves = Move
        for line in self.output_ids:
            if line.output_type == 'defect':
                dest = self.company_id.scrap_location_id or prod_loc
            elif line.output_type == 'remnant':
                dest = self.location_remnant_id
            elif line.output_type == 'waste':
                dest = self.location_waste_id
            else:
                dest = self.location_dest_id
            product = line.product_id
            lot = False
            if line.output_type == 'remnant':
                lot = self.env['stock.lot'].create({
                    'name': self.env['ir.sequence'].next_by_code('metall.remnant.lot') or self.name,
                    'product_id': product.id,
                    'company_id': self.company_id.id,
                    'metall_is_remnant': True,
                    'remnant_length': line.length,
                    'remnant_width': line.width,
                    'remnant_source': self.name,
                })
                line.lot_id = lot
            move = Move.create({
                'product_id': product.id,
                'product_uom_qty': line.product_uom_qty,
                'uom_id': line.uom_id.id,
                'location_id': prod_loc.id,
                'location_dest_id': dest.id,
                'company_id': self.company_id.id,
                'origin': self.name,
                'reference': self.name,
                'metall_cut_order_id': self.id,
                'metall_cut_output_id': line.id,
                'scrap_reason_tag_ids': [(6, 0, line.scrap_reason_ids.ids)],
                'description_picking': line.name or product.display_name,
            })
            move._action_confirm()
            move.write({'move_line_ids': [(5, 0, 0), (0, 0, {
                'product_id': product.id,
                'lot_id': lot.id if lot else False,
                'quantity': line.product_uom_qty,
                'uom_id': line.uom_id.id,
                'location_id': prod_loc.id,
                'location_dest_id': dest.id,
            })]})
            move.picked = True
            line.move_id = move
            if line.output_type == 'defect':
                scrap_moves |= move
            else:
                out_moves |= move
        out_moves._action_done()
        if scrap_moves:
            scrap_moves.write({'is_scrap': True})
            scrap_moves._action_done()
        self.write({'state': 'done'})
        self.message_post(body=self.env._(
            "Bichish bajarildi: kirim %(inp).1f kg, buyumlar %(prod).1f kg (%(y).1f%%), qoldiq %(rem).1f kg, "
            "chiqindi %(w).1f kg, brak %(d).1f kg.",
            inp=self.input_kg, prod=self.product_kg, y=self.yield_pct, rem=self.remnant_kg,
            w=self.waste_kg, d=self.defect_kg))

    def _allocate_cost(self):
        """Tannarx taqsimoti:
        * qoldiq — kirim materialining o'rtacha 1 kg tannarxida (xuddi shu material);
        * chiqindi — metallolom tannarxida (qaytariladigan qiymat);
        * qolgan summa buyumlar va brak o'rtasida og'irlik bo'yicha; brak ulushi — zarar.
        Yaxlitlash farqi eng og'ir buyum qatoriga qo'shiladi — jami doimo kirimga teng.
        """
        self.ensure_one()
        currency = self.currency_id
        total = sum(self.input_ids.mapped('value'))
        input_kg = sum(self.input_ids.mapped('qty_kg'))
        cost_per_kg = total / input_kg if input_kg else 0.0
        remaining = total
        for line in self.output_ids.filtered(lambda l: l.output_type == 'remnant'):
            line.value = currency.round(line.qty_kg * cost_per_kg)
            remaining -= line.value
        for line in self.output_ids.filtered(lambda l: l.output_type == 'waste'):
            lom_price = line.product_id.standard_price
            line.value = currency.round(min(line.qty_kg * lom_price, max(remaining, 0.0)))
            remaining -= line.value
        bearing = self.output_ids.filtered(lambda l: l.output_type in ('product', 'defect'))
        bearing_kg = sum(bearing.mapped('qty_kg'))
        allocated = 0.0
        for line in bearing:
            line.value = currency.round(remaining * line.qty_kg / bearing_kg) if bearing_kg else 0.0
            allocated += line.value
        diff = currency.round(remaining - allocated)
        if bearing and not float_is_zero(diff, precision_rounding=currency.rounding):
            heaviest = bearing.filtered(lambda l: l.output_type == 'product').sorted('qty_kg', reverse=True)[:1] \
                or bearing.sorted('qty_kg', reverse=True)[:1]
            heaviest.value += diff


class MetallCutInput(models.Model):
    _name = 'metall.cut.input'
    _description = "Bichish: kirim materiali"

    cut_order_id = fields.Many2one('metall.cut.order', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='cut_order_id.company_id', store=True)
    currency_id = fields.Many2one(related='cut_order_id.currency_id')
    product_id = fields.Many2one('product.product', "Material", required=True,
                                 domain="[('is_storable', '=', True)]")
    tracking = fields.Selection(related='product_id.tracking')
    lot_id = fields.Many2one('stock.lot', "Qoldiq bo'lagi / partiya", domain="[('product_id', '=', product_id)]")
    allowed_uom_ids = fields.Many2many('uom.uom', compute='_compute_allowed_uom_ids')
    uom_id = fields.Many2one('uom.uom', "Birlik", required=True, domain="[('id', 'in', allowed_uom_ids)]",
                             compute='_compute_uom_id', store=True, readonly=False, precompute=True)
    product_uom_qty = fields.Float("Miqdor", digits='Product Unit', default=1.0, required=True)
    product_qty = fields.Float("Miqdor (asosiy birlik)", digits=(16, KG_DIGITS), compute='_compute_qty', store=True)
    qty_kg = fields.Float("kg", digits=(16, KG_DIGITS), compute='_compute_qty', store=True)
    move_id = fields.Many2one('stock.move', readonly=True, copy=False)
    value = fields.Monetary("Tannarx (FIFO)", readonly=True, copy=False)
    unit_cost_kg = fields.Monetary("1 kg tannarxi", compute='_compute_unit_cost')

    @api.depends('product_id')
    def _compute_allowed_uom_ids(self):
        for line in self:
            line.allowed_uom_ids = line.product_id._get_available_uoms() if line.product_id else False

    @api.depends('product_id', 'lot_id')
    def _compute_uom_id(self):
        for line in self:
            if not line.product_id:
                continue
            tmpl = line.product_id.product_tmpl_id
            pcs = tmpl.metall_uom_ids.filtered(lambda u: u.metall_kind == 'pcs' and u.active)[:1]
            if line.lot_id or not pcs:
                line.uom_id = line.product_id.uom_id
            else:
                line.uom_id = pcs

    @api.onchange('lot_id')
    def _onchange_lot_id(self):
        if self.lot_id and self.lot_id.product_qty:
            self.uom_id = self.product_id.uom_id
            self.product_uom_qty = self.lot_id.product_qty

    @api.depends('product_id', 'uom_id', 'product_uom_qty')
    def _compute_qty(self):
        for line in self:
            if not line.product_id or not line.uom_id:
                line.product_qty = line.qty_kg = 0.0
                continue
            line.product_qty = line.uom_id._compute_quantity(line.product_uom_qty, line.product_id.uom_id, round=False)
            line.qty_kg = _kg_of(line.product_id, line.product_qty)

    @api.depends('value', 'qty_kg')
    def _compute_unit_cost(self):
        for line in self:
            line.unit_cost_kg = line.value / line.qty_kg if line.qty_kg else 0.0

    def _lot_location(self):
        self.ensure_one()
        quant = self.env['stock.quant'].search([
            ('lot_id', '=', self.lot_id.id), ('quantity', '>', 0),
            ('location_id', 'child_of', self.cut_order_id.warehouse_id.view_location_id.id)], limit=1)
        return quant.location_id or self.cut_order_id.location_src_id


class MetallCutOutput(models.Model):
    _name = 'metall.cut.output'
    _description = "Bichish: natija"
    _order = 'cut_order_id, sequence, id'

    cut_order_id = fields.Many2one('metall.cut.order', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(related='cut_order_id.company_id', store=True)
    currency_id = fields.Many2one(related='cut_order_id.currency_id')
    state = fields.Selection(related='cut_order_id.state')
    date = fields.Datetime(related='cut_order_id.date', store=True)
    output_type = fields.Selection([
        ('product', "Tayyor buyum"),
        ('remnant', "Foydalanishga yaroqli qoldiq"),
        ('waste', "Chiqindi (lom)"),
        ('defect', "Brak"),
    ], string="Turi", required=True, default='product')
    name = fields.Char("Tavsif")
    product_id = fields.Many2one('product.product', "Mahsulot", compute='_compute_product_id', store=True,
                                 readonly=False, precompute=True)
    allowed_uom_ids = fields.Many2many('uom.uom', compute='_compute_allowed_uom_ids')
    uom_id = fields.Many2one('uom.uom', "Birlik", domain="[('id', 'in', allowed_uom_ids)]",
                             compute='_compute_uom_id', store=True, readonly=False, precompute=True)
    product_uom_qty = fields.Float("Miqdor", digits='Product Unit', default=1.0)
    product_qty = fields.Float("Miqdor (asosiy birlik)", digits=(16, KG_DIGITS), compute='_compute_qty', store=True)
    qty_kg = fields.Float("kg", digits=(16, KG_DIGITS), compute='_compute_qty', store=True)
    length = fields.Float("Uzunlik, mm", digits=(10, 1))
    width = fields.Float("Kenglik, mm", digits=(10, 1))
    scrap_reason_ids = fields.Many2many('stock.scrap.reason.tag', string="Sabab")
    lot_id = fields.Many2one('stock.lot', "Qoldiq partiyasi", readonly=True, copy=False)
    move_id = fields.Many2one('stock.move', readonly=True, copy=False)
    value = fields.Monetary("Taqsimlangan tannarx", readonly=True, copy=False)
    unit_cost = fields.Monetary("Birlik tannarxi", compute='_compute_unit_cost')
    auto_created = fields.Boolean(readonly=True, copy=False)

    @api.depends('output_type', 'cut_order_id.input_ids.product_id')
    def _compute_product_id(self):
        lom = self.env.ref('metall_cutting.product_metallolom_tmpl', raise_if_not_found=False)
        for line in self:
            src = line.cut_order_id.input_ids[:1].product_id
            if line.output_type == 'waste':
                line.product_id = lom.product_variant_id if lom else False
            elif line.output_type == 'remnant':
                tmpl = src.product_tmpl_id
                line.product_id = (src if tmpl.metall_remnant_of_id else tmpl.metall_remnant_product_id) if src else False
            else:
                line.product_id = line.product_id

    @api.model_create_multi
    def create(self, vals_list):
        orders = self.env['metall.cut.order'].browse([v.get('cut_order_id') for v in vals_list if v.get('cut_order_id')])
        for vals in vals_list:
            if vals.get('output_type') == 'remnant' and not vals.get('product_id') and vals.get('cut_order_id'):
                src = orders.browse(vals['cut_order_id']).input_ids[:1].product_id
                if src:
                    vals['product_id'] = src.product_tmpl_id._metall_get_remnant_product().id
        return super().create(vals_list)

    def _source_template(self):
        self.ensure_one()
        if self.product_id:
            return self.product_id.product_tmpl_id
        return self.cut_order_id.input_ids[:1].product_id.product_tmpl_id

    @api.depends('product_id')
    def _compute_allowed_uom_ids(self):
        for line in self:
            line.allowed_uom_ids = line.product_id._get_available_uoms() if line.product_id else False

    @api.depends('product_id', 'output_type')
    def _compute_uom_id(self):
        for line in self:
            if not line.product_id:
                continue
            if line.output_type in ('remnant', 'waste'):
                line.uom_id = line.product_id.uom_id
            else:
                pcs = line.product_id.product_tmpl_id.metall_uom_ids.filtered(
                    lambda u: u.metall_kind == 'pcs' and u.active)[:1]
                line.uom_id = pcs or line.product_id.uom_id

    @api.onchange('length', 'width', 'output_type')
    def _onchange_remnant_size(self):
        if self.output_type == 'remnant' and self.length:
            tmpl = self._source_template()
            if tmpl.metall_shape == 'sheet' and self.width:
                self.product_uom_qty = round(self.length * self.width / 1e6 * tmpl.kg_per_m2, 3)
            elif tmpl.metall_shape == 'long':
                self.product_uom_qty = round(self.length / 1000.0 * tmpl.kg_per_m, 3)

    @api.depends('product_id', 'uom_id', 'product_uom_qty', 'output_type')
    def _compute_qty(self):
        for line in self:
            if not line.product_id or not line.uom_id:
                # qoldiq/chiqindi qatori hali saqlanmagan bo'lsa miqdor kg da
                kg = line.product_uom_qty if line.output_type in ('remnant', 'waste') else 0.0
                line.product_qty = line.qty_kg = kg
                continue
            line.product_qty = line.uom_id._compute_quantity(line.product_uom_qty, line.product_id.uom_id, round=False)
            line.qty_kg = _kg_of(line.product_id, line.product_qty)

    @api.depends('value', 'product_uom_qty')
    def _compute_unit_cost(self):
        for line in self:
            line.unit_cost = line.value / line.product_uom_qty if line.product_uom_qty else 0.0
