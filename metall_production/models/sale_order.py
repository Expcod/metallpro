from odoo import api, fields, models
from odoo.exceptions import UserError

ORDER_TYPES = [
    ('wholesale', "Ulgurji savdo"),
    ('retail', "Chakana savdo"),
    ('production', "Buyurtma asosida ishlab chiqarish"),
]

PLANFACT_ROWS = [
    ('material', "Material (metall)"),
    ('goods', "Tovar tannarxi (ombordan)"),
    ('machine', "Stanok vaqti"),
    ('labour', "Mehnat"),
    ('other', "Boshqa materiallar"),
    ('logistics', "Logistika"),
    ('overhead', "Umumiy xarajatlar"),
]


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    metall_order_type = fields.Selection(ORDER_TYPES, string="Yo'nalish", default='wholesale', required=True,
                                         tracking=True, index=True)
    metall_agreement_state = fields.Selection([
        ('none', "Kalkulyatsiya qilinmagan"),
        ('calc', "Kalkulyatsiya tayyor"),
        ('agreed', "Mijoz bilan kelishilgan"),
    ], string="Kelishuv holati", default='none', tracking=True, copy=False)
    metall_agreed_date = fields.Datetime("Kelishilgan sana", readonly=True, copy=False)
    metall_agreed_by = fields.Many2one('res.users', "Kim kelishdi", readonly=True, copy=False)
    metall_spec_ids = fields.One2many('metall.order.spec', 'order_id', "Spetsifikatsiya", copy=True)
    metall_drawing_ids = fields.Many2many('ir.attachment', 'metall_sale_drawing_rel', 'order_id', 'attachment_id',
                                          string="Chizmalar va bichish fayllari")
    metall_overhead_pct = fields.Float("Umumiy xarajatlar, %", default=5.0, digits=(5, 1))
    metall_margin_target_pct = fields.Float("Maqsadli marja, %", default=25.0, digits=(5, 1))
    metall_plan_logistics = fields.Monetary("Rejali logistika")
    metall_cut_order_ids = fields.One2many('metall.cut.order', 'sale_order_id', "Bichish hujjatlari")
    metall_waste_ids = fields.One2many('metall.waste.entry', 'sale_order_id', "Chiqindi va brak")
    metall_machine_event_ids = fields.One2many('metall.machine.event', 'sale_order_id', "Stanok vaqti")

    # ---------------- Reja
    plan_material = fields.Monetary("Reja: material", compute='_compute_plan', store=True)
    plan_machine = fields.Monetary("Reja: stanok", compute='_compute_plan', store=True)
    plan_labour = fields.Monetary("Reja: mehnat", compute='_compute_plan', store=True)
    plan_other = fields.Monetary("Reja: boshqa materiallar", compute='_compute_plan', store=True)
    plan_logistics = fields.Monetary("Reja: logistika", compute='_compute_plan', store=True)
    plan_overhead = fields.Monetary("Reja: umumiy xarajatlar", compute='_compute_plan', store=True)
    plan_total = fields.Monetary("Reja: tannarx", compute='_compute_plan', store=True)
    plan_revenue = fields.Monetary("Reja: tushum", compute='_compute_plan', store=True)
    plan_margin = fields.Monetary("Reja: foyda", compute='_compute_plan', store=True)
    plan_margin_pct = fields.Float("Reja: marja, %", compute='_compute_plan', store=True, digits=(5, 1),
                                   aggregator='avg')
    plan_material_kg = fields.Float("Reja: material, kg", compute='_compute_plan', store=True, digits=(12, 1))
    plan_waste_kg = fields.Float("Reja: chiqindi, kg", compute='_compute_plan', store=True, digits=(12, 1))
    plan_machine_hours = fields.Float("Reja: stanok, soat", compute='_compute_plan', store=True, digits=(12, 2))

    # ---------------- Fakt (hodisalar bo'yicha qayta hisoblanadi)
    fact_material = fields.Monetary("Fakt: material", readonly=True, copy=False)
    fact_goods = fields.Monetary("Fakt: tovar tannarxi", readonly=True, copy=False)
    fact_machine = fields.Monetary("Fakt: stanok", readonly=True, copy=False)
    fact_labour = fields.Monetary("Fakt: mehnat", readonly=True, copy=False)
    fact_other = fields.Monetary("Fakt: boshqa materiallar", readonly=True, copy=False)
    fact_logistics = fields.Monetary("Fakt: logistika", readonly=True, copy=False)
    fact_overhead = fields.Monetary("Fakt: umumiy xarajatlar", readonly=True, copy=False)
    fact_total = fields.Monetary("Fakt: tannarx", readonly=True, copy=False)
    fact_revenue = fields.Monetary("Fakt: tushum", readonly=True, copy=False)
    fact_margin = fields.Monetary("Fakt: foyda", readonly=True, copy=False)
    fact_margin_pct = fields.Float("Fakt: marja, %", readonly=True, copy=False, digits=(5, 1), aggregator='avg')
    fact_material_kg = fields.Float("Fakt: material, kg", readonly=True, copy=False, digits=(12, 1))
    fact_waste_kg = fields.Float("Fakt: chiqindi, kg", readonly=True, copy=False, digits=(12, 1))
    fact_machine_hours = fields.Float("Fakt: stanok, soat", readonly=True, copy=False, digits=(12, 2))
    fact_delivered_kg = fields.Float("Yetkazilgan, kg", readonly=True, copy=False, digits=(12, 1))
    fact_updated = fields.Datetime("Fakt yangilangan", readonly=True, copy=False)
    metall_planfact_html = fields.Html("Reja / fakt", compute='_compute_planfact_html', sanitize=False)

    # ------------------------------------------------------------------ plan
    @api.depends('metall_spec_ids.material_cost', 'metall_spec_ids.machine_cost', 'metall_spec_ids.labour_cost',
                 'metall_spec_ids.other_cost', 'metall_spec_ids.logistics_cost', 'metall_spec_ids.overhead_cost',
                 'metall_spec_ids.total_cost', 'metall_spec_ids.revenue', 'metall_spec_ids.gross_kg_total',
                 'metall_spec_ids.waste_kg_total', 'metall_spec_ids.machine_minutes', 'amount_untaxed',
                 'metall_order_type')
    def _compute_plan(self):
        for so in self:
            specs = so.metall_spec_ids
            so.plan_material = sum(specs.mapped('material_cost'))
            so.plan_machine = sum(specs.mapped('machine_cost'))
            so.plan_labour = sum(specs.mapped('labour_cost'))
            so.plan_other = sum(specs.mapped('other_cost'))
            so.plan_logistics = sum(specs.mapped('logistics_cost'))
            so.plan_overhead = sum(specs.mapped('overhead_cost'))
            so.plan_total = sum(specs.mapped('total_cost'))
            so.plan_revenue = sum(specs.mapped('revenue')) if specs else 0.0
            so.plan_margin = so.plan_revenue - so.plan_total
            so.plan_margin_pct = so.plan_margin / so.plan_revenue * 100 if so.plan_revenue else 0.0
            so.plan_material_kg = sum(specs.mapped('gross_kg_total'))
            so.plan_waste_kg = sum(specs.mapped('waste_kg_total'))
            so.plan_machine_hours = sum(specs.mapped('machine_minutes')) / 60.0

    # ------------------------------------------------------------------ fact
    def _metall_fact_logistics(self):
        """Qatnovlardan taqsimlangan logistika xarajati (metall_logistics moduli kengaytiradi)."""
        self.ensure_one()
        return 0.0

    def action_metall_compute_fact(self):
        for so in self:
            so._metall_compute_fact()
        return True

    def _metall_compute_fact(self):
        self.ensure_one()
        so = self.sudo()
        mos = so.mrp_production_ids.filtered(lambda m: m.state != 'cancel')
        mo_products = mos.product_id
        raw_moves = mos.move_raw_ids.filtered(lambda m: m.state == 'done')
        material = sum(abs(m.value) for m in raw_moves)
        material_kg = 0.0
        for m in raw_moves:
            tmpl = m.product_id.product_tmpl_id
            qty = m.quantity_product_uom if 'quantity_product_uom' in m._fields else m.product_qty
            material_kg += qty if tmpl.metall_is_kg else qty * (tmpl.kg_per_piece or 0.0)
        wos = mos.workorder_ids
        machine = sum(wos.mapped('metall_machine_cost'))
        labour = sum(wos.mapped('metall_labour_cost'))
        machine_hours = sum(wos.mapped('duration')) / 60.0

        # Ombordan yetkazilgan tovarlar (ishlab chiqarilmaganlari) — FIFO tannarx
        goods = 0.0
        delivered_kg = 0.0
        out_moves = so.order_line.move_ids.filtered(lambda m: m.state == 'done')
        for m in out_moves:
            sign = 1 if m.location_dest_id.usage == 'customer' else (-1 if m.location_id.usage == 'customer' else 0)
            if not sign:
                continue
            tmpl = m.product_id.product_tmpl_id
            qty = m.quantity_product_uom if 'quantity_product_uom' in m._fields else m.product_qty
            delivered_kg += sign * (qty if tmpl.metall_is_kg else qty * (tmpl.kg_per_piece or tmpl.weight or 0.0))
            if m.product_id not in mo_products:
                goods += sign * abs(m.value)

        other = so.plan_other if mos.filtered(lambda m: m.state == 'done') else 0.0
        waste_kg = sum(so.metall_waste_ids.mapped('qty_kg')) \
            + sum(so.metall_cut_order_ids.filtered(lambda c: c.state == 'done').mapped(
                lambda c: c.waste_kg + c.defect_kg))
        logistics = so._metall_fact_logistics()
        direct = material + goods + machine + labour + other
        overhead = direct * so.metall_overhead_pct / 100.0 if so.metall_order_type == 'production' else 0.0
        total = direct + logistics + overhead
        revenue = so.currency_id._convert(so.amount_untaxed, so.company_id.currency_id, so.company_id,
                                          so.date_order or fields.Date.today())
        margin = revenue - total
        so.write({
            'fact_material': material,
            'fact_goods': goods,
            'fact_machine': machine,
            'fact_labour': labour,
            'fact_other': other,
            'fact_logistics': logistics,
            'fact_overhead': overhead,
            'fact_total': total,
            'fact_revenue': revenue,
            'fact_margin': margin,
            'fact_margin_pct': margin / revenue * 100 if revenue else 0.0,
            'fact_material_kg': material_kg,
            'fact_waste_kg': waste_kg,
            'fact_machine_hours': machine_hours,
            'fact_delivered_kg': delivered_kg,
            'fact_updated': fields.Datetime.now(),
        })

    @api.model
    def _cron_metall_compute_fact(self):
        orders = self.search([('state', '=', 'sale')])
        for so in orders:
            so._metall_compute_fact()

    @api.depends('plan_total', 'fact_total', 'fact_updated', 'metall_order_type')
    def _compute_planfact_html(self):
        for so in self:
            cur = so.currency_id
            def fmt(v):
                return f"{v:,.0f}".replace(',', ' ')
            rows = []
            is_prod = so.metall_order_type == 'production'
            for key, label in PLANFACT_ROWS:
                plan = so[f'plan_{key}'] if f'plan_{key}' in so._fields else 0.0
                fact = so[f'fact_{key}']
                if not plan and not fact:
                    continue
                diff = fact - plan
                pct = (diff / plan * 100) if plan else 0.0
                color = '#d64545' if diff > 0.5 and is_prod else ('#2e9d5b' if diff < -0.5 and is_prod else '#6b7785')
                rows.append(
                    f"<tr><td>{label}</td><td class='text-end'>{fmt(plan) if is_prod else '—'}</td>"
                    f"<td class='text-end'>{fmt(fact)}</td>"
                    f"<td class='text-end' style='color:{color}'>{(('+' if diff > 0 else '') + fmt(diff)) if is_prod and plan else ''}"
                    f"{(' (' + ('+' if pct > 0 else '') + f'{pct:.1f}%)') if is_prod and plan else ''}</td></tr>")
            plan_total, fact_total = so.plan_total, so.fact_total
            plan_rev, fact_rev = so.plan_revenue or so.amount_untaxed, so.fact_revenue
            margin_color = '#2e9d5b' if so.fact_margin >= 0 else '#d64545'
            kg_rows = ""
            if is_prod:
                kg_rows = (
                    f"<tr class='text-muted'><td>Material, kg</td><td class='text-end'>{so.plan_material_kg:,.1f}</td>"
                    f"<td class='text-end'>{so.fact_material_kg:,.1f}</td><td></td></tr>"
                    f"<tr class='text-muted'><td>Chiqindi, kg</td><td class='text-end'>{so.plan_waste_kg:,.1f}</td>"
                    f"<td class='text-end'>{so.fact_waste_kg:,.1f}</td><td></td></tr>"
                    f"<tr class='text-muted'><td>Stanok vaqti, soat</td><td class='text-end'>{so.plan_machine_hours:,.2f}</td>"
                    f"<td class='text-end'>{so.fact_machine_hours:,.2f}</td><td></td></tr>")
            so.metall_planfact_html = f"""
<table class="table table-sm o_metall_planfact" style="max-width:820px">
  <thead><tr><th>Ko'rsatkich ({cur.name})</th><th class="text-end">Reja</th><th class="text-end">Fakt</th>
  <th class="text-end">Farq</th></tr></thead>
  <tbody>{''.join(rows)}
    <tr style="font-weight:600;border-top:2px solid #c9d1d9"><td>Jami tannarx</td>
      <td class="text-end">{fmt(plan_total) if is_prod else '—'}</td><td class="text-end">{fmt(fact_total)}</td><td></td></tr>
    <tr><td>Tushum (QQSsiz)</td><td class="text-end">{fmt(plan_rev) if is_prod else '—'}</td>
      <td class="text-end">{fmt(fact_rev)}</td><td></td></tr>
    <tr style="font-weight:700"><td>Foyda</td><td class="text-end">{fmt(so.plan_margin) if is_prod else '—'}</td>
      <td class="text-end" style="color:{margin_color}">{fmt(so.fact_margin)}</td><td></td></tr>
    <tr style="font-weight:700"><td>Marja, %</td><td class="text-end">{f'{so.plan_margin_pct:.1f}%' if is_prod else '—'}</td>
      <td class="text-end" style="color:{margin_color}">{so.fact_margin_pct:.1f}%</td><td></td></tr>
    {kg_rows}
  </tbody>
</table>"""

    # ------------------------------------------------------------------ workflow
    def action_metall_calculate(self):
        for so in self:
            if so.state not in ('draft', 'sent'):
                raise UserError(self.env._("Kalkulyatsiyani faqat tasdiqlanmagan buyurtmada o'zgartirish mumkin."))
            if not so.metall_spec_ids:
                raise UserError(self.env._("Spetsifikatsiyaga kamida bitta buyum qo'shing."))
            for spec in so.metall_spec_ids:
                if not spec.operation_ids:
                    raise UserError(self.env._("«%s» uchun texnologik bosqichlarni kiriting.", spec.name))
                if not spec.price_unit:
                    spec.price_unit = spec.price_suggested
            so.metall_spec_ids._metall_sync_product_bom()
            for spec in so.metall_spec_ids:
                vals = {
                    'product_id': spec.product_id.id,
                    'product_uom_qty': spec.qty,
                    'price_unit': spec.price_unit,
                    'name': spec.name + (f"\nChizma № {spec.drawing_ref}" if spec.drawing_ref else ''),
                }
                if spec.sale_line_id:
                    spec.sale_line_id.write(vals)
                else:
                    spec.sale_line_id = self.env['sale.order.line'].create(dict(vals, order_id=so.id))
                    spec.sale_line_id.price_unit = spec.price_unit
            so.metall_agreement_state = 'calc'
            so.message_post(body=self.env._(
                "Kalkulyatsiya: tannarx %(cost)s, tushum %(rev)s, rejali marja %(m).1f%%.",
                cost=so.currency_id.format(so.plan_total), rev=so.currency_id.format(so.plan_revenue),
                m=so.plan_margin_pct))
        return True

    def action_metall_agree(self):
        for so in self:
            if so.metall_agreement_state != 'calc':
                raise UserError(self.env._("Avval kalkulyatsiya qiling."))
            so.write({
                'metall_agreement_state': 'agreed',
                'metall_agreed_date': fields.Datetime.now(),
                'metall_agreed_by': self.env.user.id,
            })
            so.message_post(body=self.env._("Buyurtma mijoz bilan kelishildi — ishlab chiqarishga tushirish mumkin."))
        return True

    def action_metall_reset_agreement(self):
        self.filtered(lambda s: s.state in ('draft', 'sent')).write({
            'metall_agreement_state': 'calc', 'metall_agreed_date': False, 'metall_agreed_by': False})
        return True

    def action_confirm(self):
        for so in self:
            if so.metall_order_type == 'production' and so.metall_agreement_state != 'agreed':
                raise UserError(self.env._(
                    "«%s» buyurtmasi ishlab chiqarishga tushishi uchun «Mijoz bilan kelishilgan» maqomida bo'lishi kerak.",
                    so.name))
        return super().action_confirm()

    def action_metall_open_events(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('metall_production.action_metall_machine_event')
        action['domain'] = [('sale_order_id', '=', self.id)]
        action['context'] = {}
        return action

    def action_metall_open_waste(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('metall_production.action_metall_waste_entry')
        action['domain'] = [('sale_order_id', '=', self.id)]
        action['context'] = {}
        return action
