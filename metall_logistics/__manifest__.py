{
    'name': 'Metall: Logistika, qatnovlar va xarajatlar',
    'version': '20.0.1.0.0',
    'category': 'Metall',
    'summary': "Qatnov (transport, haydovchi, yoqilg'i, buyurtmalar) va har bir qatnov marjasi, AYoQSh va xarajatlar "
               "yo'nalishlar bo'yicha",
    'description': """
Logistika va xarajatlar (TZ 7):
* «Qatnov» obyekti: transport vositasi, haydovchi, masofa, yoqilg'i, haydovchi haqi, boshqa xarajatlar va yetkazilgan buyurtmalar
* Qatnov marjasi: yetkazib berish tushumi − qatnov xarajatlari; xarajat buyurtmalarga og'irlik bo'yicha taqsimlanadi
* Yoqilg'i (AYoQSh): transport, texnika, stanoklar va isitish tizimi
* Operatsion xarajatlar yo'nalishlar bo'yicha: ulgurji savdo, chakana savdo, ishlab chiqarish
""",
    'author': 'Nova Odoo Team',
    'license': 'OPL-1',
    'depends': ['metall_production', 'fleet'],
    'data': [
        'security/ir.access.csv',
        'data/metall_logistics_data.xml',
        'views/metall_trip_views.xml',
        'views/metall_expense_views.xml',
        'views/metall_logistics_menus.xml',
    ],
    'installable': True,
    'application': False,
}
