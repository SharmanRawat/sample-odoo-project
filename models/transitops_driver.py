from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class TransitOpsDriver(models.Model):
    _name = 'transitops.driver'
    _description = 'Driver'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name asc'

    name = fields.Char(string='Name', required=True, tracking=True)
    license_number = fields.Char(
        string='License Number',
        required=True,
        index=True,
        tracking=True,
    )
    license_category = fields.Char(string='License Category', required=True, tracking=True)
    license_expiry_date = fields.Date(
        string='License Expiry Date',
        required=True,
        tracking=True,
    )
    contact_number = fields.Char(string='Contact Number', required=True, tracking=True)
    safety_score = fields.Float(
        string='Safety Score',
        default=100.0,
        digits=(5, 2),
        tracking=True,
    )
    status = fields.Selection(
        selection=[
            ('available', 'Available'),
            ('on_trip', 'On Trip'),
            ('off_duty', 'Off Duty'),
            ('suspended', 'Suspended'),
        ],
        string='Status',
        required=True,
        default='available',
        tracking=True,
    )
    is_license_valid = fields.Boolean(
        string='License Valid',
        compute='_compute_is_license_valid',
        store=True,
    )
    active = fields.Boolean(string='Active', default=True)
    trip_ids = fields.One2many('transitops.trip', 'driver_id', string='Trips')
    trip_count = fields.Integer(string='Trip Count', compute='_compute_trip_count')

    @api.depends('trip_ids')
    def _compute_trip_count(self):
        for driver in self:
            driver.trip_count = len(driver.trip_ids)

    def action_view_trips(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Trips - %s') % self.name,
            'res_model': 'transitops.trip',
            'view_mode': 'kanban,list,form',
            'domain': [('driver_id', '=', self.id)],
            'context': {'default_driver_id': self.id},
        }

    _unique_license_number = models.Constraint(
        'UNIQUE(license_number)',
        'The driver license number must be unique.',
    )

    @api.depends('license_expiry_date')
    def _compute_is_license_valid(self):
        today = fields.Date.context_today(self)
        for driver in self:
            driver.is_license_valid = bool(
                driver.license_expiry_date and driver.license_expiry_date >= today
            )

    @api.constrains('safety_score')
    def _check_safety_score(self):
        for driver in self:
            if not (0.0 <= driver.safety_score <= 100.0):
                raise ValidationError(_('Safety score must be between 0 and 100.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('license_number'):
                vals['license_number'] = vals['license_number'].strip().upper()
        return super().create(vals_list)

    def write(self, vals):
        if 'license_number' in vals and vals['license_number']:
            vals['license_number'] = vals['license_number'].strip().upper()
        return super().write(vals)

    def _can_be_assigned(self):
        return self.status == 'available' and self.is_license_valid

    def action_suspend(self):
        for driver in self:
            driver.status = 'suspended'

    def action_set_off_duty(self):
        for driver in self:
            if driver.status == 'on_trip':
                raise ValidationError(_('Cannot set a driver off duty while they are on a trip.'))
            driver.status = 'off_duty'

    def action_set_available(self):
        for driver in self:
            if not driver.is_license_valid:
                raise ValidationError(_('Cannot mark driver available with an expired license.'))
            if driver.status in ('off_duty', 'suspended'):
                driver.status = 'available'
