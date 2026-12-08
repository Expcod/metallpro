# -*- coding: utf-8 -*-
"""Generatordan keyin: fakt hisob-kitoblari, yoqilg'i stavkalari, vaqtinchalik ma'lumotlarni tozalash."""
admin = env.ref('base.user_admin')
env = env(user=admin.id, context=dict(env.context, lang='uz_UZ', tz='Asia/Tashkent'))
env['sale.order']._cron_metall_compute_fact()
# ochiq qolgan POS seansini yopmaymiz — kassa "hozir" ochiq ko'rinadi
env.cr.commit()
print('finalized', env['sale.order'].search_count([('fact_updated', '!=', False)]))
