from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models

DIRECTIONS = [('wholesale', "Ulgurji"), ('retail', "Chakana"), ('production', "Ishlab chiqarish")]
EXP_DIRECTIONS = DIRECTIONS + [('general', "Umumiy")]


class MetallDashboard(models.AbstractModel):
    _name = 'metall.dashboard'
    _description = "Metall ERP rahbariyat paneli"

    # ------------------------------------------------------------------ helpers
    def _metall_bounds(self, date_from, date_to):
        """Foydalanuvchi vaqt mintaqasidagi kunlarni UTC datetime chegaralariga o'tkazish."""
        tz = pytz.timezone(self.env.user.tz or 'Asia/Tashkent')
        d_from = fields.Date.to_date(date_from)
        d_to = fields.Date.to_date(date_to)
        start = tz.localize(datetime.combine(d_from, time.min)).astimezone(pytz.utc).replace(tzinfo=None)
        end = tz.localize(datetime.combine(d_to + timedelta(days=1), time.min)).astimezone(pytz.utc).replace(tzinfo=None)
        return d_from, d_to, start, end, tz

    def _metall_local_date(self, dt, tz):
        return pytz.utc.localize(dt).astimezone(tz).date()

    def _metall_is_delivered(self, so):
        pickings = so.picking_ids.filtered(lambda p: p.state != 'cancel')
        return bool(pickings) and all(p.state == 'done' for p in pickings)

    def _metall_order_margin(self, so, company):
        """Yetkazilgan buyurtma — fakt foyda (FIFO tannarx, stanok, logistika); hali yetkazilmagan —
        ishlab chiqarishda kalkulyatsiya rejasi, savdoda buyurtmadagi kutilgan marja."""
        if so.fact_updated and self._metall_is_delivered(so):
            return so.fact_margin
        if so.metall_order_type == 'production' and so.plan_total:
            return so.plan_margin
        return so.currency_id._convert(so.margin, company.currency_id, company, so.date_order)

    @api.model
    def get_data(self, date_from=None, date_to=None):
        today = fields.Date.context_today(self)
        date_to = date_to or today
        date_from = date_from or (fields.Date.to_date(date_to) - timedelta(days=29))
        d_from, d_to, start, end, tz = self._metall_bounds(date_from, date_to)
        company = self.env.company
        days = (d_to - d_from).days + 1
        weekly = days > 62

        def bucket(d):
            if weekly:
                return d - timedelta(days=d.weekday())
            return d

        buckets = []
        cur = bucket(d_from)
        while cur <= d_to:
            buckets.append(cur)
            cur += timedelta(days=7 if weekly else 1)

        # ------------------------------------------------------ Savdo (SO)
        orders = self.env['sale.order'].search([
            ('state', '=', 'sale'), ('company_id', '=', company.id),
            ('date_order', '>=', start), ('date_order', '<', end)])
        rev = defaultdict(float)
        margin = defaultdict(float)
        trend = {key: defaultdict(float) for key, _l in DIRECTIONS}
        partners = defaultdict(float)
        for so in orders:
            amount = so.currency_id._convert(so.amount_untaxed, company.currency_id, company, so.date_order)
            direction = so.metall_order_type or 'wholesale'
            rev[direction] += amount
            margin[direction] += self._metall_order_margin(so, company)
            trend[direction][bucket(self._metall_local_date(so.date_order, tz))] += amount
            partners[so.partner_id.commercial_partner_id] += amount

        # ------------------------------------------------------ Do'kon (POS)
        pos_lines = self.env['pos.order.line'].search([
            ('order_id.state', 'in', ('paid', 'done')), ('company_id', '=', company.id),
            ('order_id.date_order', '>=', start), ('order_id.date_order', '<', end)])
        pos_rev = pos_cost = 0.0
        for line in pos_lines:
            pos_rev += line.price_subtotal
            pos_cost += line.total_cost
            trend['retail'][bucket(self._metall_local_date(line.order_id.date_order, tz))] += line.price_subtotal
        pos_count = len(pos_lines.order_id)
        rev['retail'] += pos_rev
        margin['retail'] += pos_rev - pos_cost

        revenue_total = sum(rev.values())
        margin_total = sum(margin.values())

        # ------------------------------------------------------ Ombor
        Report = self.env['metall.stock.report']
        type_labels = dict(self.env['product.template']._fields['metall_type']._description_selection(self.env))
        by_type = defaultdict(lambda: [0.0, 0.0])
        for tmpl, kg, val in Report._read_group(
                [('company_id', '=', company.id), ('is_own', '=', True)],
                ['product_tmpl_id'], ['qty_kg:sum', 'value:sum']):
            row = by_type[tmpl.metall_type or 'other']
            row[0] += kg or 0.0
            row[1] += val or 0.0
        stock_rows = sorted(({'type': k, 'label': type_labels.get(k, "Boshqa tovarlar"), 'kg': v[0], 'value': v[1]}
                             for k, v in by_type.items()), key=lambda r: -r['value'])
        stock_kg = sum(r['kg'] for r in stock_rows if r['type'] != 'other')
        stock_value = sum(r['value'] for r in stock_rows)
        customer_kg = sum(Report.search([('company_id', '=', company.id), ('is_own', '=', False)]).mapped('qty_kg'))

        # ------------------------------------------------------ Debitorlik
        aml = self.env['account.move.line'].search([
            ('company_id', '=', company.id), ('account_type', '=', 'asset_receivable'),
            ('parent_state', '=', 'posted'), ('reconciled', '=', False)])
        receivable = sum(aml.mapped('amount_residual'))
        overdue = sum(l.amount_residual for l in aml if l.date_maturity and l.date_maturity < today)
        debtors = defaultdict(float)
        for l in aml:
            debtors[l.partner_id.commercial_partner_id] += l.amount_residual
        top_debtors = sorted(((p, v) for p, v in debtors.items() if v > 0), key=lambda x: -x[1])[:5]

        # ------------------------------------------------------ Stanoklar
        events = self.env['metall.machine.event'].search([
            ('date_start', '<', end), '|', ('date_end', '=', False), ('date_end', '>', start)])
        now = fields.Datetime.now()
        mstats = defaultdict(lambda: defaultdict(float))
        down_reasons = defaultdict(float)
        for ev in events:
            s = max(ev.date_start, start)
            e = min(ev.date_end or now, end)
            hours = max((e - s).total_seconds() / 3600.0, 0.0)
            mstats[ev.workcenter_id][ev.state] += hours
            if ev.state == 'down':
                down_reasons[ev.reason_id.name or "Sababsiz"] += hours
            if ev.state == 'work':
                mstats[ev.workcenter_id]['kg'] += ev.processed_kg or 0.0
        machines = []
        workcenters = self.env['mrp.workcenter'].search([('company_id', 'in', (company.id, False))])
        for wc in workcenters:
            st = mstats.get(wc, {})
            work, idle, down = st.get('work', 0.0), st.get('idle', 0.0), st.get('down', 0.0)
            on = work + idle + down
            machines.append({
                'id': wc.id, 'name': wc.name, 'state': wc.metall_state or 'off',
                'work': round(work, 1), 'idle': round(idle, 1), 'down': round(down, 1),
                'util': round(work / on * 100, 1) if on else 0.0,
                'kg': round(st.get('kg', 0.0)),
            })
        tot_work = sum(m['work'] for m in machines)
        tot_on = sum(m['work'] + m['idle'] + m['down'] for m in machines)
        utilization = round(tot_work / tot_on * 100, 1) if tot_on else 0.0

        # ------------------------------------------------------ Ishlab chiqarish
        prod_orders = self.env['sale.order'].search([
            ('metall_order_type', '=', 'production'), ('company_id', '=', company.id),
            ('state', 'in', ('draft', 'sent', 'sale')),
            ('date_order', '>=', start - timedelta(days=60))])
        pipeline = {
            'calc': len(prod_orders.filtered(lambda o: o.state != 'sale' and o.metall_agreement_state != 'agreed')),
            'agreed': len(prod_orders.filtered(lambda o: o.state != 'sale' and o.metall_agreement_state == 'agreed')),
        }
        mos = self.env['mrp.production'].search([('company_id', '=', company.id), ('state', 'not in', ('cancel',))])
        pipeline['mo_progress'] = len(mos.filtered(lambda m: m.state in ('confirmed', 'progress', 'to_close')))
        pipeline['mo_done'] = len(mos.filtered(
            lambda m: m.state == 'done' and m.date_finished and start <= m.date_finished < end))
        prod_done = orders.filtered(lambda o: o.metall_order_type == 'production' and o.fact_updated
                                    and self._metall_is_delivered(o))
        plan_fact = {
            'plan_margin': sum(prod_done.mapped('plan_margin')),
            'fact_margin': sum(prod_done.mapped('fact_margin')),
            'plan_total': sum(prod_done.mapped('plan_total')),
            'fact_total': sum(prod_done.mapped('fact_total')),
            'count': len(prod_done),
        }

        cuts = self.env['metall.cut.order'].search([
            ('state', '=', 'done'), ('company_id', '=', company.id),
            ('date', '>=', start), ('date', '<', end)])
        wastes = self.env['metall.waste.entry'].search([
            ('date', '>=', start), ('date', '<', end)]) if 'date' in self.env['metall.waste.entry']._fields else \
            self.env['metall.waste.entry'].search([('create_date', '>=', start), ('create_date', '<', end)])
        cut_input = sum(cuts.mapped('input_kg'))
        waste_kg = sum(cuts.mapped('waste_kg')) + sum(wastes.filtered(lambda w: w.entry_type == 'waste').mapped('qty_kg'))
        defect_kg = sum(cuts.mapped('defect_kg')) + sum(wastes.filtered(lambda w: w.entry_type == 'defect').mapped('qty_kg'))
        waste = {
            'input_kg': cut_input,
            'waste_kg': waste_kg,
            'defect_kg': defect_kg,
            'remnant_kg': sum(cuts.mapped('remnant_kg')),
            'waste_pct': round((sum(cuts.mapped('waste_kg')) + sum(cuts.mapped('defect_kg'))) / cut_input * 100, 1)
            if cut_input else 0.0,
            'loss_value': sum(cuts.mapped('defect_value')) + sum(wastes.mapped('value')),
        }

        # ------------------------------------------------------ Logistika
        trips = self.env['metall.trip'].search([
            ('state', '=', 'done'), ('company_id', '=', company.id),
            ('date', '>=', d_from), ('date', '<=', d_to)])
        logistics = {
            'count': len(trips),
            'km': sum(trips.mapped('distance_km')),
            'tons': sum(trips.mapped('weight_kg')) / 1000.0,
            'revenue': sum(trips.mapped('revenue')),
            'cost': sum(trips.mapped('total_cost')),
            'margin': sum(trips.mapped('margin')),
            'fuel_l': sum(trips.mapped('fuel_liters')),
            'loss_trips': len(trips.filtered(lambda t: t.margin < 0)),
        }
        by_vehicle = defaultdict(lambda: [0.0, 0.0, 0])
        for t in trips:
            v = by_vehicle[t.vehicle_id.display_name]
            v[0] += t.revenue
            v[1] += t.total_cost
            v[2] += 1

        # ------------------------------------------------------ Xarajatlar
        expenses = self.env['metall.expense'].search([
            ('company_id', '=', company.id), ('date', '>=', d_from), ('date', '<=', d_to)])
        cat_labels = dict(self.env['metall.expense']._fields['category']._description_selection(self.env))
        exp = defaultdict(lambda: defaultdict(float))
        for e in expenses:
            exp[e.category][e.direction] += e.amount
        expense_total = sum(expenses.mapped('amount'))
        fuel_objects = defaultdict(float)
        fobj_labels = dict(self.env['metall.expense']._fields['fuel_object']._description_selection(self.env))
        for e in expenses.filtered(lambda x: x.category == 'fuel'):
            fuel_objects[fobj_labels.get(e.fuel_object, "Boshqa")] += e.amount

        dir_label = dict(DIRECTIONS)
        return {
            'period': {'from': fields.Date.to_string(d_from), 'to': fields.Date.to_string(d_to),
                       'days': days, 'weekly': weekly},
            'currency': company.currency_id.symbol or "so'm",
            'kpi': {
                'revenue': revenue_total,
                'margin': margin_total,
                'margin_pct': round(margin_total / revenue_total * 100, 1) if revenue_total else 0.0,
                'orders': len(orders),
                'pos_count': pos_count,
                'stock_t': stock_kg / 1000.0,
                'stock_value': stock_value,
                'customer_t': customer_kg / 1000.0,
                'receivable': receivable,
                'overdue': overdue,
                'utilization': utilization,
                'expenses': expense_total,
            },
            'directions': [{
                'key': key, 'label': label, 'revenue': rev[key], 'margin': margin[key],
                'margin_pct': round(margin[key] / rev[key] * 100, 1) if rev[key] else 0.0,
            } for key, label in DIRECTIONS],
            'trend': {
                'labels': [b.strftime('%d.%m') for b in buckets],
                'series': [{'key': key, 'label': dir_label[key], 'data': [round(trend[key].get(b, 0.0)) for b in buckets]}
                           for key, _l in DIRECTIONS],
            },
            'stock': stock_rows,
            'machines': machines,
            'down_reasons': sorted(([k, round(v, 1)] for k, v in down_reasons.items()), key=lambda x: -x[1])[:6],
            'pipeline': pipeline,
            'plan_fact': plan_fact,
            'waste': waste,
            'logistics': logistics,
            'vehicles': [{'name': k, 'revenue': v[0], 'cost': v[1], 'count': v[2]} for k, v in by_vehicle.items()],
            'expenses': {
                'categories': [{'key': c, 'label': cat_labels.get(c, c),
                                'data': [round(exp[c].get(d, 0.0)) for d, _l in EXP_DIRECTIONS]} for c in exp],
                'directions': [l for _d, l in EXP_DIRECTIONS],
                'fuel': sorted(([k, v] for k, v in fuel_objects.items()), key=lambda x: -x[1]),
            },
            'top_customers': [{'id': p.id, 'name': p.display_name, 'amount': v}
                              for p, v in sorted(partners.items(), key=lambda x: -x[1])[:6]],
            'top_debtors': [{'id': p.id, 'name': p.display_name, 'amount': v} for p, v in top_debtors],
        }
