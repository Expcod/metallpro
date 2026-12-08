from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    metall_trip_line_ids = fields.One2many('metall.trip.line', 'sale_order_id', "Qatnovlar")

    def _metall_fact_logistics(self):
        self.ensure_one()
        lines = self.sudo().metall_trip_line_ids.filtered(lambda l: l.trip_id.state == 'done')
        return sum(lines.mapped('cost_share'))
