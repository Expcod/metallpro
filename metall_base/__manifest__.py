{
    'name': 'Metall: Asos (o\'lchov birliklari va qoldiqlar)',
    'version': '20.0.1.0.0',
    'category': 'Metall',
    'summary': "Metall prokat kartasi, kg/m · kg/list · kg/m² koeffitsiyentlari, ko'p birlikli qoldiqlar, mahsulot egasi",
    'description': """
Metall prokati savdosi uchun asos modul (TZ 3, 4):
* Mahsulot kartasida metall turi, markasi, o'lchamlari va nazariy og'irlik koeffitsiyentlari
* Har bir mahsulot uchun avtomatik o'lchov birliklari: metr, dona (list), m² (asosiy birlik — kg)
* Qoldiqlar bir vaqtda kg, tonna, metr, dona va m² da (ombor/joylashuv kesimida)
* Buyurtmachiga tegishli xomashyo: «kimning mahsuloti qayerda saqlanmoqda» hisoboti
""",
    'author': 'Nova Odoo Team',
    'license': 'OPL-1',
    'depends': ['stock_account', 'sale_stock', 'purchase_stock'],
    'data': [
        'security/ir.access.csv',
        'data/metall_data.xml',
        'views/metall_grade_views.xml',
        'views/product_views.xml',
        'views/stock_lot_views.xml',
        'views/stock_location_views.xml',
        'views/metall_stock_report_views.xml',
        'views/metall_menus.xml',
    ],
    'post_init_hook': '_metall_base_post_init',
    'installable': True,
    'application': True,
}
