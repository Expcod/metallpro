{
    'name': "Metall ERP: rahbariyat paneli",
    'version': '20.0.1.0.0',
    'category': 'Inventory/Inventory',
    'summary': "Savdo, marja, ombor, stanoklar, logistika va xarajatlar — bitta ekranda",
    'author': "Metall ERP demo",
    'license': 'LGPL-3',
    'depends': ['metall_logistics', 'point_of_sale', 'account'],
    'data': [
        'views/metall_dashboard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'metall_dashboard/static/src/dashboard/*',
        ],
    },
    'installable': True,
    'application': False,
}
