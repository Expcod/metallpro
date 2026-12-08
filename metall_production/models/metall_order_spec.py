import math

from odoo import api, fields, models


def _round_up(value, step=100.0):
    return math.ceil(value / step) * step if value else 0.0


class MetallOrderSpec(models.Model):
    """Buyurtma spetsifikatsiyasi qatori: bitta buyum (chizma bo'yicha) va uning rejalashtirilgan kalkulyatsiyasi."""
    _name = 'metall.order.spec'
    _description = "Buyurtma spetsifikatsiyasi"
    _order = 'order_id, sequence, id'

    order_id = fields.Many2one('sale.order', "Buyurtma", required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(related='order_id.company_id', store=True)
    currency_id = fields.Many2one(related='order_id.currency_id')
    name = fields.Char("Buyum nomi", required=True)
    drawing_ref = fields.Char("Chizma №")
    qty = fields.Float("Soni, dona", default=1.0, required=True, digits=(12, 2))

    material_id = fields.Many2one('product.product', "Material", required=True,
                                  domain="[('metall_type', 'not in', [False, 'tayyor', 'lom'])]")
    net_kg_unit = fields.Float("Sof og'irlik, kg/dona", digits=(12, 3), required=True,
                               help="Tayyor buyum og'irligi (chizmadan)")
    waste_pct = fields.Float("Rejali chiqindi, %", default=12.0, digits=(5, 1),
                             help="Bichish va ishlov berishdagi chiqindi, sof og'irlikka nisbatan")
    gross_kg_unit = fields.Float("Material sarfi, kg/dona", digits=(12, 3), compute='_compute_kg', store=True)
    net_kg_total = fields.Float("Sof og'irlik, kg", digits=(12, 2), compute='_compute_kg', store=True)
    gross_kg_total = fields.Float("Material sarfi, kg", digits=(12, 2), compute='_compute_kg', store=True)
    waste_kg_total = fields.Float("Rejali chiqindi, kg", digits=(12, 2), compute='_compute_kg', store=True)
    material_price_kg = fields.Monetary("Material 1 kg narxi", compute='_compute_material_price', store=True,
                                        readonly=False, help="Ombordagi FIFO o'rtacha tannarx (o'zgartirish mumkin)")
    operation_ids = fields.One2many('metall.order.spec.operation', 'spec_id', "Texnologik bosqichlar", copy=True)
    other_cost_unit = fields.Monetary("Boshqa materiallar, dona uchun",
                                      help="Bo'yoq, elektrod, mahkamlagichlar va h.k.")

    material_cost = fields.Monetary("Material", compute='_compute_costs', store=True)
    machine_minutes = fields.Float("Stanok vaqti, daq", compute='_compute_costs', store=True, digits=(12, 1))
    machine_cost = fields.Monetary("Stanok vaqti", compute='_compute_costs', store=True)
    labour_cost = fields.Monetary("Mehnat", compute='_compute_costs', store=True)
    other_cost = fields.Monetary("Boshqa materiallar", compute='_compute_costs', store=True)
    direct_cost = fields.Monetary("To'g'ridan-to'g'ri xarajat", compute='_compute_costs', store=True)
    logistics_cost = fields.Monetary("Logistika", compute='_compute_order_alloc', store=True)
    overhead_cost = fields.Monetary("Umumiy xarajatlar", compute='_compute_order_alloc', store=True)
    total_cost = fields.Monetary("Jami tannarx", compute='_compute_order_alloc', store=True)
    unit_cost = fields.Monetary("Tannarx, dona", compute='_compute_order_alloc', store=True)
    price_suggested = fields.Monetary("Tavsiya narx, dona", compute='_compute_order_alloc', store=True)
    price_unit = fields.Monetary("Kelishilgan narx, dona")
    revenue = fields.Monetary("Tushum", compute='_compute_margin', store=True)
    margin = fields.Monetary("Foyda", compute='_compute_margin', store=True)
    margin_pct = fields.Float("Marja, %", compute='_compute_margin', store=True, digits=(5, 1))

    product_id = fields.Many2one('product.product', "Buyum (mahsulot)", readonly=True, copy=False)
    bom_id = fields.Many2one('mrp.bom', "Spetsifikatsiya (BoM)", readonly=True, copy=False)
    sale_line_id = fields.Many2one('sale.order.line', "Buyurtma qatori", readonly=True, copy=False)

    @api.depends('qty', 'net_kg_unit', 'waste_pct')
    def _compute_kg(self):
        for line in self:
            line.gross_kg_unit = line.net_kg_unit * (1 + line.waste_pct / 100.0)
            line.net_kg_total = line.net_kg_unit * line.qty
            line.gross_kg_total = line.gross_kg_unit * line.qty
            line.waste_kg_total = line.gross_kg_total - line.net_kg_total

    @api.depends('material_id')
    def _compute_material_price(self):
        for line in self:
            product = line.material_id
            if not product:
                line.material_price_kg = 0.0
                continue
            price = product.avg_cost if 'avg_cost' in product._fields and product.avg_cost else product.standard_price
            line.material_price_kg = price

    @api.depends('gross_kg_total', 'material_price_kg', 'operation_ids.cost_machine', 'operation_ids.cost_labour',
                 'operation_ids.minutes_total', 'other_cost_unit', 'qty')
    def _compute_costs(self):
        for line in self:
            line.material_cost = line.gross_kg_total * line.material_price_kg
            line.machine_minutes = sum(line.operation_ids.mapped('minutes_total'))
            line.machine_cost = sum(line.operation_ids.mapped('cost_machine'))
            line.labour_cost = sum(line.operation_ids.mapped('cost_labour'))
            line.other_cost = line.other_cost_unit * line.qty
            line.direct_cost = line.material_cost + line.machine_cost + line.labour_cost + line.other_cost

    @api.depends('direct_cost', 'gross_kg_total', 'net_kg_total', 'qty', 'order_id.metall_plan_logistics',
                 'order_id.metall_overhead_pct', 'order_id.metall_margin_target_pct',
                 'order_id.metall_spec_ids.net_kg_total')
    def _compute_order_alloc(self):
        for line in self:
            order = line.order_id
            total_kg = sum(order.metall_spec_ids.mapped('net_kg_total'))
            line.logistics_cost = order.metall_plan_logistics * line.net_kg_total / total_kg if total_kg else 0.0
            line.overhead_cost = line.direct_cost * order.metall_overhead_pct / 100.0
            line.total_cost = line.direct_cost + line.logistics_cost + line.overhead_cost
            line.unit_cost = line.total_cost / line.qty if line.qty else 0.0
            margin = min(order.metall_margin_target_pct, 95.0) / 100.0
            line.price_suggested = _round_up(line.unit_cost / (1 - margin)) if line.unit_cost else 0.0

    @api.depends('price_unit', 'qty', 'total_cost')
    def _compute_margin(self):
        for line in self:
            line.revenue = line.price_unit * line.qty
            line.margin = line.revenue - line.total_cost
            line.margin_pct = line.margin / line.revenue * 100 if line.revenue else 0.0

    # ----------------------------------------------------------------- product + BoM
    def _metall_prepare_product_vals(self):
        self.ensure_one()
        order = self.order_id
        # Odoo 20: «Manufacture» — ombor darajasidagi marshrut (BoM bo'lsa avtomatik), mahsulotga faqat MTO
        routes = self.env.ref('stock.route_warehouse0_mto', raise_if_not_found=False)
        categ = self.env.ref('metall_production.product_category_custom', raise_if_not_found=False)
        return {
            'name': f"{self.name} ({order.name})" if order.name and order.name != '/' else self.name,
            'type': 'consu',
            'is_storable': True,
            'metall_type': 'tayyor',
            'uom_id': self.env.ref('uom.product_uom_unit').id,
            'kg_per_piece': self.net_kg_unit,
            'weight': self.net_kg_unit,
            'route_ids': [(6, 0, routes.ids)],
            'categ_id': categ.id if categ else self.env.ref('product.product_category_goods').id,
            'sale_ok': True,
            'purchase_ok': False,
            'list_price': self.price_unit or self.price_suggested,
            'default_code': self.drawing_ref or False,
            'metall_grade_id': self.material_id.metall_grade_id.id,
            'description_sale': self.drawing_ref and f"Chizma № {self.drawing_ref}" or False,
        }

    def _metall_prepare_bom_vals(self):
        self.ensure_one()
        kg = self.env.ref('uom.product_uom_kgm')
        ops = []
        for seq, op in enumerate(self.operation_ids, start=1):
            minutes_per_unit = op.minutes_total / self.qty if self.qty else op.minutes_unit
            ops.append((0, 0, {
                'name': op.name or op.workcenter_id.name,
                'workcenter_id': op.workcenter_id.id,
                'sequence': seq * 10,
                'time_mode': 'manual',
                'time_cycle_manual': minutes_per_unit,
            }))
        return {
            'product_tmpl_id': self.product_id.product_tmpl_id.id,
            'product_qty': 1.0,
            'type': 'normal',
            'code': self.order_id.name,
            'bom_line_ids': [(0, 0, {
                'product_id': self.material_id.id,
                'product_qty': round(self.gross_kg_unit, 3),
                'uom_id': kg.id if self.material_id.product_tmpl_id.metall_is_kg else self.material_id.uom_id.id,
            })],
            'operation_ids': ops,
        }

    def _metall_sync_product_bom(self):
        for line in self:
            if not line.product_id:
                line.product_id = self.env['product.product'].create(line._metall_prepare_product_vals())
            else:
                vals = line._metall_prepare_product_vals()
                vals.pop('route_ids')
                line.product_id.product_tmpl_id.write(vals)
            if line.bom_id:
                line.bom_id.bom_line_ids.unlink()
                line.bom_id.operation_ids.unlink()
                line.bom_id.write(line._metall_prepare_bom_vals())
            else:
                line.bom_id = self.env['mrp.bom'].create(line._metall_prepare_bom_vals())


class MetallOrderSpecOperation(models.Model):
    _name = 'metall.order.spec.operation'
    _description = "Spetsifikatsiya: texnologik bosqich"
    _order = 'spec_id, sequence, id'

    spec_id = fields.Many2one('metall.order.spec', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    currency_id = fields.Many2one(related='spec_id.currency_id')
    workcenter_id = fields.Many2one('mrp.workcenter', "Stanok / ish markazi", required=True)
    name = fields.Char("Bosqich", compute='_compute_name', store=True, readonly=False)
    minutes_unit = fields.Float("Vaqt, daq/dona", digits=(12, 2))
    setup_minutes = fields.Float("Sozlash, daq", digits=(12, 1))
    minutes_total = fields.Float("Jami vaqt, daq", compute='_compute_cost', store=True, digits=(12, 1))
    rate_machine = fields.Float("Stanok, so'm/soat", related='workcenter_id.metall_cost_machine')
    rate_labour = fields.Float("Mehnat, so'm/soat", related='workcenter_id.metall_cost_labour')
    cost_machine = fields.Monetary("Stanok xarajati", compute='_compute_cost', store=True)
    cost_labour = fields.Monetary("Mehnat xarajati", compute='_compute_cost', store=True)

    @api.depends('workcenter_id')
    def _compute_name(self):
        for op in self:
            op.name = op.name or op.workcenter_id.name

    @api.depends('minutes_unit', 'setup_minutes', 'spec_id.qty', 'workcenter_id.metall_cost_machine',
                 'workcenter_id.metall_cost_labour', 'workcenter_id.costs_hour')
    def _compute_cost(self):
        for op in self:
            op.minutes_total = op.minutes_unit * op.spec_id.qty + op.setup_minutes
            hours = op.minutes_total / 60.0
            wc = op.workcenter_id
            labour = wc.metall_cost_labour
            machine = (wc.costs_hour - labour) if wc.costs_hour else wc.metall_cost_machine
            op.cost_machine = hours * machine
            op.cost_labour = hours * labour
