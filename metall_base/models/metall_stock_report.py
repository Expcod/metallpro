from odoo import fields, models
from odoo.tools import SQL


class MetallStockReport(models.Model):
    """Qoldiqlar bir vaqtning o'zida kg, tonna, metr, dona va m² da (TZ 3).

    Manba — stock.quant (ichki joylashuvlar). Asosiy birlik kg; boshqa birliklar
    mahsulot kartasidagi nazariy koeffitsiyentlar orqali hisoblanadi.
    """
    _name = 'metall.stock.report'
    _description = "Ko'p birlikli qoldiqlar"
    _auto = False
    _order = 'warehouse_id, location_id, product_id'

    product_id = fields.Many2one('product.product', "Mahsulot", readonly=True)
    product_tmpl_id = fields.Many2one('product.template', "Mahsulot shabloni", readonly=True)
    categ_id = fields.Many2one('product.category', "Kategoriya", readonly=True)
    metall_type = fields.Selection(related='product_tmpl_id.metall_type', string="Metall turi", readonly=True)
    metall_grade_id = fields.Many2one('metall.grade', "Marka", readonly=True)
    location_id = fields.Many2one('stock.location', "Joylashuv", readonly=True)
    warehouse_id = fields.Many2one('stock.warehouse', "Ombor", readonly=True)
    lot_id = fields.Many2one('stock.lot', "Partiya / qoldiq", readonly=True)
    owner_id = fields.Many2one('res.partner', "Mahsulot egasi", readonly=True)
    is_own = fields.Boolean("O'zimizniki", readonly=True)
    company_id = fields.Many2one('res.company', "Kompaniya", readonly=True)
    uom_id = fields.Many2one('uom.uom', "Asosiy birlik", readonly=True)

    quantity = fields.Float("Miqdor (asosiy birlik)", digits=(16, 3), readonly=True)
    reserved_qty = fields.Float("Rezervda (asosiy birlik)", digits=(16, 3), readonly=True)
    qty_kg = fields.Float("kg", digits=(16, 2), readonly=True)
    qty_t = fields.Float("tonna", digits=(16, 3), readonly=True)
    qty_m = fields.Float("metr", digits=(16, 2), readonly=True)
    qty_pcs = fields.Float("dona / list", digits=(16, 2), readonly=True)
    qty_m2 = fields.Float("m²", digits=(16, 2), readonly=True)
    free_kg = fields.Float("Bo'sh, kg", digits=(16, 2), readonly=True)
    unit_cost = fields.Float("Birlik tannarxi", digits=(16, 2), readonly=True, aggregator=False)
    value = fields.Float("Qiymati (tannarx)", digits=(16, 0), readonly=True)

    @property
    def _table_sql(self):
        return SQL("(%s)", SQL(self._metall_query()))

    def _metall_query(self):
        return """
            SELECT q.id AS id,
                   q.product_id,
                   pt.id AS product_tmpl_id,
                   pt.categ_id,
                   pt.metall_grade_id,
                   q.location_id,
                   loc.warehouse_id,
                   q.lot_id,
                   q.owner_id,
                   (q.owner_id IS NULL OR q.owner_id = cp.partner_id) AS is_own,
                   q.company_id,
                   pt.uom_id,
                   q.quantity,
                   q.reserved_quantity AS reserved_qty,
                   q.quantity * k.kg AS qty_kg,
                   q.quantity * k.kg / 1000.0 AS qty_t,
                   CASE WHEN COALESCE(pt.kg_per_m, 0) > 0 THEN q.quantity * k.kg / pt.kg_per_m ELSE 0 END AS qty_m,
                   CASE WHEN k.is_kg AND COALESCE(pt.kg_per_piece, 0) > 0 THEN q.quantity / pt.kg_per_piece
                        WHEN NOT k.is_kg THEN q.quantity ELSE 0 END AS qty_pcs,
                   CASE WHEN COALESCE(pt.kg_per_m2, 0) > 0 THEN q.quantity * k.kg / pt.kg_per_m2 ELSE 0 END AS qty_m2,
                   (q.quantity - q.reserved_quantity) * k.kg AS free_kg,
                   COALESCE((pp.standard_price ->> q.company_id::text)::numeric, 0) AS unit_cost,
                   CASE WHEN q.owner_id IS NULL OR q.owner_id = cp.partner_id
                        THEN q.quantity * COALESCE((pp.standard_price ->> q.company_id::text)::numeric, 0)
                        ELSE 0 END AS value
              FROM stock_quant q
              JOIN stock_location loc ON loc.id = q.location_id AND loc.usage = 'internal'
              JOIN product_product pp ON pp.id = q.product_id
              JOIN product_template pt ON pt.id = pp.product_tmpl_id
              JOIN res_company cp ON cp.id = q.company_id
              JOIN uom_uom u ON u.id = pt.uom_id
              CROSS JOIN LATERAL (
                  SELECT u.id = (SELECT res_id FROM ir_model_data
                                  WHERE module = 'uom' AND name = 'product_uom_kgm' LIMIT 1) AS is_kg,
                         CASE WHEN u.id = (SELECT res_id FROM ir_model_data
                                            WHERE module = 'uom' AND name = 'product_uom_kgm' LIMIT 1) THEN 1.0
                              ELSE COALESCE(pt.weight, 0) END AS kg
              ) k
             WHERE pp.active AND q.quantity <> 0
        """
