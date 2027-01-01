from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class TransitOpsVehicle(models.Model):
    _name = 'transitops.vehicle'
    _description = 'Vehicle'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'registration_number asc'

    registration_number = fields.Char(
        string='Registration Number',
        required=True,
        index=True,
        tracking=True,
        help='Unique vehicle registration number.',
    )
    name = fields.Char(string='Vehicle Name / Model', required=True, tracking=True)
    vehicle_type = fields.Selection(
        selection=[
            ('van', 'Van'),
            ('truck', 'Truck'),
            ('bus', 'Bus'),
            ('car', 'Car'),
            ('other', 'Other'),
        ],
        string='Type',
        required=True,
        default='van',
        tracking=True,
    )
    max_load_capacity = fields.Float(
        string='Maximum Load Capacity (kg)',
        required=True,
        tracking=True,
        help='Maximum cargo weight in kilograms.',
    )
    odometer = fields.Float(
        string='Odometer (km)',
        default=0.0,
        tracking=True,
        help='Current odometer reading in kilometers.',
    )
    acquisition_cost = fields.Monetary(
        string='Acquisition Cost',
        currency_field='currency_id',
        tracking=True,
    )
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id,
        required=True,
    )
    region = fields.Char(string='Region', tracking=True)
    status = fields.Selection(
        selection=[
            ('available', 'Available'),
            ('on_trip', 'On Trip'),
            ('in_shop', 'In Shop'),
            ('retired', 'Retired'),
        ],
        string='Status',
        required=True,
        default='available',
        tracking=True,
    )
    active = fields.Boolean(string='Active', default=True)
    trip_ids = fields.One2many('transitops.trip', 'vehicle_id', string='Trips')
    maintenance_ids = fields.One2many('transitops.maintenance', 'vehicle_id', string='Maintenance Logs')
    trip_count = fields.Integer(string='Trip Count', compute='_compute_operation_counts')
    maintenance_count = fields.Integer(string='Maintenance Count', compute='_compute_operation_counts')

    _unique_registration_number = models.Constraint(
        'UNIQUE(registration_number)',
        'The vehicle registration number must be unique.',
    )

    @api.depends('registration_number', 'name')
    def _compute_display_name(self):
        for vehicle in self:
            if vehicle.registration_number and vehicle.name:
                vehicle.display_name = f'{vehicle.registration_number} - {vehicle.name}'
            else:
                vehicle.display_name = vehicle.registration_number or vehicle.name or ''

    @api.depends('trip_ids', 'maintenance_ids')
    def _compute_operation_counts(self):
        for vehicle in self:
            vehicle.trip_count = len(vehicle.trip_ids)
            vehicle.maintenance_count = len(vehicle.maintenance_ids)

    @api.constrains('max_load_capacity', 'odometer', 'acquisition_cost')
    def _check_positive_values(self):
        for vehicle in self:
            if vehicle.max_load_capacity < 0:
                raise ValidationError(_('Maximum load capacity cannot be negative.'))
            if vehicle.odometer < 0:
                raise ValidationError(_('Odometer cannot be negative.'))
            if vehicle.acquisition_cost < 0:
                raise ValidationError(_('Acquisition cost cannot be negative.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('registration_number'):
                vals['registration_number'] = vals['registration_number'].strip().upper()
        return super().create(vals_list)

    def write(self, vals):
        if 'registration_number' in vals and vals['registration_number']:
            vals['registration_number'] = vals['registration_number'].strip().upper()
        return super().write(vals)

    def _can_be_dispatched(self):
        return self.status == 'available'

    def action_retire(self):
        for vehicle in self:
            if vehicle.status == 'on_trip':
                raise ValidationError(_('Cannot retire a vehicle that is currently on a trip.'))
            vehicle.status = 'retired'

    def action_mark_available(self):
        for vehicle in self:
            if vehicle.status == 'in_shop' and self.env['transitops.maintenance'].sudo().search_count([
                ('vehicle_id', '=', vehicle.id),
                ('state', '=', 'open'),
            ]):
                raise ValidationError(_(
                    'Vehicle %s has an open maintenance log. Close the maintenance first.'
                ) % vehicle.registration_number)
            if vehicle.status in ('in_shop', 'retired'):
                vehicle.status = 'available'

    def action_view_trips(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Trips - %s') % self.registration_number,
            'res_model': 'transitops.trip',
            'view_mode': 'kanban,list,form',
            'domain': [('vehicle_id', '=', self.id)],
            'context': {'default_vehicle_id': self.id},
        }

    def action_view_maintenance(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Maintenance - %s') % self.registration_number,
            'res_model': 'transitops.maintenance',
            'view_mode': 'kanban,list,form',
            'domain': [('vehicle_id', '=', self.id)],
            'context': {'default_vehicle_id': self.id},
        }
