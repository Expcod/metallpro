{
    'name': 'Metall: Buyurtma asosida ishlab chiqarish va stanoklar',
    'version': '20.0.1.0.0',
    'category': 'Metall',
    'summary': "Buyurtma spetsifikatsiyasi va kalkulyatsiyasi, «Mijoz bilan kelishilgan», reja/fakt tannarx, "
               "stanoklar jurnali (Bodor API, datchik, terminal), operator terminali",
    'description': """
Buyurtma asosida ishlab chiqarish (TZ 5, 6):
* Har bir buyurtma uchun spetsifikatsiya va rejalashtirilgan kalkulyatsiya (material, stanok vaqti, mehnat,
  chiqindi, logistika, umumiy xarajatlar, marja)
* «Mijoz bilan kelishilgan» maqomi — kelishilmagan buyurtma ishlab chiqarishga tushmaydi
* Mahsulot, spetsifikatsiya (BoM) va texnologik marshrut avtomatik yaratiladi, ishlab chiqarish buyurtmasi MTO orqali
* Reja / fakt: material (FIFO), stanok vaqti, mehnat, chiqindilar, logistika va foyda marjasi
* Stanoklar: holat jurnali (buyurtma bo'yicha ish / salt yurish / to'xtab turish + sabab), bandlik va ishlab chiqarish hajmi
* Shlyuz uchun REST API (Bodor), eski stanoklar uchun datchik va operator terminali
""",
    'author': 'Nova Odoo Team',
    'license': 'OPL-1',
    'depends': ['metall_cutting', 'sale_mrp', 'mrp_account', 'mrp_workorder'],
    'data': [
        'security/ir.access.csv',
        'data/metall_production_data.xml',
        'views/mrp_workcenter_views.xml',
        'views/metall_machine_event_views.xml',
        'views/metall_waste_entry_views.xml',
        'views/sale_order_views.xml',
        'views/metall_planfact_views.xml',
        'views/metall_production_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'metall_production/static/src/terminal/*',
        ],
    },
    'post_init_hook': '_metall_production_post_init',
    'installable': True,
    'application': False,
}
