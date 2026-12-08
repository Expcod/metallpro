from odoo import api, fields, models


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    metall_sale_order_id = fields.Many2one('sale.order', "Mijoz buyurtmasi", compute='_compute_metall_sale_order',
                                           store=True, index='btree_not_null')
    metall_waste_ids = fields.One2many('metall.waste.entry', 'production_id', "Chiqindi va brak")
    metall_waste_kg = fields.Float("Chiqindi, kg", compute='_compute_metall_waste', digits=(12, 2))
    metall_defect_qty = fields.Float("Brak, dona", compute='_compute_metall_waste', digits=(12, 2))

    @api.depends('sale_line_id', 'origin')
    def _compute_metall_sale_order(self):
        for mo in self:
            so = mo.sale_line_id.order_id
            if not so and mo.origin:
                so = self.env['sale.order'].search([('name', '=', mo.origin)], limit=1)
            mo.metall_sale_order_id = so

    @api.depends('metall_waste_ids.qty_kg', 'metall_waste_ids.defect_qty')
    def _compute_metall_waste(self):
        for mo in self:
            mo.metall_waste_kg = sum(mo.metall_waste_ids.mapped('qty_kg'))
            mo.metall_defect_qty = sum(mo.metall_waste_ids.mapped('defect_qty'))


class MrpWorkorder(models.Model):
    _inherit = 'mrp.workorder'

    metall_waste_ids = fields.One2many('metall.waste.entry', 'workorder_id', "Chiqindi va brak")
    metall_waste_kg = fields.Float("Chiqindi, kg", compute='_compute_metall_waste', digits=(12, 2))
    metall_defect_qty = fields.Float("Brak, dona", compute='_compute_metall_waste', digits=(12, 2))
    metall_machine_cost = fields.Float("Stanok xarajati", compute='_compute_metall_costs', digits=(16, 0))
    metall_labour_cost = fields.Float("Mehnat xarajati", compute='_compute_metall_costs', digits=(16, 0))

    @api.depends('metall_waste_ids.qty_kg', 'metall_waste_ids.defect_qty')
    def _compute_metall_waste(self):
        for wo in self:
            wo.metall_waste_kg = sum(wo.metall_waste_ids.mapped('qty_kg'))
            wo.metall_defect_qty = sum(wo.metall_waste_ids.mapped('defect_qty'))

    @api.depends('duration', 'costs_hour', 'workcenter_id.metall_cost_labour')
    def _compute_metall_costs(self):
        for wo in self:
            total = wo.duration / 60.0 * (wo.costs_hour or wo.workcenter_id.costs_hour)
            rate = wo.costs_hour or wo.workcenter_id.costs_hour
            labour_share = (wo.workcenter_id.metall_cost_labour / rate) if rate else 0.0
            wo.metall_labour_cost = total * labour_share
            wo.metall_machine_cost = total - wo.metall_labour_cost


class MrpWorkcenterProductivity(models.Model):
    """Ish markazi vaqt yozuvlari → stanok holat jurnali (manba: ishlab chiqarish buyurtmasi)."""
    _inherit = 'mrp.workcenter.productivity'

    metall_event_id = fields.Many2one('metall.machine.event', readonly=True, copy=False, index='btree_not_null')

    def _metall_event_state(self):
        self.ensure_one()
        return 'work' if self.loss_type in ('productive', 'performance') else 'down'

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if self.env.context.get('metall_skip_event'):
            return records
        reason = self.env.ref('metall_production.downtime_blocked', raise_if_not_found=False)
        for rec in records:
            state = rec._metall_event_state()
            wc = rec.workcenter_id
            vals = {
                'workcenter_id': wc.id,
                'state': state,
                'date_start': rec.date_start,
                'date_end': rec.date_end,
                'production_id': rec.workorder_id.production_id.id,
                'workorder_id': rec.workorder_id.id,
                'operator_id': rec.user_id.id,
                'source': 'mes',
                'reason_id': reason.id if state == 'down' and reason else False,
            }
            if not rec.date_end:
                # avvalgi ochiq holatni yopamiz
                self.env['metall.machine.event'].sudo().search([
                    ('workcenter_id', '=', wc.id), ('date_end', '=', False)]).write({'date_end': rec.date_start})
            rec.metall_event_id = self.env['metall.machine.event'].sudo().create(vals)
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'date_end' in vals or 'date_start' in vals:
            for rec in self.filtered('metall_event_id'):
                rec.metall_event_id.sudo().write({'date_start': rec.date_start, 'date_end': rec.date_end})
        return res

    def unlink(self):
        events = self.mapped('metall_event_id')
        res = super().unlink()
        events.sudo().unlink()
        return res
