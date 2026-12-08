from . import models
from . import controllers


def _metall_production_post_init(env):
    """MTO marshrutini faollashtirish (buyurtma asosida ishlab chiqarish uchun)."""
    mto = env.ref('stock.route_warehouse0_mto', raise_if_not_found=False)
    if mto:
        mto.write({'active': True, 'product_selectable': True})
    env['res.config.settings'].create({'group_mrp_routings': True}).execute()
