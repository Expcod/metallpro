# -*- coding: utf-8 -*-
"""Metall ERP demo: ma'lumotnomalar (odoo shell ichida ishlaydi)."""
import random
random.seed(20261201)
Command = __import__('odoo').fields.Command

company = env.company
ref = env.ref
kg = ref('uom.product_uom_kgm')
ton = ref('uom.product_uom_ton')
unit = ref('uom.product_uom_unit')

# ------------------------------------------------------------------ umumiy sozlamalar
company.write({'cost_method': 'fifo'}) if 'cost_method' in company._fields else None
ref('uom.product_uom_unit').with_context(lang='uz_UZ').name = 'dona'
ref('uom.product_uom_unit').with_context(lang='en_US').name = 'Units'
_sv = {
    'group_stock_multi_locations': True,
    'group_stock_adv_location': True,
    'group_stock_production_lot': True,
    'group_stock_tracking_owner': True,
    'group_uom': True,
    'group_mrp_routings': True,
    'group_product_pricelist': True,
}
_rcs = env['res.config.settings']
print('missing settings:', [k for k in _sv if k not in _rcs._fields])
settings = _rcs.create({k: v for k, v in _sv.items() if k in _rcs._fields})
settings.execute()
if 'account_use_credit_limit' in company._fields:
    company.account_use_credit_limit = True
company.write({'phone': '+998 71 200 45 45', 'email': 'info@metall-demo.uz', 'website': 'www.metall-demo.uz',
               'zip': '100000'})
admin = ref('base.user_admin')
admin.write({'name': "Rahbar (Administrator)", 'lang': 'uz_UZ', 'tz': 'Asia/Tashkent'})
admin.password = 'admin'

# ------------------------------------------------------------------ kategoriyalar
Categ = env['product.category']
all_c = ref('product.product_category_goods')
c_metal = Categ.create({'name': "Metall prokat", 'parent_id': all_c.id})
CAT = {}
for key, name in [('armatura', "Armatura"), ('krug', "Doira (krug)"), ('list', "List"), ('truba', "Quvurlar"),
                  ('profil', "Profil quvurlar"), ('burchak', "Burchak"), ('shveller', "Shveller"), ('balka', "Qo'shtavr"),
                  ('polosa', "Polosa"), ('sim', "Sim (katanka)")]:
    CAT[key] = Categ.create({'name': name, 'parent_id': c_metal.id})
c_tools = Categ.create({'name': "Asbob-uskunalar (do'kon)", 'parent_id': all_c.id})
c_cons = Categ.create({'name': "Sarf materiallari", 'parent_id': all_c.id})
for c in Categ.search([]):
    c.property_cost_method = 'fifo'

# ------------------------------------------------------------------ omborlar va zonalar
Loc = env['stock.location']
WH = env['stock.warehouse']
srg = WH.search([('company_id', '=', company.id)], limit=1)
srg.write({'name': "Asosiy ombor (Sergeli)", 'code': 'SRG'})
srg.partner_id = company.partner_id
yng = WH.create({'name': "Ombor-2 (Yangiyo'l)", 'code': 'YNG', 'company_id': company.id})
dkn = WH.create({'name': "Do'kon (Chilonzor)", 'code': 'DKN', 'company_id': company.id})

def zone(parent, name, z, barcode=None):
    return Loc.create({'name': name, 'location_id': parent.id, 'usage': 'internal', 'metall_zone': z,
                       'barcode': barcode})

Z = {}
s = srg.lot_stock_id
Z['raw'] = zone(s, "Xomashyo (list)", 'raw', 'SRG-RAW')
Z['wh'] = zone(s, "Ulgurji savdo", 'wholesale', 'SRG-WHS')
Z['a1'] = zone(Z['wh'], "A-1 Armatura", 'wholesale', 'SRG-A1')
Z['a2'] = zone(Z['wh'], "A-2 Quvur va profil", 'wholesale', 'SRG-A2')
Z['a3'] = zone(Z['wh'], "A-3 Burchak, shveller, balka", 'wholesale', 'SRG-A3')
Z['a4'] = zone(Z['wh'], "A-4 Doira, polosa, sim", 'wholesale', 'SRG-A4')
Z['ready'] = zone(s, "Tayyor mahsulot", 'ready', 'SRG-RDY')
Z['remnant'] = zone(s, "Qoldiq bo'laklar", 'remnant', 'SRG-REM')
Z['waste'] = zone(s, "Chiqindi (lom)", 'waste', 'SRG-WST')
Z['cust'] = zone(s, "Buyurtmachi xomashyosi", 'customer', 'SRG-CUS')
Z['y_wh'] = zone(yng.lot_stock_id, "Ulgurji savdo", 'wholesale', 'YNG-WHS')
Z['y_b1'] = zone(Z['y_wh'], "B-1 Armatura", 'wholesale', 'YNG-B1')
Z['y_b2'] = zone(Z['y_wh'], "B-2 Profil", 'wholesale', 'YNG-B2')
Z['shop'] = zone(dkn.lot_stock_id, "Savdo zali", 'shop', 'DKN-HALL')

PUT = env['stock.putaway.rule']
for key, loc in [('armatura', Z['a1']), ('truba', Z['a2']), ('profil', Z['a2']), ('burchak', Z['a3']),
                 ('shveller', Z['a3']), ('balka', Z['a3']), ('krug', Z['a4']), ('polosa', Z['a4']), ('sim', Z['a4']),
                 ('list', Z['raw'])]:
    PUT.create({'location_in_id': s.id, 'location_out_id': loc.id, 'category_id': CAT[key].id, 'company_id': company.id})
    if key in ('armatura',):
        PUT.create({'location_in_id': yng.lot_stock_id.id, 'location_out_id': Z['y_b1'].id, 'category_id': CAT[key].id,
                    'company_id': company.id})
    if key in ('profil', 'truba'):
        PUT.create({'location_in_id': yng.lot_stock_id.id, 'location_out_id': Z['y_b2'].id, 'category_id': CAT[key].id,
                    'company_id': company.id})
custom_categ = ref('metall_production.product_category_custom')
PUT.create({'location_in_id': s.id, 'location_out_id': Z['ready'].id, 'category_id': custom_categ.id, 'company_id': company.id})
PUT.create({'location_in_id': dkn.lot_stock_id.id, 'location_out_id': Z['shop'].id, 'category_id': all_c.id, 'company_id': company.id})

# ------------------------------------------------------------------ markalar
G = {g.name: g for g in env['metall.grade'].search([])}

# ------------------------------------------------------------------ metall mahsulotlar
PT = env['product.template']
PROD = {}
# (kod, nom, tur, marka, o'lchamlar, uzunlik mm, xarid so'm/t, sotuv so'm/kg, manual kg/m)
SPECS = [
    ('ARM-08', "Armatura Ø8 A500C", 'armatura', 'A500C', dict(metall_diameter=8), 11700, 8750000, 10700, None),
    ('ARM-10', "Armatura Ø10 A500C", 'armatura', 'A500C', dict(metall_diameter=10), 11700, 8700000, 10600, None),
    ('ARM-12', "Armatura Ø12 A500C", 'armatura', 'A500C', dict(metall_diameter=12), 11700, 8650000, 10500, None),
    ('ARM-14', "Armatura Ø14 A500C", 'armatura', 'A500C', dict(metall_diameter=14), 11700, 8650000, 10500, None),
    ('ARM-16', "Armatura Ø16 A500C", 'armatura', 'A500C', dict(metall_diameter=16), 11700, 8600000, 10450, None),
    ('ARM-20', "Armatura Ø20 A500C", 'armatura', 'A500C', dict(metall_diameter=20), 11700, 8600000, 10450, None),
    ('KRG-20', "Doira Ø20 St3sp", 'krug', 'St3sp', dict(metall_diameter=20), 6000, 9400000, 11800, None),
    ('KRG-30', "Doira Ø30 St3sp", 'krug', 'St3sp', dict(metall_diameter=30), 6000, 9450000, 11850, None),
    ('LST-02', "List 2 mm 1250×2500 St3sp", 'list', 'St3sp', dict(metall_thickness=2, metall_width=1250), 2500, 10400000, 13000, None),
    ('LST-03', "List 3 mm 1500×6000 St3sp", 'list', 'St3sp', dict(metall_thickness=3, metall_width=1500), 6000, 9950000, 12450, None),
    ('LST-04', "List 4 mm 1500×6000 St3sp", 'list', 'St3sp', dict(metall_thickness=4, metall_width=1500), 6000, 9900000, 12400, None),
    ('LST-06', "List 6 mm 1500×6000 St3sp", 'list', 'St3sp', dict(metall_thickness=6, metall_width=1500), 6000, 9850000, 12350, None),
    ('LST-10', "List 10 mm 1500×6000 09G2S", 'list', '09G2S', dict(metall_thickness=10, metall_width=1500), 6000, 11500000, 14200, None),
    ('LST-304', "List 2 mm 1250×2500 AISI 304", 'list', 'AISI 304', dict(metall_thickness=2, metall_width=1250), 2500, 39000000, 49000, None),
    ('TRB-57', "Quvur 57×3,5 St20", 'truba', 'St20', dict(metall_diameter=57, metall_thickness=3.5), 12000, 10800000, 13400, None),
    ('TRB-76', "Quvur 76×3,5 St20", 'truba', 'St20', dict(metall_diameter=76, metall_thickness=3.5), 12000, 10800000, 13400, None),
    ('TRB-108', "Quvur 108×4 St20", 'truba', 'St20', dict(metall_diameter=108, metall_thickness=4), 12000, 10900000, 13500, None),
    ('PRF-2020', "Profil quvur 20×20×2", 'profil', 'St3sp', dict(metall_width=20, metall_height=20, metall_thickness=2), 6000, 10600000, 13300, None),
    ('PRF-4020', "Profil quvur 40×20×2", 'profil', 'St3sp', dict(metall_width=40, metall_height=20, metall_thickness=2), 6000, 10500000, 13200, None),
    ('PRF-4040', "Profil quvur 40×40×2", 'profil', 'St3sp', dict(metall_width=40, metall_height=40, metall_thickness=2), 6000, 10500000, 13200, None),
    ('PRF-6040', "Profil quvur 60×40×3", 'profil', 'St3sp', dict(metall_width=60, metall_height=40, metall_thickness=3), 6000, 10450000, 13100, None),
    ('PRF-8080', "Profil quvur 80×80×3", 'profil', 'St3sp', dict(metall_width=80, metall_height=80, metall_thickness=3), 6000, 10450000, 13100, None),
    ('PRF-100', "Profil quvur 100×100×4", 'profil', 'St3sp', dict(metall_width=100, metall_height=100, metall_thickness=4), 12000, 10500000, 13150, None),
    ('BRC-25', "Burchak 25×25×3", 'burchak', 'St3sp', dict(metall_width=25, metall_thickness=3), 6000, 9800000, 12300, None),
    ('BRC-50', "Burchak 50×50×5", 'burchak', 'St3sp', dict(metall_width=50, metall_thickness=5), 12000, 9750000, 12250, None),
    ('BRC-63', "Burchak 63×63×5", 'burchak', 'St3sp', dict(metall_width=63, metall_thickness=5), 12000, 9750000, 12250, None),
    ('SHV-10', "Shveller 10P", 'shveller', 'St3sp', dict(), 12000, 10200000, 12800, 8.59),
    ('SHV-12', "Shveller 12P", 'shveller', 'St3sp', dict(), 12000, 10200000, 12800, 10.24),
    ('SHV-16', "Shveller 16P", 'shveller', 'St3sp', dict(), 12000, 10250000, 12850, 14.2),
    ('BLK-20', "Qo'shtavr 20B1", 'balka', 'St3sp', dict(), 12000, 10600000, 13300, 22.4),
    ('BLK-30', "Qo'shtavr 30B1", 'balka', 'St3sp', dict(), 12000, 10650000, 13350, 32.9),
    ('PLS-40', "Polosa 40×4", 'polosa', 'St3sp', dict(metall_width=40, metall_thickness=4), 6000, 9600000, 12100, None),
    ('SIM-65', "Sim (katanka) Ø6,5", 'sim', 'St3sp', dict(metall_diameter=6.5), 0, 8900000, 10900, None),
]
for code, name, mtype, grade, dims, length, pprice, sprice, manual in SPECS:
    vals = dict(name=name, default_code=code, metall_type=mtype, metall_grade_id=G[grade].id, metall_length=length,
                is_storable=True, categ_id=CAT[mtype].id, list_price=sprice, standard_price=pprice / 1000.0,
                sale_ok=True, purchase_ok=True, uom_id=kg.id, **dims)
    tmpl = PT.create(vals)
    if manual:
        tmpl.kg_per_m = manual
    else:
        tmpl.action_metall_compute_theoretical()
    tmpl._metall_sync_uoms()
    PROD[code] = tmpl.product_variant_id

# ------------------------------------------------------------------ do'kon tovarlari
TOOLS = [
    ('T-DSK125', "Kesish diski 125×1,2 mm", 6500, 9000, c_cons),
    ('T-DSK230', "Kesish diski 230×2,0 mm", 14000, 19500, c_cons),
    ('T-SLG125', "Silliqlash diski 125×6 mm", 9000, 13000, c_cons),
    ('T-EL3', "Elektrod MR-3 Ø3 mm (5 kg quti)", 95000, 128000, c_cons),
    ('T-EL4', "Elektrod MR-3 Ø4 mm (5 kg quti)", 92000, 125000, c_cons),
    ('T-INV250', "Payvandlash apparati (invertor) 250A", 1150000, 1590000, c_tools),
    ('T-BLG125', "Burchak silliqlash mashinasi 125 mm", 420000, 590000, c_tools),
    ('T-DRL750', "Elektr drel 750 Vt", 380000, 520000, c_tools),
    ('T-PRM19', "Metall uchun parmalar to'plami HSS (19 dona)", 85000, 125000, c_tools),
    ('T-MSK', "Payvandchi niqobi (xameleon)", 140000, 210000, c_tools),
    ('T-GLV', "Payvandchi qo'lqopi (juft)", 28000, 42000, c_cons),
    ('T-RUL5', "Ruletka 5 m", 22000, 35000, c_tools),
    ('T-CHT125', "Metall cho'tka (diskli) 125 mm", 18000, 28000, c_cons),
    ('T-GOG', "Himoya ko'zoynagi", 12000, 20000, c_cons),
    ('T-GF021', "Gruntovka GF-021, 2,7 kg", 62000, 88000, c_cons),
    ('T-646', "Erituvchi 646, 1 l", 18000, 27000, c_cons),
]
for code, name, cost, price, categ in TOOLS:
    PROD[code] = PT.create({'name': name, 'default_code': code, 'is_storable': True, 'categ_id': categ.id,
                            'list_price': price, 'standard_price': cost, 'uom_id': unit.id, 'available_in_pos': True,
                            'sale_ok': True, 'purchase_ok': True}).product_variant_id
for code in ('ARM-08', 'ARM-10', 'ARM-12', 'PRF-2020', 'PRF-4020', 'BRC-25', 'PLS-40', 'LST-02'):
    PROD[code].product_tmpl_id.available_in_pos = True

# ------------------------------------------------------------------ hamkorlar
Partner = env['res.partner']
tash = ref('base.uz')
def partner(name, **kw):
    vals = {'name': name, 'is_company': kw.pop('company', True), 'country_id': tash.id, 'lang': 'uz_UZ'}
    vals.update(kw)
    return Partner.create(vals)

SUP = [
    partner("Sharq Metall Savdo MChJ", city="Toshkent", vat='302114587', phone='+998 71 233 11 22'),
    partner("Temir Invest Group MChJ", city="Olmaliq", vat='303225698', phone='+998 70 612 44 10'),
    partner("Kaspiy Stal Import MChJ", city="Toshkent", vat='304336709', phone='+998 71 150 70 70'),
    partner("Navoiy Prokat Trade MChJ", city="Navoiy", vat='305447810', phone='+998 79 223 05 05'),
]
TOOL_SUP = partner("Usta Asbob Distribyutsiya MChJ", city="Toshkent", vat='306558921')
LOGI_SUP = partner("Tez Yuk Ekspeditsiya MChJ", city="Toshkent", vat='307669032')
FUEL_SUP = partner("Yoqilg'i Servis AYoQSh shoxobchasi", city="Toshkent", vat='308770143')

WHOLESALE = [
    ("Baraka Qurilish MChJ", "Toshkent", 400e6), ("Yangi Shahar Development MChJ", "Toshkent", 600e6),
    ("Mustahkam Bino MChJ", "Chirchiq", 250e6), ("Oltin Vodiy Qurilish MChJ", "Andijon", 300e6),
    ("Toshkent Montaj Servis MChJ", "Toshkent", 200e6), ("Samarqand Ko'prik Qurilish MChJ", "Samarqand", 350e6),
    ("Ideal Konstruksiya MChJ", "Toshkent", 150e6), ("Farg'ona Temir-Beton MChJ", "Farg'ona", 250e6),
    ("Zamin Stroy Invest MChJ", "Angren", 180e6), ("Buxoro Qurilish Trest MChJ", "Buxoro", 220e6),
]
PROD_CUST = [
    ("AgroMash Servis MChJ", "Yangiyo'l"), ("Lift Texnika MChJ", "Toshkent"), ("Avto Pritsep Zavodi MChJ", "Chirchiq"),
    ("Mebel Karkas Pro MChJ", "Toshkent"), ("Issiqxona Texnologiyalari MChJ", "Qibray"), ("Energo Montaj MChJ", "Olmaliq"),
]
RETAIL = ["Akmal Rasulov", "Dilshod Karimov", "Sherzod Toshmatov", "Bekzod Yo'ldoshev", "Nodira Azimova", "Jasur Xolmatov",
          "Rustam Nazarov", "Otabek Mirzayev", "Farhod Qodirov", "Ulug'bek Sobirov", "Sardor Ergashev", "Aziz Hamidov"]
W_CUST = [partner(n, city=c, vat=str(310000000 + i * 1117), phone='+998 9%d %03d %02d %02d' % (i % 10, 100 + i * 37, i * 7 % 100, i * 13 % 100),
                  credit_limit=lim) if 'credit_limit' in Partner._fields else partner(n, city=c)
          for i, (n, c, lim) in enumerate(WHOLESALE)]
P_CUST = [partner(n, city=c, vat=str(320000000 + i * 2213)) for i, (n, c) in enumerate(PROD_CUST)]
R_CUST = [partner(n, company=False, city="Toshkent", phone='+998 9%d %03d %02d %02d' % (i % 10, 300 + i * 41, i * 9 % 100, i * 17 % 100))
          for i, n in enumerate(RETAIL)]

# ------------------------------------------------------------------ narx varaqlari
PL = env['product.pricelist']
pl_retail = PL.search([], limit=1)
pl_retail.write({'name': "Chakana narxlar"})
pl_whole = PL.create({'name': "Ulgurji narxlar", 'item_ids': [
    Command.create({'applied_on': '2_product_category', 'categ_id': c_metal.id, 'compute_price': 'discount',
                    'price_discount': 4.0}),
    Command.create({'applied_on': '2_product_category', 'categ_id': c_metal.id, 'compute_price': 'discount',
                    'price_discount': 6.0, 'min_quantity': 5000.0}),
]})
pl_vip = PL.create({'name': "Yirik mijozlar (VIP)", 'item_ids': [
    Command.create({'applied_on': '2_product_category', 'categ_id': c_metal.id, 'compute_price': 'discount',
                    'price_discount': 7.5}),
]})
for p in W_CUST:
    p.property_product_pricelist = pl_whole
for p in W_CUST[:2]:
    p.property_product_pricelist = pl_vip
for p in P_CUST + R_CUST:
    p.property_product_pricelist = pl_retail
term15 = ref('account.account_payment_term_15days', raise_if_not_found=False)
term30 = ref('account.account_payment_term_30days', raise_if_not_found=False)
for i, p in enumerate(W_CUST):
    p.property_payment_term_id = (term30 if i % 3 == 0 else term15)
for p in P_CUST:
    p.property_payment_term_id = term15

# ------------------------------------------------------------------ stanoklar
WC = env['mrp.workcenter']
MACH = {}
for key, name, mtype, model, kw, dep, energy, labour, code in [
    ('laser', "Lazer Bodor i5 (6 kVt)", 'bodor', "Bodor i5 6kW fiber", 6, 180000, 95000, 45000, 'BODOR-01'),
    ('plasma', "Plazma CNC 1500×6000", 'sensor', "Plazma CNC (Hypertherm 105A)", 18, 70000, 65000, 40000, 'PLZ-01'),
    ('guillotine', "Gilotina NG 3×3150", 'terminal', "Gidravlik gilotina 3150 mm", 11, 35000, 15000, 35000, None),
    ('press', "Listogib press 100 t", 'terminal', "Gidravlik listogib 100 t / 3200", 7.5, 45000, 12000, 40000, None),
    ('saw', "Lentali arra 350", 'sensor', "Lentali arra (yarim avtomat) 350 mm", 3, 20000, 6000, 30000, 'SAW-01'),
    ('weld', "Payvandlash posti MIG-350", 'manual', "MIG/MAG yarim avtomat 350A", 12, 15000, 22000, 50000, None),
]:
    wc = WC.create({'name': name, 'code': key.upper()[:6], 'metall_machine_type': mtype, 'metall_machine_model': model,
                    'metall_power_kw': kw, 'metall_cost_depreciation': dep, 'metall_cost_energy': energy,
                    'metall_cost_labour': labour, 'metall_external_code': code, 'time_efficiency': 100,
                    'company_id': company.id})
    if mtype in ('bodor', 'sensor'):
        wc.action_metall_generate_token()
    MACH[key] = wc

# ------------------------------------------------------------------ transport
Brand = env['fleet.vehicle.model.brand']
Model = env['fleet.vehicle.model']
isuzu = Brand.create({'name': 'Isuzu'})
man = Brand.create({'name': 'MAN'})
chevy = Brand.create({'name': 'Chevrolet'})
m1 = Model.create({'name': 'NQR 5 t', 'brand_id': isuzu.id, 'vehicle_type': 'car'})
m2 = Model.create({'name': 'TGS 20 t (bortli)', 'brand_id': man.id, 'vehicle_type': 'car'})
m3 = Model.create({'name': 'Labo', 'brand_id': chevy.id, 'vehicle_type': 'car'})
drivers = [partner(n, company=False, city="Toshkent") for n in ("Anvar Jo'rayev", "Bahodir Usmonov", "Ilhom Saidov")]
Vehicle = env['fleet.vehicle']
VEH = [
    Vehicle.create({'model_id': m1.id, 'license_plate': '01 A 245 BA', 'driver_id': drivers[0].id, 'metall_fuel_type': 'diesel',
                    'metall_fuel_norm': 17.0, 'metall_capacity_t': 5.0, 'odometer': 84200}),
    Vehicle.create({'model_id': m2.id, 'license_plate': '01 B 812 CA', 'driver_id': drivers[1].id, 'metall_fuel_type': 'diesel',
                    'metall_fuel_norm': 31.0, 'metall_capacity_t': 20.0, 'odometer': 156900}),
    Vehicle.create({'model_id': m3.id, 'license_plate': '01 C 377 DA', 'driver_id': drivers[2].id, 'metall_fuel_type': 'methane',
                    'metall_fuel_norm': 9.0, 'metall_capacity_t': 0.6, 'odometer': 61300}),
]

# ------------------------------------------------------------------ xodimlar (namuna)
Emp = env['hr.employee']
dept = {n: env['hr.department'].create({'name': n}) for n in ("Rahbariyat", "Savdo bo'limi", "Ombor", "Ishlab chiqarish", "Logistika", "Buxgalteriya", "Do'kon")}
for n, d, job in [("Alisher Tursunov", "Rahbariyat", "Direktor"), ("Gulnora Rahimova", "Buxgalteriya", "Bosh buxgalter"),
                  ("Murod Aliyev", "Savdo bo'limi", "Savdo menejeri"), ("Kamola Yusupova", "Savdo bo'limi", "Savdo menejeri"),
                  ("Shuhrat Ismoilov", "Ombor", "Ombor mudiri"), ("Elyor Nurmatov", "Ishlab chiqarish", "Ishlab chiqarish boshlig'i"),
                  ("Javlon Abdullayev", "Ishlab chiqarish", "Lazer operatori"), ("Sanjar Qosimov", "Ishlab chiqarish", "Plazma operatori"),
                  ("Doniyor Hasanov", "Ishlab chiqarish", "Payvandchi"), ("Temur Ortiqov", "Ishlab chiqarish", "Listogib operatori"),
                  ("Anvar Jo'rayev", "Logistika", "Haydovchi"), ("Bahodir Usmonov", "Logistika", "Haydovchi"),
                  ("Ilhom Saidov", "Logistika", "Haydovchi"), ("Zarina Mahmudova", "Do'kon", "Kassir-sotuvchi")]:
    Emp.create({'name': n, 'department_id': dept[d].id, 'job_title': job, 'company_id': company.id})

# ------------------------------------------------------------------ POS
cash_journal = env['account.journal'].search([('type', '=', 'cash'), ('company_id', '=', company.id)], limit=1)
bank_journal = env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', company.id)], limit=1)
cash_journal.name = "Kassa (naqd)"
bank_journal.name = "Bank hisob raqami"
pm_cash = env['pos.payment.method'].create({'name': "Naqd", 'type': 'cash', 'journal_id': cash_journal.id, 'company_id': company.id})
pm_card = env['pos.payment.method'].create({'name': "Plastik karta (Uzcard/Humo)", 'type': 'bank', 'journal_id': bank_journal.id,
                                            'company_id': company.id})
pos = env['pos.config'].search([], limit=1)
if not pos:
    pos = env['pos.config'].create({'name': "Do'kon (Chilonzor)"})
pos.write({'name': "Do'kon kassasi (Chilonzor)", 'picking_type_id': dkn.pos_type_id.id if 'pos_type_id' in dkn._fields else dkn.out_type_id.id,
           'payment_method_ids': [Command.set((pm_cash | pm_card).ids)], 'pricelist_id': pl_retail.id,
           'available_pricelist_ids': [Command.set(pl_retail.ids)]})

env.cr.commit()
print("OK master:", len(PROD), "mahsulot;", len(W_CUST + P_CUST + R_CUST), "mijoz;", len(MACH), "stanok;", pos.name,
      pos.picking_type_id.display_name, pm_card.journal_id.name)
for code in ('ARM-12', 'LST-04', 'PRF-4040', 'TRB-57', 'SHV-12'):
    t = PROD[code].product_tmpl_id
    print(code, t.kg_per_m, t.kg_per_m2, t.kg_per_piece, [(u.name, round(u.relative_factor, 4)) for u in t.uom_ids])
