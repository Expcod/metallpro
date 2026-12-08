from odoo import api, fields, models
from odoo.exceptions import UserError


class MetallTrip(models.Model):
    """Qatnov: bitta transport reysi va unda yetkazilgan buyurtmalar, xarajatlar va marja."""
    _name = 'metall.trip'
    _description = "Qatnov"
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'

    name = fields.Char("Raqam", default='/', copy=False, readonly=True)
    date = fields.Date("Sana", default=fields.Date.context_today, required=True, tracking=True)
    state = fields.Selection([('draft', "Rejada"), ('done', "Bajarildi"), ('cancel', "Bekor")],
                             default='draft', string="Holat", tracking=True, copy=False)
    vehicle_id = fields.Many2one('fleet.vehicle', "Transport vositasi", required=True, tracking=True)
    driver_id = fields.Many2one('res.partner', "Haydovchi", compute='_compute_driver', store=True, readonly=False)
    route = fields.Char("Yo'nalish (marshrut)", help="Masalan: Sergeli ombori → Chirchiq → Yangiyo'l")
    odometer_start = fields.Float("Spidometr (boshi), km")
    odometer_end = fields.Float("Spidometr (oxiri), km")
    distance_km = fields.Float("Masofa, km", compute='_compute_distance', store=True)
    fuel_type = fields.Selection([('diesel', "Dizel"), ('petrol', "Benzin AI-92"), ('methane', "Metan"),
                                  ('propane', "Propan")], string="Yoqilg'i", default='diesel')
    fuel_liters = fields.Float("Yoqilg'i, l", digits=(12, 2))
    fuel_price = fields.Float("Yoqilg'i narxi, so'm/l", digits=(12, 0))
    fuel_norm = fields.Float("Me'yor, l/100 km", related='vehicle_id.metall_fuel_norm')
    fuel_norm_liters = fields.Float("Me'yor bo'yicha, l", compute='_compute_distance', store=True, digits=(12, 2))
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')
    fuel_cost = fields.Monetary("Yoqilg'i xarajati", compute='_compute_totals', store=True)
    driver_pay = fields.Monetary("Haydovchi haqi")
    other_cost = fields.Monetary("Boshqa (yo'l, to'xtash joyi)")
    total_cost = fields.Monetary("Qatnov xarajati", compute='_compute_totals', store=True)
    line_ids = fields.One2many('metall.trip.line', 'trip_id', "Yetkazilgan buyurtmalar", copy=False)
    weight_kg = fields.Float("Yuk, kg", compute='_compute_totals', store=True, digits=(12, 1))
    revenue = fields.Monetary("Yetkazib berish tushumi", compute='_compute_totals', store=True)
    margin = fields.Monetary("Qatnov marjasi", compute='_compute_totals', store=True)
    margin_pct = fields.Float("Marja, %", compute='_compute_totals', store=True, digits=(5, 1), aggregator='avg')
    cost_per_km = fields.Monetary("Xarajat, so'm/km", compute='_compute_totals', store=True, aggregator='avg')
    cost_per_ton = fields.Monetary("Xarajat, so'm/t", compute='_compute_totals', store=True, aggregator='avg')
    goods_margin = fields.Monetary("Yuk bo'yicha tovar marjasi", compute='_compute_goods_margin',
                                   help="Yetkazilgan buyurtmalarning (tovar) foydasi — og'irlik ulushi bo'yicha")
    expense_ids = fields.One2many('metall.expense', 'trip_id', "Xarajat yozuvlari", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                vals['name'] = self.env['ir.sequence'].next_by_code('metall.trip') or '/'
        return super().create(vals_list)

    @api.depends('vehicle_id')
    def _compute_driver(self):
        for trip in self:
            trip.driver_id = trip.driver_id or trip.vehicle_id.driver_id

    @api.onchange('vehicle_id')
    def _onchange_vehicle(self):
        if self.vehicle_id:
            self.odometer_start = self.vehicle_id.odometer
            self.fuel_type = self.vehicle_id.metall_fuel_type or self.fuel_type

    @api.depends('odometer_start', 'odometer_end', 'vehicle_id.metall_fuel_norm')
    def _compute_distance(self):
        for trip in self:
            trip.distance_km = max(trip.odometer_end - trip.odometer_start, 0.0)
            trip.fuel_norm_liters = trip.distance_km * (trip.vehicle_id.metall_fuel_norm or 0.0) / 100.0

    @api.depends('fuel_liters', 'fuel_price', 'driver_pay', 'other_cost', 'line_ids.weight_kg',
                 'line_ids.delivery_fee', 'distance_km')
    def _compute_totals(self):
        for trip in self:
            trip.fuel_cost = trip.fuel_liters * trip.fuel_price
            trip.total_cost = trip.fuel_cost + trip.driver_pay + trip.other_cost
            trip.weight_kg = sum(trip.line_ids.mapped('weight_kg'))
            trip.revenue = sum(trip.line_ids.mapped('delivery_fee'))
            trip.margin = trip.revenue - trip.total_cost
            trip.margin_pct = trip.margin / trip.revenue * 100 if trip.revenue else 0.0
            trip.cost_per_km = trip.total_cost / trip.distance_km if trip.distance_km else 0.0
            trip.cost_per_ton = trip.total_cost / (trip.weight_kg / 1000.0) if trip.weight_kg else 0.0

    def _compute_goods_margin(self):
        for trip in self:
            total = 0.0
            for line in trip.line_ids:
                so = line.sale_order_id
                if so and so.fact_delivered_kg:
                    total += (so.fact_revenue - so.fact_total + so.fact_logistics) * min(
                        line.weight_kg / so.fact_delivered_kg, 1.0)
            trip.goods_margin = total

    def action_done(self):
        for trip in self:
            if not trip.line_ids:
                raise UserError(self.env._("Qatnovga kamida bitta buyurtma qo'shing."))
            if trip.odometer_end and trip.odometer_end < trip.odometer_start:
                raise UserError(self.env._("Spidometr oxirgi qiymati boshlang'ichdan kichik."))
            trip.line_ids._allocate_cost()
            trip._create_expenses()
            if trip.odometer_end:
                self.env['fleet.vehicle.odometer'].create({
                    'vehicle_id': trip.vehicle_id.id,
                    'value': trip.odometer_end,
                    'date': trip.date,
                    'driver_id': trip.driver_id.id,
                })
            trip.state = 'done'
            for so in trip.line_ids.sale_order_id:
                so._metall_compute_fact()
        return True

    def action_cancel(self):
        self.expense_ids.unlink()
        self.write({'state': 'cancel'})
        for so in self.line_ids.sale_order_id:
            so._metall_compute_fact()

    def action_draft(self):
        self.expense_ids.unlink()
        self.write({'state': 'draft'})

    def _create_expenses(self):
        """Qatnov xarajatlarini yo'nalishlar bo'yicha (og'irlik ulushida) xarajatlar jurnaliga yozish."""
        self.ensure_one()
        self.expense_ids.unlink()
        Expense = self.env['metall.expense']
        shares = {}
        for line in self.line_ids:
            direction = line.sale_order_id.metall_order_type or 'wholesale'
            shares[direction] = shares.get(direction, 0.0) + (line.weight_kg / self.weight_kg if self.weight_kg else 1.0 / len(self.line_ids))
        items = list(shares.items())
        allocated = {}
        for idx, (direction, share) in enumerate(items):
            last = idx == len(items) - 1
            for category, amount, extra in (
                ('fuel', self.fuel_cost, {'liters': self.fuel_liters * share, 'price_unit': self.fuel_price,
                                          'fuel_object': 'transport', 'fuel_type': self.fuel_type}),
                ('driver', self.driver_pay, {}),
                ('road', self.other_cost, {}),
            ):
                if not amount:
                    continue
                # oxirgi yo'nalish qoldiqni oladi — yig'indi qatnov xarajatiga so'mma-so'm teng
                part = (amount - allocated.get(category, 0.0)) if last else                     self.company_id.currency_id.round(amount * share)
                allocated[category] = allocated.get(category, 0.0) + part
                vals = dict({
                    'date': self.date,
                    'name': self.env._("Qatnov %s", self.name),
                    'category': category,
                    'direction': direction,
                    'vehicle_id': self.vehicle_id.id,
                    'trip_id': self.id,
                    'company_id': self.company_id.id,
                }, **extra)
                exp = Expense.create(vals)
                exp.amount = part


class MetallTripLine(models.Model):
    _name = 'metall.trip.line'
    _description = "Qatnov: yetkazilgan buyurtma"

    trip_id = fields.Many2one('metall.trip', required=True, ondelete='cascade', index=True)
    currency_id = fields.Many2one(related='trip_id.currency_id')
    sale_order_id = fields.Many2one('sale.order', "Buyurtma", required=True, index=True)
    partner_id = fields.Many2one(related='sale_order_id.partner_id', string="Mijoz", store=True)
    picking_id = fields.Many2one('stock.picking', "Yetkazish hujjati",
                                 domain="[('sale_id', '=', sale_order_id), ('picking_type_code', '=', 'outgoing')]")
    address = fields.Char("Manzil", related='sale_order_id.partner_shipping_id.contact_address_inline')
    weight_kg = fields.Float("Og'irlik, kg", compute='_compute_weight', store=True, readonly=False, digits=(12, 1))
    delivery_fee = fields.Monetary("Yetkazib berish to'lovi", compute='_compute_fee', store=True, readonly=False,
                                   help="Mijozdan olinadigan yetkazib berish haqi (buyurtmadagi «Yetkazib berish» qatori)")
    cost_share = fields.Monetary("Taqsimlangan xarajat", readonly=True)

    @api.depends('picking_id', 'sale_order_id')
    def _compute_weight(self):
        for line in self:
            moves = line.picking_id.move_ids if line.picking_id else line.sale_order_id.order_line.move_ids.filtered(
                lambda m: m.location_dest_id.usage == 'customer')
            kg = 0.0
            for m in moves.filtered(lambda m: m.state != 'cancel'):
                tmpl = m.product_id.product_tmpl_id
                qty = m.product_qty
                kg += qty if tmpl.metall_is_kg else qty * (tmpl.kg_per_piece or tmpl.weight or 0.0)
            line.weight_kg = kg

    @api.depends('sale_order_id')
    def _compute_fee(self):
        delivery = self.env.ref('metall_logistics.product_delivery_service', raise_if_not_found=False)
        for line in self:
            fee_lines = line.sale_order_id.order_line.filtered(
                lambda l: delivery and l.product_id == delivery.product_variant_id)
            line.delivery_fee = sum(fee_lines.mapped('price_subtotal'))

    def _allocate_cost(self):
        for trip in self.trip_id:
            lines = trip.line_ids
            total_kg = sum(lines.mapped('weight_kg'))
            allocated = 0.0
            for i, line in enumerate(lines):
                if i == len(lines) - 1:
                    line.cost_share = trip.total_cost - allocated
                else:
                    share = trip.total_cost * (line.weight_kg / total_kg if total_kg else 1.0 / len(lines))
                    line.cost_share = trip.currency_id.round(share)
                    allocated += line.cost_share


class FleetVehicle(models.Model):
    _inherit = 'fleet.vehicle'

    metall_fuel_norm = fields.Float("Yoqilg'i me'yori, l/100 km")
    metall_fuel_type = fields.Selection([('diesel', "Dizel"), ('petrol', "Benzin AI-92"), ('methane', "Metan"),
                                         ('propane', "Propan")], string="Yoqilg'i turi")
    metall_capacity_t = fields.Float("Yuk ko'tarish, t")
    metall_trip_ids = fields.One2many('metall.trip', 'vehicle_id', "Qatnovlar")
