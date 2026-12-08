from . import models


def _metall_base_post_init(env):
    """Ko'p o'lchov birligi va mahsulot egasi (konsignatsiya) funksiyalarini yoqish."""
    groups = [
        'uom.group_uom',
        'stock.group_stock_multi_locations',
        'stock.group_tracking_owner',
        'stock.group_production_lot',
        'stock.group_adv_location',
    ]
    user_group = env.ref('base.group_user')
    for xmlid in groups:
        group = env.ref(xmlid, raise_if_not_found=False)
        if group:
            user_group.write({'implied_ids': [(4, group.id)]})
