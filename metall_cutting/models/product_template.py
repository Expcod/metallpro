from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    metall_remnant_product_id = fields.Many2one(
        'product.product', string="Qoldiq mahsuloti", copy=False,
        help="Shu prokatni bichishda qolgan, o'lchamlari bilan saqlanadigan bo'laklar uchun mahsulot (partiya bo'yicha)")
    metall_remnant_of_id = fields.Many2one('product.template', string="Asl mahsulot (qoldiq uchun)", copy=False)

    def _metall_get_remnant_product(self):
        """Qoldiq bo'laklari uchun mahsulot: «Qoldiq: <asl mahsulot>», partiya bo'yicha, asosiy birlik kg."""
        self.ensure_one()
        if self.metall_remnant_of_id:
            return self.product_variant_id
        if self.metall_remnant_product_id:
            return self.metall_remnant_product_id
        categ = self.env.ref('metall_cutting.product_category_remnant', raise_if_not_found=False) or self.categ_id
        remnant = self.env['product.template'].sudo().create({
            'name': self.env._("Qoldiq: %s", self.name),
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
            'categ_id': categ.id,
            'uom_id': self.uom_id.id,
            'metall_type': self.metall_type,
            'metall_grade_id': self.metall_grade_id.id,
            'metall_thickness': self.metall_thickness,
            'metall_diameter': self.metall_diameter,
            'metall_width': self.metall_width,
            'metall_height': self.metall_height,
            'kg_per_m': self.kg_per_m,
            'kg_per_m2': self.kg_per_m2,
            'metall_remnant_of_id': self.id,
            'sale_ok': True,
            'purchase_ok': False,
            'list_price': self.list_price,
            'default_code': (self.default_code + '-Q') if self.default_code else False,
        })
        self.sudo().metall_remnant_product_id = remnant.product_variant_id
        return remnant.product_variant_id
