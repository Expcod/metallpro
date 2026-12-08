{
    'name': 'Metall: Bichish (list va prokatni kesish)',
    'version': '20.0.1.0.0',
    'category': 'Metall',
    'summary': "Bichish hujjati: kirim materiali → tayyor buyumlar, o'lchamli qoldiq, chiqindi va brak (sababi bilan)",
    'description': """
Bichish hujjati (TZ 4):
* Kirim materiali (list, quvur, qoldiq bo'lagi) — FIFO tannarxda hisobdan chiqariladi
* Tayyor buyumlar, foydalanishga yaroqli qoldiq (uzunlik × kenglik, qalinlik, marka), chiqindi va brak
* Og'irlik balansi: kirim = buyumlar + qoldiq + chiqindi + brak (farq avtomatik chiqindiga)
* Tannarx taqsimoti: qoldiq — material narxida, chiqindi — metallolom narxida, qolgani buyumlarga og'irlik bo'yicha
""",
    'author': 'Nova Odoo Team',
    'license': 'OPL-1',
    'depends': ['metall_base', 'mrp'],
    'data': [
        'security/ir.access.csv',
        'data/metall_cutting_data.xml',
        'report/metall_cut_report.xml',
        'views/metall_cut_order_views.xml',
        'views/metall_cutting_menus.xml',
    ],
    'installable': True,
    'application': False,
}
