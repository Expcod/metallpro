from odoo import api, fields, models


class StockLot(models.Model):
    _inherit = 'stock.lot'

    metall_is_remnant = fields.Boolean("Foydalanishga yaroqli qoldiq", index=True,
                                       help="List/quvur bichilgandan keyin qolgan, qayta ishlatiladigan bo'lak")
    remnant_length = fields.Float("Uzunlik, mm", digits=(10, 1))
    remnant_width = fields.Float("Kenglik, mm", digits=(10, 1))
    remnant_thickness = fields.Float("Qalinlik, mm", related='product_id.metall_thickness', store=True)
    remnant_grade_id = fields.Many2one('metall.grade', "Marka", related='product_id.metall_grade_id', store=True)
    remnant_area_m2 = fields.Float("Maydon, m²", digits=(12, 3), compute='_compute_remnant_metrics', store=True)
    remnant_theoretical_kg = fields.Float("Nazariy og'irlik, kg", digits=(12, 2),
                                          compute='_compute_remnant_metrics', store=True)
    remnant_source = fields.Char("Manba hujjat")

    @api.depends('remnant_length', 'remnant_width', 'product_id.kg_per_m2', 'product_id.kg_per_m',
                 'product_id.metall_shape')
    def _compute_remnant_metrics(self):
        for lot in self:
            tmpl = lot.product_id.product_tmpl_id
            if tmpl.metall_shape == 'sheet':
                lot.remnant_area_m2 = lot.remnant_length * lot.remnant_width / 1e6
                lot.remnant_theoretical_kg = lot.remnant_area_m2 * tmpl.kg_per_m2
            elif tmpl.metall_shape == 'long':
                lot.remnant_area_m2 = 0.0
                lot.remnant_theoretical_kg = lot.remnant_length / 1000.0 * tmpl.kg_per_m
            else:
                lot.remnant_area_m2 = 0.0
                lot.remnant_theoretical_kg = 0.0

    @api.depends('remnant_length', 'remnant_width', 'metall_is_remnant')
    def _compute_display_name(self):
        super()._compute_display_name()
        for lot in self:
            if lot.metall_is_remnant and lot.remnant_length:
                size = f"{lot.remnant_length:g}×{lot.remnant_width:g}" if lot.remnant_width else f"L={lot.remnant_length:g}"
                lot.display_name = f"{lot.name} [{size} mm]"
