import math

from odoo import api, fields, models
from odoo.exceptions import UserError

LONG_TYPES = ('armatura', 'krug', 'truba', 'profil', 'burchak', 'shveller', 'balka', 'sim', 'polosa')
SHEET_TYPES = ('list',)

METALL_TYPES = [
    ('armatura', "Armatura"),
    ('krug', "Doira (krug)"),
    ('list', "List"),
    ('truba', "Quvur (dumaloq)"),
    ('profil', "Profil quvur"),
    ('burchak', "Burchak (ugolok)"),
    ('shveller', "Shveller"),
    ('balka', "Qo'shtavr (balka)"),
    ('polosa', "Polosa / reyka"),
    ('sim', "Sim (katanka)"),
    ('tayyor', "Tayyor buyum"),
    ('lom', "Metallolom (chiqindi)"),
]


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    metall_type = fields.Selection(METALL_TYPES, string="Metall turi", index=True, tracking=True)
    metall_shape = fields.Selection([
        ('long', "Uzun prokat (metr)"),
        ('sheet', "List (m²)"),
        ('other', "Boshqa"),
    ], string="Shakl", compute='_compute_metall_shape', store=True)
    metall_grade_id = fields.Many2one('metall.grade', string="Marka", tracking=True)
    metall_diameter = fields.Float("Diametr, mm", digits=(10, 2))
    metall_thickness = fields.Float("Qalinlik (devor), mm", digits=(10, 2))
    metall_width = fields.Float("Kenglik, mm", digits=(10, 1),
                                help="List kengligi yoki profil/burchak/polosa tomoni")
    metall_height = fields.Float("Balandlik, mm", digits=(10, 1), help="Profil quvur balandligi")
    metall_length = fields.Float("Standart uzunlik, mm", digits=(10, 1),
                                 help="Bitta xivich/quvur uzunligi yoki list uzunligi")

    kg_per_m = fields.Float("kg / m", digits=(12, 4), tracking=True,
                            help="1 metr og'irligi (nazariy). Uzun prokat uchun.")
    kg_per_m2 = fields.Float("kg / m²", digits=(12, 4), tracking=True,
                             help="1 m² og'irligi (nazariy). List uchun.")
    kg_per_piece = fields.Float(
        "kg / dona", digits=(12, 4), compute='_compute_kg_per_piece', store=True, readonly=False, tracking=True,
        help="Bitta xivich / quvur / list og'irligi. Uzunlik va koeffitsiyentdan hisoblanadi, qo'lda o'zgartirish mumkin.")
    piece_area_m2 = fields.Float("Bitta list maydoni, m²", digits=(12, 4), compute='_compute_piece_area')

    metall_uom_ids = fields.One2many('uom.uom', 'metall_product_tmpl_id', string="Metall o'lchov birliklari",
                                     context={'active_test': False})

    # Ko'p birlikli qoldiq (asosiy birlik — kg)
    metall_qty_t = fields.Float("Qoldiq, t", digits=(16, 3), compute='_compute_metall_qty')
    metall_qty_m = fields.Float("Qoldiq, m", digits=(16, 2), compute='_compute_metall_qty')
    metall_qty_pcs = fields.Float("Qoldiq, dona", digits=(16, 2), compute='_compute_metall_qty')
    metall_qty_m2 = fields.Float("Qoldiq, m²", digits=(16, 2), compute='_compute_metall_qty')
    metall_is_kg = fields.Boolean(compute='_compute_metall_is_kg')

    # ------------------------------------------------------------------ compute
    @api.depends('metall_type')
    def _compute_metall_shape(self):
        for tmpl in self:
            if tmpl.metall_type in LONG_TYPES:
                tmpl.metall_shape = 'long'
            elif tmpl.metall_type in SHEET_TYPES:
                tmpl.metall_shape = 'sheet'
            else:
                tmpl.metall_shape = 'other'

    @api.depends('metall_shape', 'kg_per_m', 'kg_per_m2', 'metall_length', 'metall_width')
    def _compute_kg_per_piece(self):
        for tmpl in self:
            if tmpl.metall_shape == 'long' and tmpl.kg_per_m and tmpl.metall_length:
                tmpl.kg_per_piece = tmpl.kg_per_m * tmpl.metall_length / 1000.0
            elif tmpl.metall_shape == 'sheet' and tmpl.kg_per_m2 and tmpl.metall_length and tmpl.metall_width:
                tmpl.kg_per_piece = tmpl.kg_per_m2 * tmpl.metall_length * tmpl.metall_width / 1e6
            elif not tmpl.kg_per_piece:
                tmpl.kg_per_piece = 0.0

    @api.depends('metall_length', 'metall_width', 'metall_shape')
    def _compute_piece_area(self):
        for tmpl in self:
            tmpl.piece_area_m2 = (tmpl.metall_length * tmpl.metall_width / 1e6) if tmpl.metall_shape == 'sheet' else 0.0

    @api.depends('uom_id')
    def _compute_metall_is_kg(self):
        kg = self.env.ref('uom.product_uom_kgm')
        for tmpl in self:
            tmpl.metall_is_kg = tmpl.uom_id == kg

    @api.depends('qty_available', 'kg_per_m', 'kg_per_m2', 'kg_per_piece', 'uom_id')
    def _compute_metall_qty(self):
        for tmpl in self:
            kg = tmpl.qty_available if tmpl.metall_is_kg else 0.0
            tmpl.metall_qty_t = kg / 1000.0
            tmpl.metall_qty_m = kg / tmpl.kg_per_m if tmpl.kg_per_m else 0.0
            tmpl.metall_qty_pcs = kg / tmpl.kg_per_piece if tmpl.kg_per_piece else 0.0
            tmpl.metall_qty_m2 = kg / tmpl.kg_per_m2 if tmpl.kg_per_m2 else 0.0

    # ------------------------------------------------------------------ theoretical weight
    def _metall_density(self):
        self.ensure_one()
        return self.metall_grade_id.density or 7.85

    def _metall_theoretical_values(self):
        """Nazariy og'irlik (GOST formulalari, ρ = marka zichligi, g/sm³).
        Kesim yuzasi A (mm²) → kg/m = A × ρ / 1000."""
        self.ensure_one()
        rho = self._metall_density()
        d, t = self.metall_diameter, self.metall_thickness
        w, h = self.metall_width, self.metall_height
        area = 0.0
        if self.metall_type in ('armatura', 'krug', 'sim') and d:
            area = math.pi * d * d / 4.0
        elif self.metall_type == 'truba' and d and t:
            area = math.pi * (d - t) * t
        elif self.metall_type == 'profil' and w and h and t:
            area = 2 * t * (w + h) - 4 * t * t
        elif self.metall_type == 'burchak' and w and t:
            area = t * (2 * w - t)
        elif self.metall_type == 'polosa' and w and t:
            area = w * t
        vals = {}
        if area:
            vals['kg_per_m'] = round(area * rho / 1000.0, 4)
        if self.metall_type == 'list' and t:
            vals['kg_per_m2'] = round(t * rho, 4)
        return vals

    def action_metall_compute_theoretical(self):
        for tmpl in self:
            vals = tmpl._metall_theoretical_values()
            if not vals:
                raise UserError(self.env._(
                    "«%s» uchun nazariy og'irlikni hisoblab bo'lmadi: metall turi va o'lchamlarini to'ldiring "
                    "(shveller va qo'shtavr uchun kg/m jadvaldan qo'lda kiritiladi).", tmpl.display_name))
            tmpl.write(vals)
        return True

    # ------------------------------------------------------------------ UoM sync
    def _metall_uom_specs(self):
        """[(kind, name, kg_per_unit)] — shu mahsulot uchun kerakli o'lchov birliklari."""
        self.ensure_one()
        specs = []
        if self.metall_shape == 'long':
            if self.kg_per_m:
                specs.append(('m', "m", self.kg_per_m))
            if self.kg_per_piece:
                specs.append(('pcs', "dona", self.kg_per_piece))
        elif self.metall_shape == 'sheet':
            if self.kg_per_piece:
                specs.append(('pcs', "list", self.kg_per_piece))
            if self.kg_per_m2:
                specs.append(('m2', "m²", self.kg_per_m2))
        elif self.metall_type == 'tayyor' and self.kg_per_piece:
            specs.append(('pcs', "dona", self.kg_per_piece))
        return specs

    def _metall_sync_uoms(self):
        kg = self.env.ref('uom.product_uom_kgm')
        ton = self.env.ref('uom.product_uom_ton')
        Uom = self.env['uom.uom'].sudo().with_context(active_test=False)
        for tmpl in self:
            if not tmpl.metall_type or tmpl.uom_id != kg:
                continue
            specs = {kind: (name, factor) for kind, name, factor in tmpl._metall_uom_specs()}
            existing = {u.metall_kind: u for u in tmpl.metall_uom_ids}
            keep = Uom
            for kind, (name, factor) in specs.items():
                uom = existing.get(kind)
                if uom:
                    vals = {}
                    if abs(uom.relative_factor - factor) > 1e-9:
                        vals['relative_factor'] = factor
                    if not uom.active:
                        vals['active'] = True
                    if uom.name != name:
                        vals['name'] = name
                    if vals:
                        uom.write(vals)
                else:
                    uom = Uom.create({
                        'name': name,
                        'relative_uom_id': kg.id,
                        'relative_factor': factor,
                        'metall_product_tmpl_id': tmpl.id,
                        'metall_kind': kind,
                    })
                keep |= uom
            for kind, uom in existing.items():
                if kind not in specs and uom.active:
                    uom.active = False
            wanted = keep | ton
            missing = wanted - tmpl.uom_ids
            extra = (tmpl.uom_ids & tmpl.metall_uom_ids) - keep
            cmds = [(4, u.id) for u in missing] + [(3, u.id) for u in extra]
            vals = {}
            if cmds:
                vals['uom_ids'] = cmds
            if tmpl.weight != 1.0:
                vals['weight'] = 1.0  # asosiy birlik kg → 1 kg = 1 kg (Landed Costs og'irlik bo'yicha taqsimlash uchun)
            if vals:
                super(ProductTemplate, tmpl).write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        kg = self.env.ref('uom.product_uom_kgm')
        for vals in vals_list:
            if vals.get('metall_type') and 'uom_id' not in vals:
                vals['uom_id'] = kg.id
        templates = super().create(vals_list)
        templates.filtered('metall_type')._metall_sync_uoms()
        return templates

    def write(self, vals):
        res = super().write(vals)
        trigger = {'metall_type', 'kg_per_m', 'kg_per_m2', 'kg_per_piece', 'metall_length', 'metall_width', 'uom_id'}
        if trigger & set(vals):
            self.filtered('metall_type')._metall_sync_uoms()
        return res

    def action_metall_open_stock_report(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('metall_base.action_metall_stock_report')
        action['domain'] = [('product_tmpl_id', '=', self.id)]
        action['context'] = {'search_default_group_location': 1}
        return action
