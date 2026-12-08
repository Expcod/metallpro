import secrets
from datetime import timedelta

from odoo import api, fields, models

MACHINE_STATES = [
    ('work', "Buyurtma bo'yicha ish"),
    ('idle', "Salt yurish"),
    ('down', "To'xtab turish"),
    ('off', "O'chiq"),
]
STATE_LABELS = dict(MACHINE_STATES)


class MrpWorkcenter(models.Model):
    _inherit = 'mrp.workcenter'

    metall_machine_type = fields.Selection([
        ('bodor', "Bodor (API orqali)"),
        ('sensor', "Eski stanok — tok datchigi"),
        ('terminal', "Eski stanok — operator terminali"),
        ('manual', "Qo'l mehnati (payvandlash, bo'yash)"),
    ], string="Ulanish usuli", default='terminal', tracking=True)
    metall_machine_model = fields.Char("Stanok modeli")
    metall_power_kw = fields.Float("Quvvati, kVt")
    metall_external_code = fields.Char("Shlyuzdagi ID", copy=False,
                                       help="Shlyuz (gateway) Odoo'ga yuboradigan stanok identifikatori")
    metall_api_token = fields.Char("API token", copy=False, groups='mrp.group_mrp_manager')

    # Soatlik tannarx tarkibi (costs_hour = yig'indi)
    metall_cost_depreciation = fields.Float("Amortizatsiya, so'm/soat", tracking=True)
    metall_cost_energy = fields.Float("Elektr / gaz, so'm/soat", tracking=True)
    metall_cost_fuel = fields.Float("Yoqilg'i (AYoQSh), so'm/soat", tracking=True,
                                    help="Yoqilg'i jurnalidan oxirgi 30 kun bo'yicha yangilanadi")
    metall_cost_labour = fields.Float("Operator mehnati, so'm/soat", tracking=True)
    metall_cost_machine = fields.Float("Stanok xarajati, so'm/soat", compute='_compute_metall_cost_machine',
                                       help="Amortizatsiya + energiya + yoqilg'i (mehnatsiz)")

    # Joriy holat
    metall_state = fields.Selection(MACHINE_STATES, string="Holati", compute='_compute_metall_state')
    metall_state_since = fields.Datetime("Holat boshlangan", compute='_compute_metall_state')
    metall_current_production_id = fields.Many2one('mrp.production', "Joriy buyurtma",
                                                   compute='_compute_metall_state')
    # Oxirgi 30 kun ko'rsatkichlari
    metall_work_hours = fields.Float("Ish, soat (30 kun)", compute='_compute_metall_kpi')
    metall_idle_hours = fields.Float("Salt yurish, soat (30 kun)", compute='_compute_metall_kpi')
    metall_down_hours = fields.Float("To'xtab turish, soat (30 kun)", compute='_compute_metall_kpi')
    metall_utilization = fields.Float("Bandlik, % (30 kun)", compute='_compute_metall_kpi')
    metall_output_kg = fields.Float("Qayta ishlangan, kg (30 kun)", compute='_compute_metall_kpi')
    metall_event_ids = fields.One2many('metall.machine.event', 'workcenter_id', "Holat jurnali")

    @api.depends('metall_cost_depreciation', 'metall_cost_energy', 'metall_cost_fuel')
    def _compute_metall_cost_machine(self):
        for wc in self:
            wc.metall_cost_machine = wc.metall_cost_depreciation + wc.metall_cost_energy + wc.metall_cost_fuel

    @api.model_create_multi
    def create(self, vals_list):
        keys = ('metall_cost_depreciation', 'metall_cost_energy', 'metall_cost_fuel', 'metall_cost_labour')
        for vals in vals_list:
            if any(k in vals for k in keys):
                vals['costs_hour'] = sum(vals.get(k) or 0.0 for k in keys)
        return super().create(vals_list)

    def write(self, vals):
        keys = ('metall_cost_depreciation', 'metall_cost_energy', 'metall_cost_fuel', 'metall_cost_labour')
        if any(k in vals for k in keys) and 'costs_hour' not in vals:
            for wc in self:
                total = sum((vals[k] if k in vals else wc[k]) or 0.0 for k in keys)
                super(MrpWorkcenter, wc).write(dict(vals, costs_hour=total))
            return True
        return super().write(vals)

    @api.onchange('metall_cost_depreciation', 'metall_cost_energy', 'metall_cost_fuel', 'metall_cost_labour')
    def _onchange_metall_costs(self):
        self.costs_hour = (self.metall_cost_depreciation + self.metall_cost_energy
                           + self.metall_cost_fuel + self.metall_cost_labour)

    def _compute_metall_state(self):
        Event = self.env['metall.machine.event']
        for wc in self:
            ev = Event.search([('workcenter_id', '=', wc.id)], order='date_start desc, id desc', limit=1)
            if ev and not ev.date_end:
                wc.metall_state = ev.state
                wc.metall_state_since = ev.date_start
                wc.metall_current_production_id = ev.production_id
            else:
                wc.metall_state = 'off'
                wc.metall_state_since = ev.date_end if ev else False
                wc.metall_current_production_id = False

    def _compute_metall_kpi(self):
        date_from = fields.Datetime.now() - timedelta(days=30)
        data = self.env['metall.machine.event']._read_group(
            [('workcenter_id', 'in', self.ids), ('date_start', '>=', date_from)],
            ['workcenter_id', 'state'], ['duration_hours:sum', 'processed_kg:sum'])
        stats = {}
        for wc, state, hours, kg in data:
            st = stats.setdefault(wc.id, {'work': 0.0, 'idle': 0.0, 'down': 0.0, 'kg': 0.0})
            if state in st:
                st[state] += hours
            st['kg'] += kg
        for wc in self:
            st = stats.get(wc.id, {'work': 0.0, 'idle': 0.0, 'down': 0.0, 'kg': 0.0})
            total = st['work'] + st['idle'] + st['down']
            wc.metall_work_hours = st['work']
            wc.metall_idle_hours = st['idle']
            wc.metall_down_hours = st['down']
            wc.metall_utilization = st['work'] / total * 100 if total else 0.0
            wc.metall_output_kg = st['kg']

    def action_metall_generate_token(self):
        for wc in self:
            wc.metall_api_token = secrets.token_urlsafe(24)
        return True

    def action_metall_update_fuel_rate(self):
        """Yoqilg'i jurnalidan (oxirgi 30 kun) stanokning bir soatlik yoqilg'i xarajatini hisoblash."""
        if 'metall.expense' not in self.env:
            return True
        date_from = fields.Date.today() - timedelta(days=30)
        for wc in self:
            fuel = sum(self.env['metall.expense'].search([
                ('category', '=', 'fuel'), ('workcenter_id', '=', wc.id),
                ('date', '>=', date_from)]).mapped('amount'))
            hours = sum(self.env['metall.machine.event'].search([
                ('workcenter_id', '=', wc.id), ('state', 'in', ('work', 'idle')),
                ('date_start', '>=', fields.Datetime.to_datetime(date_from))]).mapped('duration_hours'))
            if hours:
                wc.metall_cost_fuel = round(fuel / hours, -2)
        return True

    def action_metall_open_events(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('metall_production.action_metall_machine_event')
        action['domain'] = [('workcenter_id', '=', self.id)]
        action['context'] = {'search_default_last30': 1}
        return action

    # --------------------------------------------------------------- terminal / API
    def _metall_set_state(self, state, reason=None, production=None, workorder=None, source='operator',
                          date=None, **extra):
        """Joriy ochiq holatni yopib, yangisini ochish."""
        self.ensure_one()
        now = date or fields.Datetime.now()
        Event = self.env['metall.machine.event'].sudo()
        current = Event.search([('workcenter_id', '=', self.id), ('date_end', '=', False)])
        if current:
            current.write({'date_end': now})
        if state == 'off':
            return Event
        return Event.create(dict({
            'workcenter_id': self.id,
            'state': state,
            'date_start': now,
            'reason_id': reason.id if reason else False,
            'production_id': (production or (workorder and workorder.production_id) or self.env['mrp.production']).id,
            'workorder_id': workorder.id if workorder else False,
            'source': source,
        }, **extra))

    # =============================================================== operator terminali (RPC)
    @api.model
    def metall_terminal_machines(self):
        res = []
        for wc in self.search([('company_id', 'in', self.env.companies.ids)], order='sequence, id'):
            res.append({
                'id': wc.id,
                'name': wc.name,
                'code': wc.code or '',
                'type': dict(self._fields['metall_machine_type'].selection).get(wc.metall_machine_type, ''),
                'state': wc.metall_state,
                'state_label': STATE_LABELS.get(wc.metall_state),
                'since': wc.metall_state_since and fields.Datetime.to_string(wc.metall_state_since),
                'order': wc.metall_current_production_id.name or '',
                'utilization': round(wc.metall_utilization, 1),
                'queue': self.env['mrp.workorder'].search_count([
                    ('workcenter_id', '=', wc.id), ('state', 'in', ('ready', 'progress', 'pending', 'blocked'))]),
            })
        return res

    def metall_terminal_data(self):
        self.ensure_one()
        wos = self.env['mrp.workorder'].search([
            ('workcenter_id', '=', self.id), ('state', 'in', ('ready', 'progress', 'pending', 'blocked'))],
            order='state desc, date_start, id', limit=30)
        current = self.env['metall.machine.event'].search(
            [('workcenter_id', '=', self.id), ('date_end', '=', False)], limit=1)
        today_start = fields.Datetime.to_datetime(fields.Date.context_today(self))
        today = self.env['metall.machine.event']._read_group(
            [('workcenter_id', '=', self.id), ('date_start', '>=', today_start)], ['state'], ['duration_hours:sum'])
        today_map = {state: hours for state, hours in today}
        if current:
            elapsed = (fields.Datetime.now() - current.date_start).total_seconds() / 3600.0
            today_map[current.state] = today_map.get(current.state, 0.0) + elapsed
        return {
            'machine': {
                'id': self.id,
                'name': self.name,
                'type': dict(self._fields['metall_machine_type'].selection).get(self.metall_machine_type, ''),
                'model': self.metall_machine_model or '',
                'state': self.metall_state,
                'state_label': STATE_LABELS.get(self.metall_state),
                'since': self.metall_state_since and fields.Datetime.to_string(self.metall_state_since),
                'reason': current.reason_id.name or '',
                'current_wo_id': current.workorder_id.id or False,
                'costs_hour': self.costs_hour,
            },
            'today': {k: round(today_map.get(k, 0.0), 2) for k in ('work', 'idle', 'down')},
            'workorders': [{
                'id': wo.id,
                'name': wo.name,
                'production': wo.production_id.name,
                'product': wo.product_id.display_name,
                'qty': wo.qty_production,
                'qty_produced': wo.qty_produced,
                'uom': wo.production_id.uom_id.name,
                'state': wo.state,
                'customer': wo.production_id.metall_sale_order_id.partner_id.name or '',
                'sale_order': wo.production_id.metall_sale_order_id.name or '',
                'duration': round(wo.duration, 1),
                'duration_expected': round(wo.duration_expected, 1),
                'waste_kg': wo.metall_waste_kg,
                'is_running': wo.state == 'progress' and bool(wo.time_ids.filtered(lambda t: not t.date_end)),
            } for wo in wos],
            'reasons': [{'id': r.id, 'name': r.name, 'category': r.category}
                        for r in self.env['metall.downtime.reason'].search([('code', '!=', 'BLOCKED')])],
            'scrap_reasons': [{'id': r.id, 'name': r.name} for r in self.env['stock.scrap.reason.tag'].search([])],
        }

    def metall_terminal_action(self, action, params=None):
        self.ensure_one()
        params = params or {}
        Wo = self.env['mrp.workorder']
        wo = Wo.browse(params.get('workorder_id')).exists() if params.get('workorder_id') else Wo
        running = Wo.search([('workcenter_id', '=', self.id), ('state', '=', 'progress')]).filtered(
            lambda w: w.time_ids.filtered(lambda t: not t.date_end))
        if action == 'start':
            running.filtered(lambda w: w != wo).end_all()
            self._metall_close_open_event()
            wo.button_start(bypass=True)
        elif action == 'pause':
            running.end_all()
            self._metall_set_state('idle', source='operator')
        elif action == 'finish':
            wo.button_finish()
            self._metall_set_state('idle', source='operator')
        elif action == 'idle':
            running.end_all()
            self._metall_set_state('idle', source='operator')
        elif action == 'down':
            running.end_all()
            reason = self.env['metall.downtime.reason'].browse(params.get('reason_id')).exists()
            self._metall_set_state('down', reason=reason, source='operator')
        elif action == 'off':
            running.end_all()
            self._metall_set_state('off', source='operator')
        elif action == 'waste':
            self.env['metall.waste.entry'].create({
                'workorder_id': wo.id or False,
                'production_id': wo.production_id.id or False,
                'workcenter_id': self.id,
                'entry_type': params.get('entry_type') or 'waste',
                'qty_kg': float(params.get('qty_kg') or 0.0),
                'defect_qty': float(params.get('defect_qty') or 0.0),
                'reason_id': params.get('reason_id') or False,
                'product_id': wo.production_id.move_raw_ids[:1].product_id.id if wo else False,
            })
        return self.metall_terminal_data()

    def _metall_close_open_event(self):
        self.env['metall.machine.event'].sudo().search(
            [('workcenter_id', '=', self.id), ('date_end', '=', False)]).write({'date_end': fields.Datetime.now()})
