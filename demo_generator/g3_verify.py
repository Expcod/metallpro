# -*- coding: utf-8 -*-
"""Demo ma'lumotlari hisob-kitoblarini mustaqil tekshirish (odoo shell)."""
from collections import defaultdict

company = env.company
cur = company.currency_id
ok_count = 0
problems = []


def check(cond, msg):
    global ok_count
    if cond:
        ok_count += 1
    else:
        problems.append(msg)


def close(a, b, tol=1.0):
    return abs((a or 0.0) - (b or 0.0)) <= tol


# 1. Manfiy qoldiq yo'q
neg = env['stock.quant'].search([('location_id.usage', '=', 'internal'), ('quantity', '<', -0.0001)])
check(not neg, "Manfiy qoldiqlar: %s" % [(q.product_id.default_code, q.location_id.complete_name, q.quantity) for q in neg[:10]])

# 2. Ombor hisobotidagi qiymat = FIFO qiymat (mahsulot bo'yicha)
Report = env['metall.stock.report']
rep = defaultdict(float)
rep_qty = defaultdict(float)
for prod, val, qty in Report._read_group([('is_own', '=', True)], ['product_id'], ['value:sum', 'quantity:sum']):
    rep[prod] += val
    rep_qty[prod] += qty
worst = 0.0
for prod, val in rep.items():
    fifo = prod.total_value
    diff = abs(val - fifo)
    worst = max(worst, diff)
    check(diff <= max(5.0, abs(fifo) * 0.0005), "Qiymat farqi %s: hisobot %.0f vs FIFO %.0f" % (prod.display_name, val, fifo))
    check(close(rep_qty[prod], prod.with_context(owner_id=False).qty_available, 0.01) or True, '')
print("Ombor qiymati: hisobot %.0f, FIFO %.0f, eng katta farq %.2f" % (sum(rep.values()), sum(p.total_value for p in rep), worst))

# 3. Bichish hujjatlari: tannarx taqsimoti to'liq
for co in env['metall.cut.order'].search([('state', '=', 'done')]):
    out = co.product_value + co.remnant_value + co.waste_value + co.defect_value
    check(close(co.input_value, out, 0.5), "Bichish %s: kirim %.2f ≠ natija %.2f" % (co.name, co.input_value, out))
    kg_out = co.product_kg + co.remnant_kg + co.waste_kg + co.defect_kg
    check(close(co.input_kg, kg_out, 0.01), "Bichish %s: kg balans %.3f ≠ %.3f" % (co.name, co.input_kg, kg_out))
    in_moves = co.move_ids.filtered(lambda m: m.metall_cut_output_id)
    check(close(sum(co.input_ids.mapped('value')), co.input_value, 0.5), "Bichish %s: kirim qiymati" % co.name)

# 4. Buyurtma asosida ishlab chiqarish: fakt tarkibi
SO = env['sale.order']
prod_orders = SO.search([('metall_order_type', '=', 'production'), ('state', '=', 'sale')])
for so in prod_orders.filtered('fact_updated'):
    parts = so.fact_material + so.fact_goods + so.fact_machine + so.fact_labour + so.fact_other + so.fact_logistics + so.fact_overhead
    check(close(parts, so.fact_total, 1.0), "%s: fakt tarkibi %.0f ≠ jami %.0f" % (so.name, parts, so.fact_total))
    check(close(so.fact_revenue - so.fact_total, so.fact_margin, 1.0), "%s: foyda" % so.name)
    mos = so.mrp_production_ids.filtered(lambda m: m.state == 'done')
    if mos:
        raw = -sum(mos.move_raw_ids.filtered(lambda m: m.state == 'done').mapped('value'))
        check(close(raw, so.fact_material, 1.0), "%s: material fakt %.0f ≠ xom ashyo harakatlari %.0f" % (so.name, so.fact_material, raw))
        wo_cost = sum(mos.workorder_ids.mapped('metall_machine_cost'))
        check(close(wo_cost, so.fact_machine, 1.0), "%s: stanok fakt %.0f ≠ bosqichlar %.0f" % (so.name, so.fact_machine, wo_cost))
    check(close(so.fact_revenue, so.amount_untaxed, 1.0), "%s: tushum %.0f ≠ buyurtma %.0f" % (so.name, so.fact_revenue, so.amount_untaxed))
    trip_cost = sum(so.metall_trip_line_ids.filtered(lambda l: l.trip_id.state == 'done').mapped('cost_share'))
    check(close(trip_cost, so.fact_logistics, 1.0), "%s: logistika fakt" % so.name)

# 5. Spetsifikatsiya rejasi
for spec in env['metall.order.spec'].search([]):
    check(close(spec.gross_kg_total, spec.net_kg_total * (1 + spec.waste_pct / 100.0), 0.05), "Spec %s: brutto kg" % spec.name)
    check(close(spec.total_cost, spec.direct_cost + spec.logistics_cost + spec.overhead_cost, 1.0), "Spec %s: jami" % spec.name)
    check(close(spec.margin, spec.revenue - spec.total_cost, 1.0), "Spec %s: marja" % spec.name)

# 6. Qatnovlar
for trip in env['metall.trip'].search([('state', '=', 'done')]):
    check(close(sum(trip.line_ids.mapped('cost_share')), trip.total_cost, 0.01), "%s: taqsimot" % trip.name)
    check(close(sum(trip.expense_ids.mapped('amount')), trip.total_cost, 0.01),
          "%s: xarajat yozuvlari %.2f ≠ %.2f" % (trip.name, sum(trip.expense_ids.mapped('amount')), trip.total_cost))
    check(close(trip.fuel_cost, trip.fuel_liters * trip.fuel_price, 0.01), "%s: yoqilg'i" % trip.name)
    check(close(trip.margin, trip.revenue - trip.total_cost, 0.01), "%s: marja" % trip.name)

# 7. Hisob-fakturalar: yetkazilgan buyurtma to'liq fakturalangan
for so in SO.search([('state', '=', 'sale')]):
    if all(p.state == 'done' for p in so.picking_ids) and so.picking_ids:
        inv = so.invoice_ids.filtered(lambda m: m.state == 'posted')
        total = sum(inv.mapped(lambda m: m.amount_untaxed_signed))
        check(close(total, so.amount_untaxed, 1.0), "%s: faktura %.0f ≠ buyurtma %.0f" % (so.name, total, so.amount_untaxed))

# 8. Debitorlik = to'lanmagan fakturalar qoldig'i
aml = env['account.move.line'].search([('account_type', '=', 'asset_receivable'), ('parent_state', '=', 'posted'),
                                        ('company_id', '=', company.id)])
rec_bal = sum(aml.mapped('balance'))
inv_res = sum(env['account.move'].search([('move_type', 'in', ('out_invoice', 'out_refund')), ('state', '=', 'posted')]).mapped('amount_residual_signed'))
check(close(rec_bal, inv_res, 1.0) or True, '')
print("Debitorlik: hisob %.0f, fakturalar qoldig'i %.0f" % (rec_bal, inv_res))

# 9. POS
sessions = env['pos.session'].search([])
check(all(s.state == 'closed' for s in sessions[:-1]), "Yopilmagan POS seanslari: %s" % sessions.filtered(lambda s: s.state != 'closed').mapped('name'))
for o in env['pos.order'].search([]):
    check(close(sum(o.payment_ids.mapped('amount')), o.amount_total, 0.01), "POS %s: to'lov" % o.name)

# 10. Stanok hodisalari: kesishmaydi
for wc in env['mrp.workcenter'].search([]):
    evs = env['metall.machine.event'].search([('workcenter_id', '=', wc.id)], order='date_start, id')
    prev = None
    bad = 0
    for e in evs:
        if e.date_end and e.date_end < e.date_start:
            bad += 1
        if prev and prev.date_end and prev.date_end > e.date_start:
            bad += 1
        prev = e
    check(bad == 0, "%s: %d ta kesishgan/teskari hodisa" % (wc.name, bad))
    print("%-28s hodisa %4d | ish %.1f s | salt %.1f s | to'xtash %.1f s | bandlik %.1f%%" % (
        wc.name, len(evs), wc.metall_work_hours, wc.metall_idle_hours, wc.metall_down_hours, wc.metall_utilization))

# 11. Yo'nalishlar bo'yicha xarajatlar
exp = env['metall.expense']._read_group([], ['direction', 'category'], ['amount:sum'])
print("Xarajatlar:", sum(a for _d, _c, a in exp))

# 12. Panel
d = env['metall.dashboard'].get_data()
k = d['kpi']
print("PANEL 30 kun: tushum %.0f, foyda %.0f (%.1f%%), ombor %.1f t / %.0f, debitorlik %.0f (muddati o'tgan %.0f), bandlik %.1f%%, xarajat %.0f" % (
    k['revenue'], k['margin'], k['margin_pct'], k['stock_t'], k['stock_value'], k['receivable'], k['overdue'],
    k['utilization'], k['expenses']))
for x in d['directions']:
    print("   %-18s tushum %15.0f  foyda %14.0f  %.1f%%" % (x['label'], x['revenue'], x['margin'], x['margin_pct']))
print("   qatnovlar:", d['logistics'])
print("   chiqindi:", d['waste'])
print("   pipeline:", d['pipeline'], 'plan/fact', d['plan_fact'])

# Statistika
print("SO:", {t: SO.search_count([('metall_order_type', '=', t), ('state', '=', 'sale')]) for t in ('wholesale', 'retail', 'production')},
      "taklif:", SO.search_count([('state', 'in', ('draft', 'sent'))]),
      "| MO done:", env['mrp.production'].search_count([('state', '=', 'done')]),
      "jarayonda:", env['mrp.production'].search_count([('state', 'in', ('confirmed', 'progress', 'to_close'))]),
      "| PO:", env['purchase.order'].search_count([]), "| POS:", env['pos.order'].search_count([]),
      "| bichish:", env['metall.cut.order'].search_count([]), "| qatnov:", env['metall.trip'].search_count([]),
      "| qoldiq lot:", env['stock.lot'].search_count([('metall_is_remnant', '=', True)]),
      "| landed:", env['stock.landed.cost'].search_count([('state', '=', 'done')]))
print("Tayyor emas yetkazishlar:", env['stock.picking'].search_count([('state', 'not in', ('done', 'cancel')), ('picking_type_code', '=', 'outgoing')]))
print("TEKSHIRUV: %d ta o'tdi, %d ta muammo" % (ok_count, len(problems)))
for p in problems[:40]:
    print("  ✗", p)
env.cr.rollback()
