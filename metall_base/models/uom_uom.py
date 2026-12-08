from odoo import fields, models


class UomUom(models.Model):
    _inherit = 'uom.uom'

    metall_product_tmpl_id = fields.Many2one(
        'product.template', string="Metall mahsuloti", index='btree_not_null', ondelete='cascade',
        help="Shu mahsulot uchun avtomatik yaratilgan o'lchov birligi (koeffitsiyent mahsulot kartasidan olinadi).")
    metall_kind = fields.Selection([
        ('m', "Metr"),
        ('pcs', "Dona / list"),
        ('m2', "m²"),
    ], string="Metall birligi turi")
