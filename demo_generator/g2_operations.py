# -*- coding: utf-8 -*-
"""Metall ERP demo: 2026-09-28 dan "hozir"gacha xronologik operatsiyalar (odoo shell ichida).

Hammasi haqiqiy Odoo jarayonlari orqali o'tadi (FIFO, hujjatlar, to'lovlar), sanalar freezegun bilan.
"""
import heapq
import itertools
import math
import random
from datetime import date, datetime, time, timedelta

import odoo.tests.common  # noqa: F401  (FakeDatetime ni safe_eval ga ruxsat etadi)
from freezegun.api import freeze_time
from odoo.fields import Command

random.seed(20261208)
admin = env.ref('base.user_admin')
env = env(user=admin.id, context=dict(env.context, lang='uz_UZ', tz='Asia/Tashkent', tracking_disable=True,
                                       mail_notrack=True, mail_create_nolog=True))
ref = env.ref
company = env.company
cur = company.currency_id
kg = ref('uom.product_uom_kgm')
ton = ref('uom.product_uom_ton')

START = date(2026, 9, 28)
import os
NOW = datetime.utcnow().replace(microsecond=0)          # UTC, haqiqiy hozirgi vaqt
if os.environ.get('G2_UNTIL'):
    NOW = datetime.fromisoformat(os.environ['G2_UNTIL'])
DRY = os.environ.get('G2_DRY') == '1'
TODAY = (NOW + timedelta(hours=5)).date()
LOG = []


def log(*a):
    LOG.append(' '.join(str(x) for x in a))


def T(d, h, m=0):
    """Toshkent vaqti → UTC naive."""
    return datetime.combine(d, time(int(h), int(m))) - timedelta(hours=5)


def local(dt):
    return dt + timedelta(hours=5)


def workday(d):
    return d.weekday() != 6


def next_workday(d, n=1):
    while n:
        d += timedelta(days=1)
        if workday(d):
            n -= 1
    return d


# ---------------------------------------------------------------- event queue
Q = []
_cnt = itertools.count()


def at(dt, fn, *a, **k):
    heapq.heappush(Q, (dt, next(_cnt), fn, a, k))


# ---------------------------------------------------------------- master data
PP = env['product.product']
P = {p.default_code: p for p in PP.search([('default_code', '!=', False)])}
METAL = {c: p for c, p in P.items() if p.product_tmpl_id.metall_type and p.product_tmpl_id.metall_type not in ('lom', 'tayyor')}
TOOLS = {c: p for c, p in P.items() if c.startswith('T-')}
WH = {w.code: w for w in env['stock.warehouse'].search([])}
SRG, YNG, DKN = WH['SRG'], WH['YNG'], WH['DKN']
LOC = {l.barcode: l for l in env['stock.location'].search([('barcode', '!=', False)])}
Partner = env['res.partner']
SUP = Partner.search([('name', 'in', ["Sharq Metall Savdo MChJ", "Temir Invest Group MChJ", "Kaspiy Stal Import MChJ",
                                      "Navoiy Prokat Trade MChJ"])], order='id')
TOOL_SUP = Partner.search([('name', '=', "Usta Asbob Distribyutsiya MChJ")])
LOGI_SUP = Partner.search([('name', '=', "Tez Yuk Ekspeditsiya MChJ")])
FUEL_SUP = Partner.search([('name', '=', "Yoqilg'i Servis AYoQSh shoxobchasi")])
pl_whole = env['product.pricelist'].search([('name', '=', "Ulgurji narxlar")])
pl_vip = env['product.pricelist'].search([('name', '=', "Yirik mijozlar (VIP)")])
W_CUST = Partner.search([('name', 'in', ["Baraka Qurilish MChJ", "Yangi Shahar Development MChJ", "Mustahkam Bino MChJ",
                                         "Oltin Vodiy Qurilish MChJ", "Toshkent Montaj Servis MChJ",
                                         "Samarqand Ko'prik Qurilish MChJ", "Ideal Konstruksiya MChJ",
                                         "Farg'ona Temir-Beton MChJ", "Zamin Stroy Invest MChJ", "Buxoro Qurilish Trest MChJ"])],
                        order='id')
P_CUST = Partner.search([('name', 'in', ["AgroMash Servis MChJ", "Lift Texnika MChJ", "Avto Pritsep Zavodi MChJ",
                                         "Mebel Karkas Pro MChJ", "Issiqxona Texnologiyalari MChJ", "Energo Montaj MChJ"])], order='id')
R_CUST = Partner.search([('is_company', '=', False), ('phone', '!=', False), ('name', 'not in', ["Anvar Jo'rayev", "Bahodir Usmonov", "Ilhom Saidov"])], order='id')
MACH = {w.code: w for w in env['mrp.workcenter'].search([])}
LASER, PLASMA, GUIL, PRESS, SAW, WELD = (MACH['LASER'], MACH['PLASMA'], MACH['GUILLO'], MACH['PRESS'], MACH['SAW'], MACH['WELD'])
REASON = {r.code: r for r in env['metall.downtime.reason'].search([])}
SCRAP = {x.split('.')[-1]: ref(x) for x in ('metall_cutting.scrap_reason_tech', 'metall_cutting.scrap_reason_edge',
                                            'metall_cutting.scrap_reason_operator', 'metall_cutting.scrap_reason_program',
                                            'metall_cutting.scrap_reason_material', 'metall_cutting.scrap_reason_machine')}
VEH = env['fleet.vehicle'].search([], order='id')
ISUZU, MAN, LABO = VEH[0], VEH[1], VEH[2]
DELIVERY = ref('metall_logistics.product_delivery_service').product_variant_id
CUTSVC = ref('metall_logistics.product_cutting_service').product_variant_id
bank = env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', company.id)], limit=1)
cash = env['account.journal'].search([('type', '=', 'cash'), ('company_id', '=', company.id)], limit=1)
pos_config = env['pos.config'].search([], limit=1)
PM_CASH = pos_config.payment_method_ids.filtered(lambda m: m.type == 'cash')[:1]
PM_CARD = pos_config.payment_method_ids.filtered(lambda m: m.type == 'bank')[:1]
if not cash:
    cash = env['account.journal'].create({'name': "Kassa (naqd)", 'code': 'KAS', 'type': 'cash', 'company_id': company.id})
if not PM_CASH.journal_id:
    PM_CASH.journal_id = cash
if 'has_received_warning_stock_sms' in company._fields:
    company.has_received_warning_stock_sms = True
# Yetkazishda mijozga SMS yubormaslik (demo — tashqi IAP xizmatiga murojaat bo'lmasin)
company.stock_text_confirmation = False

# Sotuvchilar (foydalanuvchilar)
sales_group = ref('sales_team.group_sale_salesman')
Users = env['res.users'].with_context(no_reset_password=True)
SELLERS = Users.search([('login', 'in', ('murod', 'kamola'))])
if not SELLERS:
    for login, name in (('murod', "Murod Aliyev"), ('kamola', "Kamola Yusupova")):
        SELLERS |= Users.create({'name': name, 'login': login, 'password': login + '123', 'lang': 'uz_UZ',
                                 'tz': 'Asia/Tashkent',
                                 'group_ids': [Command.link(ref('base.group_user').id), Command.link(sales_group.id),
                                               Command.link(ref('stock.group_stock_user').id)]})
    for emp_name, user in zip(("Murod Aliyev", "Kamola Yusupova"), SELLERS):
        env['hr.employee'].search([('name', '=', emp_name)], limit=1).user_id = user

# Landed cost xizmati
LC_PROD = PP.search([('default_code', '=', 'LC-TRANS')], limit=1)
if not LC_PROD:
    LC_PROD = env['product.template'].create({
        'name': "Transport va bojxona xarajatlari (kirim)", 'default_code': 'LC-TRANS', 'type': 'service',
        'landed_cost_ok': True, 'split_method_landed_cost': 'by_weight', 'purchase_ok': True, 'sale_ok': False,
    }).product_variant_id

CITY_KM = {'Toshkent': 45, "Yangiyo'l": 70, 'Chirchiq': 95, 'Qibray': 50, 'Olmaliq': 150, 'Angren': 220,
           'Samarqand': 620, 'Andijon': 700, "Farg'ona": 640, 'Buxoro': 1150, 'Navoiy': 900}
DIESEL, METHANE, GAS = 11800, 4600, 1800


def km_of(partner):
    return CITY_KM.get(partner.city or 'Toshkent', 60)


def price_t(code, d):
    """Xarid narxi so'm/t: bazaviy narx + oyiga ~1,2% o'sish + tebranish."""
    base = METAL[code].product_tmpl_id.standard_price * 1000.0 if code not in BASE_T else BASE_T[code]
    days = (d - START).days
    return round(base * (1 + 0.0004 * days) * random.uniform(0.985, 1.015), -3)


BASE_T = {c: p.product_tmpl_id.standard_price * 1000.0 for c, p in METAL.items()}
BASE_TOOL = {c: p.product_tmpl_id.standard_price for c, p in TOOLS.items()}


def uom_of(product, kind):
    if kind == 'kg':
        return kg
    if kind == 't':
        return ton
    return product.product_tmpl_id.metall_uom_ids.filtered(lambda u: u.metall_kind == kind and u.active)[:1]


def free_kg(product, wh=None):
    ctx = {'warehouse_id': wh.id} if wh else {}
    return product.with_context(**ctx).free_qty


# ================================================================= Xarid
TARGET_T = {  # maqsadli qoldiq, t
    'ARM-08': 22, 'ARM-10': 30, 'ARM-12': 45, 'ARM-14': 32, 'ARM-16': 30, 'ARM-20': 22,
    'KRG-20': 4, 'KRG-30': 5, 'LST-02': 8, 'LST-03': 18, 'LST-04': 26, 'LST-06': 22, 'LST-10': 14, 'LST-304': 2.5,
    'TRB-57': 6, 'TRB-76': 7, 'TRB-108': 8, 'PRF-2020': 5, 'PRF-4020': 7, 'PRF-4040': 8, 'PRF-6040': 8,
    'PRF-8080': 7, 'PRF-100': 8, 'BRC-25': 4, 'BRC-50': 6, 'BRC-63': 6, 'SHV-10': 7, 'SHV-12': 8, 'SHV-16': 8,
    'BLK-20': 9, 'BLK-30': 10, 'PLS-40': 3, 'SIM-65': 16,
}
SUPPLIER_OF = {}
for code in TARGET_T:
    t = METAL[code].product_tmpl_id.metall_type
    SUPPLIER_OF[code] = {'armatura': [0, 1], 'sim': [0, 1], 'list': [2, 3], 'truba': [3, 2], 'profil': [0, 3],
                         'burchak': [1, 0], 'shveller': [1, 3], 'balka': [2, 1], 'krug': [1, 0], 'polosa': [0, 1]}[t]
PENDING_IN = {}   # code -> kg kutilayotgan


def make_po(d, supplier, lines, wh=SRG, lead=2, landed=None):
    """lines: [(product, qty, uom, price_per_uom)]"""
    with freeze_time(T(d, 9, random.randint(0, 50))):
        po = env['purchase.order'].create({
            'partner_id': supplier.id,
            'picking_type_id': wh.in_type_id.id,
            'user_id': admin.id,
            'order_line': [Command.create({'product_id': p.id, 'product_qty': q, 'uom_id': u.id, 'price_unit': pr})
                           for p, q, u, pr in lines],
        })
        po.button_confirm()
    for p, q, u, pr in lines:
        if p.default_code in TARGET_T:
            PENDING_IN[p.default_code] = PENDING_IN.get(p.default_code, 0.0) + u._compute_quantity(q, kg)
    rd = d
    for _i in range(lead):
        rd = next_workday(rd)
    at(T(rd, random.randint(9, 11), random.randint(0, 59)), receive_po, po, landed)
    return po


def receive_po(po, landed):
    d = local(datetime.now()).date()
    for pick in po.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel')):
        for m in pick.move_ids:
            m.quantity = m.product_uom_qty
            m.picked = True
        pick.button_validate()
    for line in po.order_line:
        code = line.product_id.default_code
        if code in PENDING_IN:
            PENDING_IN[code] -= line.uom_id._compute_quantity(line.product_qty, kg)
    po.action_create_invoice()
    bill = po.invoice_ids.filtered(lambda m: m.state == 'draft')
    bill.write({'invoice_date': d, 'ref': 'SF-%s' % random.randint(10000, 99999)})
    bill.action_post()
    if landed:
        amount = landed
        with freeze_time(datetime.now() + timedelta(minutes=30)):
            lbill = env['account.move'].create({
                'move_type': 'in_invoice', 'partner_id': LOGI_SUP.id, 'invoice_date': d,
                'ref': 'TTN-%s' % random.randint(1000, 9999),
                'invoice_line_ids': [Command.create({'product_id': LC_PROD.id, 'name': "Yuk tashish va bojxona: %s" % po.name,
                                                     'quantity': 1, 'price_unit': amount, 'tax_ids': [Command.clear()],
                                                     'is_landed_costs_line': True})],
            })
            lbill.action_post()
            lc = env['stock.landed.cost'].create({
                'date': d,
                'picking_ids': [Command.set(po.picking_ids.filtered(lambda p: p.state == 'done').ids)],
                'vendor_bill_id': lbill.id,
                'cost_lines': [Command.create({'product_id': LC_PROD.id, 'name': LC_PROD.name, 'price_unit': amount,
                                               'split_method': 'by_weight',
                                               'account_id': lbill.invoice_line_ids[0].account_id.id})],
            })
            lc.compute_landed_cost()
            lc.button_validate()
            at(T(next_workday(d, random.randint(3, 8)), 15, 0), pay_bill, lbill)
    at(T(next_workday(d, random.randint(2, 12)), 14, random.randint(0, 59)), pay_bill, bill)


def pay_bill(bill):
    if bill.payment_state in ('paid', 'in_payment'):
        return
    d = local(datetime.now()).date()
    env['account.payment.register'].with_context(active_model='account.move', active_ids=bill.ids).create({
        'payment_date': d, 'journal_id': bank.id})._create_payments()


def plan_purchases(d, opening=False):
    by_sup = {}
    for code, target in TARGET_T.items():
        p = METAL[code]
        have = p.with_context(warehouse_id=SRG.id).free_qty + p.with_context(warehouse_id=YNG.id).free_qty \
            + PENDING_IN.get(code, 0.0)
        need_t = target - have / 1000.0
        if need_t < target * (0.45 if not opening else 1.0) and not opening:
            continue
        if need_t <= 0.5:
            continue
        qty = math.ceil(need_t * random.uniform(1.0, 1.25))
        sup_idx = SUPPLIER_OF[code][0 if random.random() < 0.7 else 1]
        by_sup.setdefault(sup_idx, []).append((p, qty, ton, price_t(code, d)))
    for sup_idx, lines in by_sup.items():
        sup = SUP[sup_idx]
        # armaturaning bir qismi Yangiyo'l omboriga
        arm = [l for l in lines if l[0].product_tmpl_id.metall_type in ('armatura', 'profil')]
        rest = [l for l in lines if l not in arm]
        groups = []
        if arm:
            to_yng = [l for l in arm if random.random() < 0.35]
            to_srg = [l for l in arm if l not in to_yng]
            if to_yng:
                groups.append((YNG, to_yng))
            rest += to_srg
        if rest:
            groups.append((SRG, rest))
        for wh, glines in groups:
            weight_t = sum(q for _p, q, _u, _pr in glines)
            landed = None
            if sup.name.startswith(("Kaspiy", "Navoiy")):
                landed = round(weight_t * random.uniform(180000, 260000), -3)
            make_po(d, sup, glines, wh=wh, lead=1 if opening else random.randint(1, 3), landed=landed)


def plan_tool_purchase(d, opening=False):
    lines = []
    for code, p in TOOLS.items():
        have = p.with_context(warehouse_id=DKN.id).free_qty + PENDING_IN.get(code, 0)
        target = 60 if p.product_tmpl_id.list_price < 50000 else (12 if p.product_tmpl_id.list_price < 300000 else 5)
        if have < target * 0.4 or opening:
            q = target - have
            if q > 0:
                lines.append((p, q, p.uom_id, round(BASE_TOOL[code] * random.uniform(0.98, 1.03), -2)))
                PENDING_IN[code] = PENDING_IN.get(code, 0) + q
    if lines:
        po = make_po(d, TOOL_SUP, lines, wh=DKN, lead=1)
        return po


def shop_transfer(d):
    """Sergeli → do'kon: mayda metall (kg)."""
    codes = ['ARM-08', 'ARM-10', 'ARM-12', 'PRF-2020', 'PRF-4020', 'BRC-25', 'PLS-40', 'LST-02']
    moves = []
    for code in codes:
        p = METAL[code]
        have = p.with_context(warehouse_id=DKN.id).free_qty
        target = 600 if code != 'LST-02' else 400
        if have < target * 0.5:
            q = round(target - have, 0)
            if free_kg(p, SRG) > q + 500:
                moves.append((p, q))
    if not moves:
        return
    with freeze_time(T(d, 8, 40)):
        pick = env['stock.picking'].create({
            'picking_type_id': SRG.int_type_id.id,
            'location_id': SRG.lot_stock_id.id,
            'location_dest_id': DKN.lot_stock_id.id,
            'origin': "Do'kon uchun to'ldirish",
            'move_ids': [Command.create({'product_id': p.id, 'product_uom_qty': q, 'uom_id': kg.id,
                                         'location_id': SRG.lot_stock_id.id, 'location_dest_id': DKN.lot_stock_id.id,
                                         'description_picking': p.display_name}) for p, q in moves],
        })
        pick.action_confirm()
        pick.action_assign()
    with freeze_time(T(d, 9, 30)):
        for m in pick.move_ids:
            m.quantity = m.product_uom_qty
            m.picked = True
        pick.button_validate()


# ================================================================= Savdo
def so_create(d, hh, partner, order_type, lines, wh=SRG, delivery_fee=0.0, cut_fee_qty=0, seller=None, note=None):
    """lines: [(product, qty, uom_kind)]"""
    with freeze_time(T(d, hh, random.randint(0, 59))):
        ol = [Command.create({'product_id': p.id, 'product_uom_qty': q, 'product_uom_id': uom_of(p, k).id})
              for p, q, k in lines]
        if cut_fee_qty:
            ol.append(Command.create({'product_id': CUTSVC.id, 'product_uom_qty': cut_fee_qty}))
        if delivery_fee:
            ol.append(Command.create({'product_id': DELIVERY.id, 'product_uom_qty': 1, 'price_unit': delivery_fee}))
        so = env['sale.order'].create({
            'partner_id': partner.id,
            'metall_order_type': order_type,
            'warehouse_id': wh.id,
            'user_id': (seller or random.choice(SELLERS)).id,
            'order_line': ol,
            'note': note or False,
        })
    return so


def so_confirm(so):
    so.action_confirm()


def so_deliver(so, with_trip=None):
    for pick in so.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel')):
        pick.action_assign()
        ok = all(m.quantity >= m.product_uom_qty - 1e-6 for m in pick.move_ids)
        if not ok:
            for m in pick.move_ids:
                if m.product_id.tracking:
                    continue
                m.quantity = m.product_uom_qty
        for m in pick.move_ids:
            m.picked = True
        res = pick.with_context(skip_backorder=True, picking_ids_not_to_backorder=pick.ids).button_validate()
        if isinstance(res, dict):
            log('validate wizard', so.name, res.get('res_model'))
    d = local(datetime.now()).date()
    inv = so._create_invoices()
    inv.write({'invoice_date': d})
    inv.action_post()
    return inv


def pay_invoice(inv, journal=None):
    if inv.payment_state in ('paid', 'in_payment', 'reversed'):
        return
    d = local(datetime.now()).date()
    env['account.payment.register'].with_context(active_model='account.move', active_ids=inv.ids).create({
        'payment_date': d, 'journal_id': (journal or bank).id})._create_payments()


def schedule_payment(inv, d, partner, retail=False):
    if retail:
        at(T(d, 17, 0), pay_invoice, inv, cash)
        return
    term_days = 30 if partner.property_payment_term_id and '30' in (partner.property_payment_term_id.name or '') else 15
    r = random.random()
    if r < 0.18:
        days = random.randint(0, 3)             # oldindan / darhol
    elif r < 0.78:
        days = random.randint(5, term_days)     # muddatida
    elif r < 0.94:
        days = term_days + random.randint(3, 20)  # kechikib
    else:
        return                                  # to'lanmagan (debitorlik)
    pd = d + timedelta(days=days)
    if not workday(pd):
        pd = next_workday(pd)
    at(T(pd, random.randint(10, 16), random.randint(0, 59)), pay_invoice, inv)


# ----- yetkazib berish va qatnovlar
DELIVERIES = {}   # date -> list of (so, weight_kg)


def delivery_fee_for(partner, weight_kg):
    km = km_of(partner)
    if km <= 60:
        base = 250000 if weight_kg <= 5000 else 450000
    else:
        rate = 5200 if weight_kg <= 5000 else 8800
        base = km * 2 * rate * random.uniform(0.8, 1.05)
    return round(base, -4)


def so_weight(so):
    w = 0.0
    for l in so.order_line:
        tmpl = l.product_id.product_tmpl_id
        if l.product_id.type != 'consu':
            continue
        q = l.product_uom_id._compute_quantity(l.product_uom_qty, l.product_id.uom_id)
        w += q if tmpl.metall_is_kg else q * (tmpl.kg_per_piece or 0.0)
    return w


def run_trips(d):
    items = DELIVERIES.pop(d, [])
    if not items:
        return
    items.sort(key=lambda x: -x[1])
    # MAN — og'ir/viloyat, Isuzu — shahar, Labo — chakana
    runs = []
    for so, w in items:
        if w <= 600 and so.metall_order_type == 'retail':
            veh = LABO
        elif w > 5000 or km_of(so.partner_id) > 200:
            veh = MAN
        else:
            veh = ISUZU
        placed = False
        for r in runs:
            if r['veh'] == veh and r['w'] + w <= veh.metall_capacity_t * 1000 and \
                    (km_of(so.partner_id) <= 100) == (r['km'] <= 100) and len(r['sos']) < 3:
                r['sos'].append(so)
                r['w'] += w
                r['km'] = max(r['km'], km_of(so.partner_id))
                placed = True
                break
        if not placed:
            runs.append({'veh': veh, 'sos': [so], 'w': w, 'km': km_of(so.partner_id)})
    hour = 9
    for r in runs:
        veh = r['veh']
        dist = round(r['km'] * 2 * random.uniform(0.95, 1.12) + 6 * (len(r['sos']) - 1))
        norm = veh.metall_fuel_norm or 15
        liters = round(dist * norm / 100.0 * random.uniform(0.97, 1.14), 1)
        fuel_type = veh.metall_fuel_type or 'diesel'
        price = METHANE if fuel_type == 'methane' else DIESEL
        driver_pay = 120000 if dist < 150 else round(dist * 650, -4)
        other = 0 if dist < 150 else round(random.uniform(40000, 160000), -4)
        trip_at = T(d, hour, random.randint(0, 40))
        hour = min(hour + 2, 16)
        at(trip_at, do_trip, veh, r['sos'], dist, liters, price, fuel_type, driver_pay, other, d)


def do_trip(veh, sos, dist, liters, price, fuel_type, driver_pay, other, d):
    for so in sos:
        inv = so_deliver(so)
        schedule_payment(inv, d, so.partner_id, retail=so.metall_order_type == 'retail')
    odo = veh.odometer
    trip = env['metall.trip'].create({
        'date': d, 'vehicle_id': veh.id, 'driver_id': veh.driver_id.id,
        'route': "Sergeli → " + " → ".join(dict.fromkeys(s.partner_id.city or 'Toshkent' for s in sos)) + " → Sergeli",
        'odometer_start': odo, 'odometer_end': odo + dist,
        'fuel_type': fuel_type, 'fuel_liters': liters, 'fuel_price': price,
        'driver_pay': driver_pay, 'other_cost': other,
        'line_ids': [Command.create({'sale_order_id': so.id,
                                     'picking_id': so.picking_ids.filtered(lambda p: p.state == 'done')[:1].id})
                     for so in sos],
    })
    trip.action_done()


# ----- ulgurji buyurtma
WH_LINES = {
    'armatura': [('t', 2, 14), ('dona', 60, 400)],
    'list': [('pcs', 4, 30)],
    'truba': [('m', 60, 480)],
    'profil': [('pcs', 30, 260)],
    'burchak': [('m', 60, 600)],
    'shveller': [('m', 24, 240), ('pcs', 4, 24)],
    'balka': [('pcs', 3, 20)],
    'krug': [('m', 30, 300)],
    'polosa': [('m', 60, 600)],
    'sim': [('t', 1, 6)],
}


def pick_qty(p, kind, lo, hi):
    if kind == 't':
        return random.randint(lo, hi)
    if kind in ('pcs', 'dona'):
        return random.randint(lo, hi)
    return random.randrange(lo, hi + 1, 6) if kind == 'm' else random.randint(lo, hi)


def make_wholesale(d, hh):
    partner = random.choice(W_CUST)
    nlines = random.choice([1, 1, 2, 2, 3, 4])
    codes = random.sample([c for c in TARGET_T if c != 'LST-304'], nlines)
    lines = []
    wh = SRG
    if all(METAL[c].product_tmpl_id.metall_type in ('armatura', 'profil') for c in codes) and random.random() < 0.45:
        wh = YNG
    for code in codes:
        p = METAL[code]
        t = p.product_tmpl_id.metall_type
        kind, lo, hi = random.choice(WH_LINES[t])
        kind = 'pcs' if kind == 'dona' else kind
        u = uom_of(p, kind)
        if not u:
            continue
        q = pick_qty(p, kind, lo, hi)
        need = u._compute_quantity(q, kg)
        avail = free_kg(p, wh)
        if need > avail * 0.8:
            q = math.floor(avail * 0.5 / u._compute_quantity(1, kg)) if kind != 't' else math.floor(avail * 0.5 / 1000)
            if q <= 0:
                continue
        lines.append((p, q, kind))
    if not lines:
        return
    w = sum(uom_of(p, k)._compute_quantity(q, kg) for p, q, k in lines)
    with_delivery = w <= 20000 and random.random() < 0.62
    fee = delivery_fee_for(partner, w) if with_delivery else 0.0
    so = so_create(d, hh, partner, 'wholesale', lines, wh=wh, delivery_fee=fee)
    if random.random() < 0.07:      # bekor qilingan / javob yo'q takliflar
        return
    conf_at = T(d, hh + 1, random.randint(0, 50)) if random.random() < 0.8 else T(next_workday(d), 9, 30)
    at(conf_at, so_confirm, so)
    dd = local(conf_at).date()
    if with_delivery:
        dd2 = dd if local(conf_at).hour < 13 and random.random() < 0.5 else next_workday(dd)
        at(T(dd2, 7, 30), add_delivery, dd2, so)
    else:
        dd2 = dd if random.random() < 0.6 else next_workday(dd)
        at(T(dd2, random.randint(14, 17), random.randint(0, 59)), pickup, so)


def add_delivery(d, so):
    if so.state != 'sale':
        return
    DELIVERIES.setdefault(d, []).append((so, so_weight(so)))


def pickup(so):
    if so.state != 'sale':
        return
    d = local(datetime.now()).date()
    inv = so_deliver(so)
    schedule_payment(inv, d, so.partner_id, retail=so.metall_order_type == 'retail')


# ----- kesish xizmati bilan ulgurji (bichish hujjati)
CUT_SIZES = [1000, 1200, 1250, 1400, 1500, 2000]


def make_cut_to_size(d, hh):
    code = random.choice(['LST-03', 'LST-04', 'LST-06', 'LST-10', 'LST-04'])
    p = METAL[code]
    tmpl = p.product_tmpl_id
    sheets = random.randint(3, 10)
    if free_kg(p, SRG) < (sheets + 2) * tmpl.kg_per_piece:
        return
    L = random.choice(CUT_SIZES)
    k = int(6000 // (L + 4))
    piece_kg = 1.5 * L / 1000.0 * tmpl.kg_per_m2
    prod_kg = round(sheets * k * piece_kg, 3)
    rest_len = 6000 - k * (L + 4)
    partner = random.choice(W_CUST | P_CUST)
    lines = [(p, prod_kg, 'kg')]
    cuts = sheets * k
    so = so_create(d, hh, partner, 'wholesale', lines, wh=SRG, cut_fee_qty=cuts,
                   delivery_fee=delivery_fee_for(partner, prod_kg) if random.random() < 0.5 else 0.0,
                   note="Mijoz o'lchami: 1500×%d mm, %d dona" % (L, cuts))
    machine = random.choice([GUIL, GUIL, PLASMA, LASER]) if tmpl.metall_thickness <= 6 else random.choice([PLASMA, LASER])
    cut_at = T(d, hh + 1, random.randint(0, 40))
    minutes = sheets * (8 if machine == GUIL else 14 if machine == PLASMA else 10) + 15
    at(cut_at, do_cut, so, p, sheets, L, k, rest_len, machine, minutes)


def do_cut(so, p, sheets, L, k, rest_len, machine, minutes):
    tmpl = p.product_tmpl_id
    input_kg = sheets * tmpl.kg_per_piece
    prod_kg = so.order_line.filtered(lambda l: l.product_id == p).product_uom_qty
    outputs = [Command.create({'output_type': 'product', 'product_id': p.id, 'uom_id': kg.id,
                               'product_uom_qty': prod_kg, 'name': "Kesilgan 1500×%d mm (%d dona)" % (L, sheets * k)})]
    rems = []
    if rest_len >= 400:
        for _i in range(sheets):
            length = rest_len - random.choice([0, 0, 5, 10])
            rems.append((length, 1500, round(length * 1500 / 1e6 * tmpl.kg_per_m2, 3)))
    defect = 0.0
    if random.random() < 0.12:
        if rems:
            defect = rems.pop()[2]          # bitta qoldiq bo'lagi shikastlandi → brak
        else:
            defect = round((input_kg - prod_kg) * 0.4, 3)
    for length, w, rkg in rems:
        outputs.append(Command.create({'output_type': 'remnant', 'length': length, 'width': w,
                                       'product_uom_qty': rkg, 'name': "Qoldiq %d×%d" % (length, w)}))
    if defect:
        outputs.append(Command.create({'output_type': 'defect', 'product_id': p.id, 'uom_id': kg.id,
                                       'product_uom_qty': defect,
                                       'scrap_reason_ids': [Command.set([random.choice([SCRAP['scrap_reason_operator'], SCRAP['scrap_reason_material'], SCRAP['scrap_reason_program']]).id])]}))
    waste_kg = round(input_kg - prod_kg - sum(r[2] for r in rems) - defect, 3)
    if waste_kg > 0:
        outputs.append(Command.create({'output_type': 'waste', 'product_uom_qty': waste_kg,
                                       'scrap_reason_ids': [Command.set([SCRAP['scrap_reason_tech'].id])]}))
    co = env['metall.cut.order'].create({
        'sale_order_id': so.id, 'workcenter_id': machine.id, 'warehouse_id': SRG.id,
        'location_src_id': LOC['SRG-RAW'].id, 'location_dest_id': LOC['SRG-RDY'].id,
        'location_remnant_id': LOC['SRG-REM'].id, 'location_waste_id': LOC['SRG-WST'].id,
        'program_name': "%s_%s_1500x%d.nc" % (machine.code, p.default_code, L),
        'input_ids': [Command.create({'product_id': p.id, 'uom_id': uom_of(p, 'pcs').id, 'product_uom_qty': sheets})],
        'output_ids': outputs,
    })
    co.action_done()
    # stanokda ish (Bodor/sensor/terminal hodisasi)
    start = datetime.now()
    end = start + timedelta(minutes=minutes)
    MACHINE_BOOK.setdefault(machine.id, []).append((start, end))
    src = {'bodor': 'api', 'sensor': 'sensor'}.get(machine.metall_machine_type, 'operator')
    machine._metall_set_state('work', source=src, date=start, program_name=co.program_name,
                              processed_kg=round(input_kg, 1), parts_count=sheets * k,
                              cut_time_hours=round(minutes / 60.0, 2))
    at(end, machine_idle, machine)
    # tasdiqlash va yetkazish
    at(end + timedelta(minutes=20), so_confirm, so)
    d = local(end).date()
    if so.order_line.filtered(lambda l: l.product_id == DELIVERY):
        dd = next_workday(d)
        at(T(dd, 7, 30), add_delivery, dd, so)
    else:
        at(end + timedelta(minutes=60), pickup, so)


def piece_kg_of(tmpl, L):
    return 1.5 * L / 1000.0 * tmpl.kg_per_m2


# ----- chakana buyurtma (telefon / do'kon orqali, Sergelidan)
def make_retail(d, hh):
    partner = random.choice(R_CUST)
    lines = []
    for code in random.sample(['ARM-10', 'ARM-12', 'PRF-2020', 'PRF-4020', 'PRF-4040', 'BRC-25', 'TRB-57', 'PLS-40',
                               'LST-02', 'KRG-20', 'SHV-10'], random.randint(1, 3)):
        p = METAL[code]
        t = p.product_tmpl_id.metall_type
        if t == 'list':
            lines.append((p, random.randint(1, 4), 'pcs'))
        elif t in ('armatura', 'profil'):
            lines.append((p, random.randint(4, 30), 'pcs'))
        else:
            lines.append((p, random.randrange(6, 72, 6), 'm'))
    lines = [(p, q, k) for p, q, k in lines if uom_of(p, k) and free_kg(p, SRG) > uom_of(p, k)._compute_quantity(q, kg) * 2]
    if not lines:
        return
    w = sum(uom_of(p, k)._compute_quantity(q, kg) for p, q, k in lines)
    with_delivery = w <= 600 and random.random() < 0.45
    fee = (150000 if km_of(partner) <= 60 else 300000) if with_delivery else 0.0
    so = so_create(d, hh, partner, 'retail', lines, delivery_fee=fee)
    at(T(d, hh, 50), so_confirm, so)
    if with_delivery:
        dd = d if hh < 12 else next_workday(d)
        at(T(dd, 7, 30), add_delivery, dd, so)
    else:
        at(T(d, hh + 1, random.randint(0, 50)), pickup, so)


def make_remnant_sale(d, hh):
    lots = env['stock.lot'].search([('metall_is_remnant', '=', True), ('product_qty', '>', 0)], limit=30)
    lots = lots.filtered(lambda l: l.product_qty > 0 and any(q.location_id.usage == 'internal' and q.quantity > 0 and not q.reserved_quantity for q in l.quant_ids))
    if not lots:
        return
    lot = random.choice(lots)
    partner = random.choice(R_CUST | P_CUST)
    price = round(lot.product_id.list_price * random.uniform(0.7, 0.8), -2)
    with freeze_time(T(d, hh, random.randint(0, 59))):
        so = env['sale.order'].create({
            'partner_id': partner.id, 'metall_order_type': 'retail', 'warehouse_id': SRG.id,
            'user_id': random.choice(SELLERS).id,
            'order_line': [Command.create({'product_id': lot.product_id.id, 'product_uom_qty': lot.product_qty,
                                           'product_uom_id': kg.id, 'price_unit': price,
                                           'name': "%s — partiya %s (%s)" % (lot.product_id.name, lot.name,
                                                                             lot.display_name)})],
        })
        so.action_confirm()
    at(T(d, hh + 1, 10), pickup, so)


# ================================================================= POS (do'kon)
POS_STATE = {'session': None}


def pos_open(d):
    with freeze_time(T(d, 8, 55)):
        pos_config.open_ui() if False else None
        session = env['pos.session'].create({'config_id': pos_config.id, 'user_id': admin.id})
        session.set_opening_control(0, "")
    POS_STATE['session'] = session


def pos_order(d, hh, mm):
    session = POS_STATE['session']
    if not session:
        return
    items = []
    n = random.choice([1, 1, 2, 2, 3])
    pool = list(TOOLS.values()) * 3 + [METAL[c] for c in ('ARM-08', 'ARM-10', 'ARM-12', 'PRF-2020', 'PRF-4020', 'BRC-25', 'PLS-40')]
    for p in random.sample(pool, n):
        tmpl = p.product_tmpl_id
        if tmpl.metall_type:
            pcs = random.randint(1, 8)
            qty = round(pcs * tmpl.kg_per_piece, 3)
        else:
            qty = random.choice([1, 1, 1, 2, 2, 3, 5, 10]) if tmpl.list_price < 50000 else 1
        if free_kg(p, DKN) < qty:
            continue
        items.append((p, qty))
    if not items:
        return
    partner = random.choice(R_CUST) if random.random() < 0.25 else env['res.partner']
    with freeze_time(T(d, hh, mm)):
        lines = []
        total = 0.0
        tax_total = 0.0
        for p, qty in items:
            price = p.lst_price
            taxes = p.taxes_id.filtered(lambda t: t.company_id == company)
            res = taxes.compute_all(price, cur, qty, product=p)
            lines.append(Command.create({
                'product_id': p.id, 'qty': qty, 'price_unit': price, 'tax_ids': [Command.set(taxes.ids)],
                'price_subtotal': res['total_excluded'], 'price_subtotal_incl': res['total_included'],
                'full_product_name': p.display_name,
            }))
            total += res['total_included']
            tax_total += res['total_included'] - res['total_excluded']
        total = cur.round(total)
        pm = PM_CASH if random.random() < 0.55 else PM_CARD
        order = env['pos.order'].create({
            'session_id': session.id, 'partner_id': partner.id or False, 'lines': lines,
            'amount_tax': cur.round(tax_total), 'amount_total': total, 'amount_paid': total, 'amount_return': 0.0,
            'payment_ids': [Command.create({'payment_method_id': pm.id, 'amount': total, 'payment_date': datetime.now()})],
        })
        order._process_saved_order(False)


def pos_close(d):
    session = POS_STATE['session']
    if not session:
        return
    with freeze_time(T(d, 19, 5)):
        session.action_pos_session_closing_control() if hasattr(session, 'action_pos_session_closing_control') and False else None
        cash_total = sum(session.order_ids.payment_ids.filtered(lambda pm: pm.payment_method_id == PM_CASH).mapped('amount'))
        res = session.close_session_from_ui()
        if isinstance(res, dict) and res.get('status') is False:
            log('pos close', d, res)
    POS_STATE['session'] = None


# ================================================================= Ishlab chiqarish (buyurtma asosida)
SPEC_CATALOG = [
    # nom, chizma, material, net kg/dona, chiqindi %, [(stanok, daq/dona, sozlash)], boshqa so'm/dona, miqdor oralig'i, mijozlar indeksi
    ("Kronshteyn K-120", "K-120", 'LST-04', 2.4, 12, [('LASER', 1.5, 15), ('PRESS', 0.8, 10)], 1500, (100, 300), [1, 4, 5]),
    ("Flanets F-200 (10 mm)", "F-200", 'LST-10', 4.1, 14, [('LASER', 2.6, 20)], 0, (40, 120), [5, 0, 2]),
    ("Lift shaxtasi kronshteyni LK-3", "LK-3", 'LST-06', 3.2, 11, [('LASER', 1.8, 15), ('PRESS', 1.0, 10), ('WELD', 4.0, 10)], 4500, (60, 160), [1]),
    ("Pritsep borti (3 mm)", "PB-3", 'LST-03', 18.5, 9, [('LASER', 6.5, 20), ('PRESS', 3.0, 15), ('WELD', 9.0, 15)], 22000, (10, 30), [2]),
    ("Issiqxona fermasi tugun plitasi", "IT-6", 'LST-06', 1.6, 13, [('PLASMA', 1.1, 15)], 0, (200, 450), [4, 0]),
    ("Zinapoya pog'onasi (AISI 304)", "ZP-304", 'LST-304', 3.9, 10, [('LASER', 3.5, 20), ('PRESS', 1.5, 10)], 6000, (20, 60), [3, 1]),
    ("Ustun asosi (baza plita 300×300)", "BP-300", 'LST-10', 7.8, 8, [('PLASMA', 2.4, 15), ('WELD', 6.0, 10)], 9000, (30, 80), [5, 0]),
    ("Mebel karkasi (profil 20×20)", "MK-20", 'PRF-2020', 4.2, 5, [('SAW', 2.0, 10), ('WELD', 9.0, 10)], 12000, (40, 100), [3]),
    ("Panel karkasi 1200×600 (profil 40×20)", "PK-1200", 'PRF-4020', 9.6, 6, [('SAW', 3.0, 10), ('WELD', 12.0, 15)], 15000, (20, 50), [4, 3]),
    ("Kabel lotogi tayanchi", "KT-2", 'LST-03', 1.9, 12, [('PLASMA', 1.0, 10), ('PRESS', 0.7, 10)], 2500, (150, 350), [5]),
]
MACHINE_BOOK = {}   # wc.id -> [(start, end)]
MACHINE_FREE = {}   # wc.id -> datetime (rejalashtirish uchun)
SHIFT = (8, 18)


def slot(wc, earliest, minutes):
    """Smena ichida stanokdagi birinchi bo'sh oraliq."""
    t = max(earliest, MACHINE_FREE.get(wc.id, earliest))
    while True:
        ld = local(t)
        day = ld.date()
        if not workday(day):
            t = T(next_workday(day), SHIFT[0], 30)
            continue
        if ld.hour < SHIFT[0] or (ld.hour == SHIFT[0] and ld.minute < 30):
            t = T(day, SHIFT[0], 30)
            continue
        end = t + timedelta(minutes=minutes)
        if local(end) > datetime.combine(day, time(SHIFT[1], 0)):
            if minutes > 560:
                return t, end
            t = T(next_workday(day), SHIFT[0], 30)
            continue
        return t, end


def make_production(d, hh):
    tpl = random.choice(SPEC_CATALOG)
    name, drawing, mat_code, net, waste, ops, other, (qlo, qhi), cust_idx = tpl
    partner = P_CUST[random.choice(cust_idx)]
    qty = random.randrange(qlo, qhi + 1, 10)
    material = METAL[mat_code]
    gross_needed = qty * net * (1 + waste / 100.0) * 1.1
    if free_kg(material, SRG) < gross_needed:
        # material yetmasa — shoshilinch xarid
        make_po(d, SUP[SUPPLIER_OF[mat_code][0]], [(material, math.ceil(gross_needed / 1000.0) + 1, ton, price_t(mat_code, d))],
                lead=1)
    specs = [Command.create({
        'name': name, 'drawing_ref': drawing, 'qty': qty, 'material_id': material.id, 'net_kg_unit': net,
        'waste_pct': waste, 'other_cost_unit': other,
        'operation_ids': [Command.create({'workcenter_id': MACH[w].id, 'minutes_unit': m, 'setup_minutes': s})
                          for w, m, s in ops],
    })]
    if random.random() < 0.3:   # ikkinchi pozitsiya
        tpl2 = random.choice([t for t in SPEC_CATALOG if t is not tpl and t[2].startswith('LST') and t[2] != 'LST-304'])
        q2 = random.randrange(tpl2[7][0], tpl2[7][1] + 1, 10) // 2
        specs.append(Command.create({
            'name': tpl2[0], 'drawing_ref': tpl2[1], 'qty': q2, 'material_id': METAL[tpl2[2]].id,
            'net_kg_unit': tpl2[3], 'waste_pct': tpl2[4], 'other_cost_unit': tpl2[6],
            'operation_ids': [Command.create({'workcenter_id': MACH[w].id, 'minutes_unit': m, 'setup_minutes': s})
                              for w, m, s in tpl2[5]],
        }))
    km = km_of(partner)
    plan_log = 350000 if km <= 60 else round(km * 2 * 6000, -4)
    with freeze_time(T(d, hh, random.randint(0, 50))):
        so = env['sale.order'].create({
            'partner_id': partner.id, 'metall_order_type': 'production', 'warehouse_id': SRG.id,
            'user_id': random.choice(SELLERS).id, 'metall_plan_logistics': plan_log,
            'metall_overhead_pct': 5.0, 'metall_margin_target_pct': random.choice([22.0, 25.0, 25.0, 28.0]),
            'metall_spec_ids': specs,
        })
        att = env['ir.attachment'].create({
            'name': "%s.pdf" % drawing, 'res_model': 'sale.order', 'res_id': so.id, 'mimetype': 'application/pdf',
            'raw': b"%PDF-1.4\n% chizma namunasi\n",
        })
        so.metall_drawing_ids = [Command.link(att.id)]
    at(T(d, hh + 2, random.randint(0, 50)), prod_calculate, so)
    agree_day = next_workday(d, random.choice([1, 1, 2, 3]))
    if random.random() < 0.1:
        return   # mijoz rad etdi / kelishilmagan qoldi
    at(T(agree_day, random.randint(10, 15), random.randint(0, 59)), prod_agree, so)


def prod_calculate(so):
    for spec in so.metall_spec_ids:
        # narxni kelishish: tavsiya narxdan −3%…+2%
        spec.price_unit = round(spec.price_suggested * random.uniform(0.97, 1.02), -2)
    so.action_metall_calculate()


def prod_agree(so):
    so.action_metall_agree()
    so.action_confirm()
    now = datetime.now()
    for mo in so.mrp_production_ids:
        start_after = T(next_workday(local(now).date()), 8, 30)
        prev_end = start_after
        wos = mo.workorder_ids.sorted(lambda w: (w.operation_id.sequence, w.id))
        for wo in wos:
            factor = random.triangular(0.9, 1.35, 1.03)
            minutes = max(wo.duration_expected * factor, 5)
            s, e = slot(wo.workcenter_id, prev_end + timedelta(minutes=10), minutes)
            MACHINE_FREE[wo.workcenter_id.id] = e + timedelta(minutes=random.randint(5, 25))
            MACHINE_BOOK.setdefault(wo.workcenter_id.id, []).append((s, e))
            at(s, wo_start, wo)
            at(e, wo_finish, wo)
            prev_end = e
        at(prev_end + timedelta(minutes=15), mo_done, mo, so)


def wo_start(wo):
    if wo.state in ('done', 'cancel'):
        return
    wo.button_start(bypass=True)


def wo_finish(wo):
    if wo.state in ('done', 'cancel'):
        return
    # chiqindi / brak qayd etish (terminal orqali)
    if random.random() < 0.35:
        mo = wo.production_id
        raw = mo.move_raw_ids[:1]
        env['metall.waste.entry'].create({
            'entry_type': 'waste', 'workorder_id': wo.id, 'production_id': mo.id,
            'product_id': raw.product_id.id, 'qty_kg': round(random.uniform(3, 25), 1),
            'reason_id': random.choice([SCRAP['scrap_reason_tech'], SCRAP['scrap_reason_edge']]).id,
            'operator_id': admin.id,
        })
    if random.random() < 0.12:
        mo = wo.production_id
        unit_kg = mo.product_id.product_tmpl_id.kg_per_piece or 1.0
        n = random.randint(1, 3)
        env['metall.waste.entry'].create({
            'entry_type': 'defect', 'workorder_id': wo.id, 'production_id': mo.id,
            'product_id': mo.product_id.id, 'qty_kg': round(unit_kg * n, 2), 'defect_qty': n,
            'reason_id': random.choice([SCRAP['scrap_reason_operator'], SCRAP['scrap_reason_program'], SCRAP['scrap_reason_machine']]).id,
            'operator_id': admin.id,
        })
    wo.button_finish()
    wo.workcenter_id._metall_set_state('idle', source='operator', date=datetime.now())


def mo_done(mo, so):
    if mo.state in ('done', 'cancel'):
        return
    mo.action_assign()
    mo.qty_producing = mo.product_qty
    mo._set_qty_producing()
    for m in mo.move_raw_ids:
        factor = random.triangular(0.97, 1.08, 1.0)
        m.quantity = round(m.product_uom_qty * factor, 2)
        m.picked = True
    res = mo.with_context(skip_redirection=True, skip_consumption=True).button_mark_done()
    if isinstance(res, dict) and res.get('res_model'):
        log('mo wizard', mo.name, res.get('res_model'))
    d = local(datetime.now()).date()
    dd = next_workday(d)
    if km_of(so.partner_id) <= 300:
        at(T(dd, 7, 30), add_delivery_prod, dd, so)
    else:
        at(T(dd, 15, 0), pickup, so)


def add_delivery_prod(d, so):
    if not so.order_line.filtered(lambda l: l.product_id == DELIVERY):
        w = so_weight(so)
        fee = delivery_fee_for(so.partner_id, w)
        so.order_line = [Command.create({'product_id': DELIVERY.id, 'product_uom_qty': 1, 'price_unit': fee})]
    DELIVERIES.setdefault(d, []).append((so, so_weight(so)))


# ================================================================= Stanoklar kunlik holati
TARGET_UTIL = {'LASER': 0.74, 'PLASMA': 0.58, 'GUILLO': 0.46, 'PRESS': 0.42, 'SAW': 0.55, 'WELD': 0.6}
DOWN_REASONS = {
    'LASER': ['SETUP', 'SETUP', 'NO_GAS', 'MAINTENANCE', 'NO_MATERIAL', 'NO_POWER', 'BREAKDOWN'],
    'PLASMA': ['SETUP', 'NO_GAS', 'BREAKDOWN', 'NO_OPERATOR', 'NO_POWER', 'MAINTENANCE'],
    'GUILLO': ['NO_OPERATOR', 'SETUP', 'MAINTENANCE', 'NO_MATERIAL'],
    'PRESS': ['SETUP', 'SETUP', 'NO_OPERATOR', 'BREAKDOWN'],
    'SAW': ['NO_MATERIAL', 'SETUP', 'BREAKDOWN', 'MAINTENANCE'],
    'WELD': ['NO_OPERATOR', 'NO_MATERIAL', 'NO_POWER'],
}


def machine_idle(wc):
    wc._metall_set_state('idle', source={'bodor': 'api', 'sensor': 'sensor'}.get(wc.metall_machine_type, 'operator'),
                         date=datetime.now())


def machine_state(wc, state, reason=None, **extra):
    src = {'bodor': 'api', 'sensor': 'sensor'}.get(wc.metall_machine_type, 'operator')
    wc._metall_set_state(state, reason=reason, source=src, date=datetime.now(), **extra)


def plan_machine_day(d):
    """Smena boshida: band oraliqlar orasini to'xtash / salt yurish / filler ish bilan to'ldirish."""
    s0, s1 = T(d, SHIFT[0], 0), T(d, SHIFT[1], 0)
    for code, wc in MACH.items():
        at(s0 + timedelta(minutes=random.randint(0, 12)), machine_state, wc, 'idle')
        at(s1 + timedelta(minutes=random.randint(0, 20)), machine_state, wc, 'off')
        busy = sorted([(a, b) for a, b in MACHINE_BOOK.get(wc.id, []) if a < s1 and b > s0])
        busy_min = sum((min(b, s1) - max(a, s0)).total_seconds() / 60 for a, b in busy)
        # bo'sh oraliqlar
        gaps = []
        cur_t = s0 + timedelta(minutes=20)
        for a, b in busy:
            if a - cur_t > timedelta(minutes=40):
                gaps.append([cur_t + timedelta(minutes=5), a - timedelta(minutes=5)])
            cur_t = max(cur_t, b + timedelta(minutes=10))
        if s1 - cur_t > timedelta(minutes=40):
            gaps.append([cur_t, s1 - timedelta(minutes=15)])
        target = TARGET_UTIL[code] * 600 * random.uniform(0.8, 1.15)
        filler_needed = max(target - busy_min, 0) if wc.metall_machine_type in ('bodor', 'sensor') or code in ('GUILLO', 'WELD', 'PRESS') else 0
        # to'xtash
        if random.random() < (0.38 if code in ('LASER', 'PLASMA') else 0.25) and gaps:
            g = random.choice(gaps)
            span = (g[1] - g[0]).total_seconds() / 60
            if span > 50:
                dur = min(random.choice([20, 30, 45, 60, 90, 120]), span - 10)
                st = g[0] + timedelta(minutes=random.uniform(0, span - dur))
                rc = random.choice(DOWN_REASONS[code])
                at(st, machine_state, wc, 'down', REASON[rc])
                at(st + timedelta(minutes=dur), machine_state, wc, 'idle')
                if rc == 'BREAKDOWN':
                    at(st + timedelta(minutes=dur + 1), add_expense, d, 'repair', 'production',
                       round(random.uniform(800000, 4500000), -4), "Ta'mir: %s" % wc.name, workcenter=wc)
                if rc == 'NO_POWER':
                    lit = round(dur / 60 * random.uniform(14, 22), 1)
                    at(st + timedelta(minutes=dur + 1), add_fuel, d, 'machine', 'diesel', lit, DIESEL, 'production',
                       "Generator (elektr o'chganda): %s" % wc.name, workcenter=wc)
                gaps.remove(g)
                if st - g[0] > timedelta(minutes=40):
                    gaps.append([g[0], st - timedelta(minutes=5)])
                if g[1] - (st + timedelta(minutes=dur)) > timedelta(minutes=40):
                    gaps.append([st + timedelta(minutes=dur + 5), g[1]])
        # filler ish (API/sensor ish sikllari, ichki buyurtmalar)
        random.shuffle(gaps)
        for g in gaps:
            if filler_needed < 20:
                break
            span = (g[1] - g[0]).total_seconds() / 60
            if span < 30:
                continue
            dur = min(span * random.uniform(0.55, 0.92), filler_needed)
            st = g[0] + timedelta(minutes=random.uniform(0, span - dur))
            kgp = round(dur / 60 * random.uniform(250, 700), 1) if code in ('LASER', 'PLASMA', 'GUILLO', 'SAW') else 0
            at(st, machine_state, wc, 'work', program_name="JOB-%s-%04d" % (code, random.randint(1, 9999)),
               processed_kg=kgp, parts_count=random.randint(5, 120), cut_time_hours=round(dur / 60, 2),
               energy_kwh=round(dur / 60 * (wc.metall_power_kw or 5) * 0.8, 1))
            at(st + timedelta(minutes=dur), machine_state, wc, 'idle')
            filler_needed -= dur


# ================================================================= Xarajatlar
def add_expense(d, category, direction, amount, name, **kw):
    vals = {'date': d, 'category': category, 'direction': direction, 'name': name, 'company_id': company.id}
    if kw.get('workcenter'):
        vals['workcenter_id'] = kw['workcenter'].id
    if kw.get('vehicle'):
        vals['vehicle_id'] = kw['vehicle'].id
    if kw.get('partner'):
        vals['partner_id'] = kw['partner'].id
    e = env['metall.expense'].create(vals)
    e.amount = amount


def add_fuel(d, obj, ftype, liters, price, direction, name, **kw):
    vals = {'date': d, 'category': 'fuel', 'direction': direction, 'name': name, 'fuel_object': obj,
            'fuel_type': ftype, 'liters': liters, 'price_unit': price, 'company_id': company.id,
            'partner_id': FUEL_SUP.id}
    if kw.get('workcenter'):
        vals['workcenter_id'] = kw['workcenter'].id
    if kw.get('vehicle'):
        vals['vehicle_id'] = kw['vehicle'].id
    env['metall.expense'].create(vals)


def monthly_expenses(d):
    """Oy oxirida: ish haqi, ijara, elektr energiya."""
    m = d.strftime('%m.%Y')
    for direction, amount in (('wholesale', 148e6), ('retail', 41e6), ('production', 214e6), ('general', 126e6)):
        add_expense(d, 'salary', direction, round(amount * random.uniform(0.97, 1.03), -4), "Ish haqi %s" % m)
    add_expense(d, 'rent', 'retail', 18e6, "Do'kon ijarasi %s" % m)
    add_expense(d, 'rent', 'wholesale', 25e6, "Yangiyo'l ombori ijarasi %s" % m)
    for direction, amount in (('production', 96e6), ('wholesale', 11e6), ('retail', 3.8e6), ('general', 5.5e6)):
        add_expense(d, 'energy', direction, round(amount * random.uniform(0.92, 1.08), -4), "Elektr energiya %s" % m)
    add_expense(d, 'other', 'general', round(random.uniform(6e6, 9e6), -4), "Bank xizmatlari, aloqa, ofis %s" % m)


def weekly_expenses(d):
    # yuklagich va avtokran yoqilg'isi (ulgurji ombor)
    add_fuel(d, 'machinery', 'diesel', round(random.uniform(260, 340), 1), DIESEL, 'wholesale',
             "Yuklagich va avtokran (Sergeli)")
    add_fuel(d, 'machinery', 'diesel', round(random.uniform(80, 130), 1), DIESEL, 'wholesale',
             "Yuklagich (Yangiyo'l)")
    if d.month in (11, 12, 1, 2, 3) or (d.month == 10 and d.day > 25):
        add_fuel(d, 'heating', 'gas', round(random.uniform(1800, 2600)), GAS, 'production', "Sex isitish (gaz qozon)")
        add_fuel(d, 'heating', 'gas', round(random.uniform(350, 520)), GAS, 'retail', "Do'kon isitish")
        add_fuel(d, 'heating', 'gas', round(random.uniform(300, 450)), GAS, 'general', "Ofis isitish")
    # lazer uchun texnik gaz (azot / kislorod) — stanok energiyasi
    add_expense(d, 'energy', 'production', round(random.uniform(5.5e6, 8e6), -4), "Texnik gaz (N₂/O₂) — lazer va plazma",
                workcenter=LASER)


# ================================================================= Mijoz xomashyosi (masnuliyat saqlash)
def customer_material(d, partner, product, sheets):
    with freeze_time(T(d, 10, 15)):
        cust_loc = ref('stock.stock_location_customers')
        pick = env['stock.picking'].create({
            'picking_type_id': SRG.in_type_id.id, 'partner_id': partner.id, 'owner_id': partner.id,
            'location_id': cust_loc.id, 'location_dest_id': LOC['SRG-CUS'].id,
            'origin': "Buyurtmachi xomashyosi (mas'uliyatli saqlash)",
            'move_ids': [Command.create({'product_id': product.id, 'product_uom_qty': sheets,
                                         'uom_id': uom_of(product, 'pcs').id, 'location_id': cust_loc.id,
                                         'location_dest_id': LOC['SRG-CUS'].id,
                                         'description_picking': product.display_name})],
        })
        pick.action_confirm()
        for m in pick.move_ids:
            m.quantity = m.product_uom_qty
            m.picked = True
        for ml in pick.move_line_ids:
            ml.owner_id = partner.id
            ml.location_dest_id = LOC['SRG-CUS'].id
        pick.button_validate()


# ================================================================= Asosiy sikl
def plan_day(d):
    wd = d.weekday()
    if not workday(d):
        return
    # xaridlar: dushanba va payshanba + boshlang'ich
    if d == START:
        plan_purchases(d, opening=True)
        plan_tool_purchase(d, opening=True)
        return
    if d < date(2026, 10, 1):
        return
    if wd in (0, 3):
        at(T(d, 8, 20), plan_purchases, d)
    if wd == 1:
        at(T(d, 8, 25), plan_tool_purchase, d)
    if wd in (1, 4):
        at(T(d, 8, 30), shop_transfer, d)
    at(T(d, 7, 0), plan_machine_day, d)
    # do'kon
    at(T(d, 8, 50), pos_open, d)
    for _i in range(random.randint(6, 14)):
        at(T(d, random.randint(9, 18), random.randint(0, 59)), pos_order, d, random.randint(9, 18), random.randint(0, 59))
    at(T(d, 19, 0), pos_close, d)
    # ulgurji
    for _i in range(random.choice([2, 3, 3, 4, 4, 5]) if wd != 5 else random.randint(1, 2)):
        hh = random.randint(9, 15)
        at(T(d, hh, 0), make_wholesale, d, hh)
    if random.random() < 0.55:
        hh = random.randint(9, 13)
        at(T(d, hh, 0), make_cut_to_size, d, hh)
    for _i in range(random.randint(1, 3)):
        hh = random.randint(9, 16)
        at(T(d, hh, 0), make_retail, d, hh)
    if random.random() < 0.3:
        at(T(d, 15, 0), make_remnant_sale, d, 15)
    # buyurtma asosida ishlab chiqarish
    if random.random() < (0.55 if wd < 5 else 0.2):
        hh = random.randint(10, 14)
        at(T(d, hh, 0), make_production, d, hh)
    # qatnovlar (shu kun yetkazishlar to'plangach)
    at(T(d, 8, 0), run_trips, d)
    # xarajatlar
    if wd == 5:
        at(T(d, 17, 30), weekly_expenses, d)
    nd = d + timedelta(days=1)
    if nd.month != d.month or (nd.day == 1):
        at(T(d, 18, 30), monthly_expenses, d)


# boshlang'ich + kunlik rejalar
d = START
while d <= TODAY:
    at(T(d, 6, 30) if d != START else T(d, 8, 0), plan_day, d)
    d += timedelta(days=1)
# mijoz xomashyosi
at(T(date(2026, 10, 14), 10, 0), customer_material, date(2026, 10, 14), P_CUST[1], METAL['LST-304'], 12)
at(T(date(2026, 11, 6), 10, 0), customer_material, date(2026, 11, 6), P_CUST[2], METAL['LST-03'], 20)
at(T(date(2026, 11, 27), 10, 0), customer_material, date(2026, 11, 27), P_CUST[5], METAL['LST-10'], 8)

n = 0
errors = 0
last_commit_day = None
while Q:
    dt, _c, fn, a, k = heapq.heappop(Q)
    if dt > NOW:
        break
    with freeze_time(dt):
        try:
            with env.cr.savepoint():
                fn(*a, **k)
        except Exception as e:  # noqa: BLE001
            errors += 1
            log('ERR', dt, fn.__name__, type(e).__name__, str(e)[:300])
            if errors <= 15:
                import traceback
                traceback.print_exc()
    n += 1
    day = local(dt).date()
    if day != last_commit_day:
        if not DRY:
            env.cr.commit()
        last_commit_day = day
        if day.day in (1, 15):
            print('...', day, 'events', n, 'errors', errors, flush=True)
if DRY:
    env.cr.rollback()
else:
    env.cr.commit()
print('DONE events', n, 'errors', errors, 'pending', len(Q))
for line in LOG[-60:]:
    print(line)
