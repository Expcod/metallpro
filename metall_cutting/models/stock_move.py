from odoo import fields, models


class StockMove(models.Model):
    _inherit = 'stock.move'

    metall_cut_order_id = fields.Many2one('metall.cut.order', string="Bichish hujjati", index='btree_not_null',
                                          readonly=True, copy=False)
    metall_cut_output_id = fields.Many2one('metall.cut.output', string="Bichish natijasi qatori",
                                           index='btree_not_null', readonly=True, copy=False)

    def _get_value_from_production(self, quantity):
        """Bichish natijasi: qiymat bichish hujjatida taqsimlangan tannarxdan olinadi."""
        if self.metall_cut_output_id:
            line = self.metall_cut_output_id
            valued_qty = self._get_valued_qty()
            value = line.value * quantity / valued_qty if valued_qty else 0.0
            return {
                'value': value,
                'quantity': quantity,
                'description': self.env._("Bichish hujjati %(doc)s bo'yicha taqsimlangan tannarx",
                                          doc=line.cut_order_id.name),
            }
        return super()._get_value_from_production(quantity)
