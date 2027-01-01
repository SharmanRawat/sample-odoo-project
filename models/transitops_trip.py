from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class TransitOpsTrip(models.Model):
    _name = 'transitops.trip'
    _description = 'Trip'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default='New',
        tracking=True,
    )
    source = fields.Char(string='Source', required=True, tracking=True)
    destination = fields.Char(string='Destination', required=True, tracking=True)
    vehicle_id = fields.Many2one(
        comodel_name='transitops.vehicle',
        string='Vehicle',
        required=True,
        tracking=True,
        ondelete='restrict',
        index=True,
    )
    driver_id = fields.Many2one(
        comodel_name='transitops.driver',
        string='Driver',
        required=True,
        tracking=True,
        ondelete='restrict',
        index=True,
    )
    cargo_weight = fields.Float(
        string='Cargo Weight (kg)',
        required=True,
        default=0.0,
        tracking=True,
    )
    planned_distance = fields.Float(
        string='Planned Distance (km)',
        required=True,
        default=0.0,
        tracking=True,
    )
    revenue = fields.Monetary(
        string='Revenue',
        currency_field='currency_id',
        tracking=True,
        help='Freight revenue earned for this trip (used for ROI calculation).',
    )
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id,
        required=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('dispatched', 'Dispatched'),
            ('completed', 'Completed'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        tracking=True,
        index=True,
    )
    vehicle_max_load_capacity = fields.Float(
        related='vehicle_id.max_load_capacity',
        string='Max Vehicle Capacity (kg)',
        readonly=True,
    )
    driver_license_expiry = fields.Date(
        related='driver_id.license_expiry_date',
        string='Driver License Expiry',
        readonly=True,
    )
    start_odometer = fields.Float(string='Start Odometer (km)', readonly=True, copy=False)
    final_odometer = fields.Float(string='Final Odometer (km)', copy=False, tracking=True)
    fuel_consumed = fields.Float(string='Fuel Consumed (L)', default=0.0, copy=False, tracking=True)
    distance_traveled = fields.Float(
        string='Actual Distance (km)',
        compute='_compute_distance_traveled',
        store=True,
    )
    dispatch_date = fields.Datetime(string='Dispatch Date', readonly=True, copy=False)
    completion_date = fields.Datetime(string='Completion Date', readonly=True, copy=False)

    _unique_trip_reference = models.Constraint(
        'UNIQUE(name)',
        'The trip reference must be unique.',
    )

    @api.depends('start_odometer', 'final_odometer')
    def _compute_distance_traveled(self):
        for trip in self:
            if trip.final_odometer and trip.final_odometer >= trip.start_odometer:
                trip.distance_traveled = trip.final_odometer - trip.start_odometer
            else:
                trip.distance_traveled = 0.0

    @api.constrains('cargo_weight', 'planned_distance', 'revenue', 'fuel_consumed', 'vehicle_id')
    def _check_cargo_and_numbers(self):
        for trip in self:
            if trip.cargo_weight < 0:
                raise ValidationError(_('Cargo weight cannot be negative.'))
            if trip.planned_distance < 0:
                raise ValidationError(_('Planned distance cannot be negative.'))
            if trip.revenue < 0:
                raise ValidationError(_('Revenue cannot be negative.'))
            if trip.fuel_consumed < 0:
                raise ValidationError(_('Fuel consumed cannot be negative.'))
            if trip.vehicle_id and trip.cargo_weight > trip.vehicle_id.max_load_capacity:
                raise ValidationError(_(
                    'Cargo weight (%(cargo)s kg) exceeds vehicle %(vehicle)s maximum load capacity (%(cap)s kg).',
                    cargo=trip.cargo_weight,
                    vehicle=trip.vehicle_id.registration_number,
                    cap=trip.vehicle_id.max_load_capacity,
                ))

    @api.onchange('vehicle_id', 'cargo_weight')
    def _onchange_check_cargo_weight(self):
        if self.vehicle_id and self.cargo_weight > self.vehicle_id.max_load_capacity:
            return {
                'warning': {
                    'title': _('Cargo Exceeds Capacity'),
                    'message': _('Cargo weight (%s kg) exceeds maximum capacity of %s (%s kg).') % (
                        self.cargo_weight,
                        self.vehicle_id.registration_number,
                        self.vehicle_id.max_load_capacity,
                    ),
                }
            }

    @api.constrains('vehicle_id', 'driver_id')
    def _check_assignment_on_save(self):
        """Hard-forbidden assignments are blocked even on draft trips."""
        for trip in self:
            if trip.state != 'draft':
                continue
            vehicle = trip.vehicle_id
            if vehicle.status in ('in_shop', 'retired'):
                raise ValidationError(_(
                    'Vehicle %(vehicle)s is %(status)s and cannot be assigned to a trip.',
                    vehicle=vehicle.registration_number,
                    status=dict(vehicle._fields['status'].selection).get(vehicle.status),
                ))
            driver = trip.driver_id
            if driver.status == 'suspended':
                raise ValidationError(_('Driver %s is suspended and cannot be assigned to trips.') % driver.name)
            if not driver.is_license_valid:
                raise ValidationError(_('Driver %s has an expired license and cannot be assigned to trips.') % driver.name)

    def _validate_for_dispatch(self):
        """Full business-rule validation run right before dispatch."""
        for trip in self:
            if trip.state != 'draft':
                raise ValidationError(_('Only a draft trip can be dispatched.'))
            vehicle = trip.vehicle_id
            driver = trip.driver_id

            if vehicle.status == 'in_shop':
                raise ValidationError(_('Vehicle %s is In Shop (maintenance) and cannot be dispatched.') % vehicle.registration_number)
            if vehicle.status == 'retired':
                raise ValidationError(_('Vehicle %s is Retired and cannot be dispatched.') % vehicle.registration_number)
            if vehicle.status != 'available':
                raise ValidationError(_('Vehicle %s is already On Trip and cannot be assigned to another trip.') % vehicle.registration_number)

            if not driver.is_license_valid:
                raise ValidationError(_('Driver %s has an expired license and cannot be dispatched.') % driver.name)
            if driver.status == 'suspended':
                raise ValidationError(_('Driver %s is suspended and cannot be dispatched.') % driver.name)
            if driver.status != 'available':
                raise ValidationError(_('Driver %s is not Available (currently %s).') % (
                    driver.name,
                    dict(driver._fields['status'].selection).get(driver.status),
                ))

            if trip.cargo_weight > vehicle.max_load_capacity:
                raise ValidationError(_('Cargo weight exceeds vehicle maximum load capacity.'))

            overlapping = self.env['transitops.trip'].search_count([
                ('id', '!=', trip.id),
                ('state', '=', 'dispatched'),
                '|',
                ('vehicle_id', '=', vehicle.id),
                ('driver_id', '=', driver.id),
            ])
            if overlapping:
                raise ValidationError(_('This vehicle or driver is already assigned to another active (dispatched) trip.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('transitops.trip') or _('New')
            # Lifecycle guarantee: every trip starts in Draft.
            vals['state'] = 'draft'
        return super().create(vals_list)

    def write(self, vals):
        protected = {'vehicle_id', 'driver_id', 'cargo_weight', 'source', 'destination', 'planned_distance'}
        allowed_transitions = {
            'draft': {'draft', 'dispatched', 'cancelled'},
            'dispatched': {'dispatched', 'completed', 'cancelled'},
            'completed': {'completed'},
            'cancelled': {'cancelled'},
        }
        for trip in self:
            if trip.state != 'draft' and protected & set(vals):
                raise ValidationError(_(
                    'Trip %s is already %s; assignment and route fields cannot be modified.'
                ) % (
                    trip.name,
                    dict(trip._fields['state'].selection).get(trip.state),
                ))
            if 'state' in vals and vals['state'] not in allowed_transitions.get(trip.state, set()):
                raise ValidationError(_('Invalid trip status transition from %s to %s.') % (trip.state, vals['state']))
        return super().write(vals)

    def unlink(self):
        self.check_access('unlink')
        for trip in self:
            if trip.state in ('dispatched', 'completed'):
                raise ValidationError(_(
                    'Cannot delete %s trip %s. Cancel a dispatched trip instead of deleting it.'
                ) % (trip.state, trip.name))
        return super().unlink()

    def action_dispatch(self):
        self.check_access('write')
        for trip in self:
            trip._validate_for_dispatch()
            vehicle = trip.vehicle_id.sudo()
            driver = trip.driver_id.sudo()
            vehicle.status = 'on_trip'
            driver.status = 'on_trip'
            trip.write({
                'state': 'dispatched',
                'start_odometer': vehicle.odometer,
                'dispatch_date': fields.Datetime.now(),
            })
            trip.message_post(body=_(
                'Trip %(trip)s dispatched. Vehicle %(vehicle)s and driver %(driver)s are now On Trip.',
                trip=trip.name,
                vehicle=vehicle.registration_number,
                driver=driver.name,
            ))
        return True

    def action_complete(self):
        self.check_access('write')
        for trip in self:
            if trip.state != 'dispatched':
                raise ValidationError(_('Only a dispatched trip can be completed.'))
            vehicle = trip.vehicle_id.sudo()
            driver = trip.driver_id.sudo()
            final_odometer = trip.final_odometer or (trip.start_odometer + trip.planned_distance)
            if final_odometer < trip.start_odometer:
                raise ValidationError(_(
                    'Final odometer (%(final)s km) cannot be less than start odometer (%(start)s km).',
                    final=final_odometer,
                    start=trip.start_odometer,
                ))
            vehicle.odometer = final_odometer
            if vehicle.status == 'on_trip':
                vehicle.status = 'available'
            if driver.status == 'on_trip':
                driver.status = 'available'
            trip.write({
                'state': 'completed',
                'final_odometer': final_odometer,
                'completion_date': fields.Datetime.now(),
            })
            trip.message_post(body=_(
                'Trip %(trip)s completed. Distance: %(dist)s km, Fuel consumed: %(fuel)s L. '
                'Vehicle %(vehicle)s and driver %(driver)s are back to Available.',
                trip=trip.name,
                dist=trip.distance_traveled,
                fuel=trip.fuel_consumed,
                vehicle=vehicle.registration_number,
                driver=driver.name,
            ))
        return True

    def action_cancel(self):
        self.check_access('write')
        for trip in self:
            if trip.state not in ('draft', 'dispatched'):
                raise ValidationError(_('Only a draft or dispatched trip can be cancelled.'))
            was_dispatched = trip.state == 'dispatched'
            vehicle = trip.vehicle_id.sudo()
            driver = trip.driver_id.sudo()
            if was_dispatched:
                if vehicle.status == 'on_trip':
                    vehicle.status = 'available'
                if driver.status == 'on_trip':
                    driver.status = 'available'
            trip.write({'state': 'cancelled'})
            trip.message_post(body=_(
                'Trip %(trip)s cancelled. Vehicle and driver restored to Available.',
                trip=trip.name,
            ) if was_dispatched else _('Draft trip %(trip)s cancelled.', trip=trip.name))
        return True
