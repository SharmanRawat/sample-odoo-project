from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class TransitOpsMaintenance(models.Model):
    _name = 'transitops.maintenance'
    _description = 'Maintenance Log'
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
    vehicle_id = fields.Many2one(
        comodel_name='transitops.vehicle',
        string='Vehicle',
        required=True,
        ondelete='restrict',
        index=True,
        tracking=True,
    )
    description = fields.Char(
        string='Maintenance Description',
        required=True,
        tracking=True,
        help='e.g. Oil Change, Brake Pad Replacement, Tire Rotation',
    )
    maintenance_type = fields.Selection(
        selection=[
            ('routine', 'Routine Service'),
            ('repair', 'Repair'),
            ('breakdown', 'Breakdown'),
            ('inspection', 'Inspection'),
        ],
        string='Maintenance Type',
        required=True,
        default='routine',
        tracking=True,
    )
    cost = fields.Monetary(
        string='Cost',
        currency_field='currency_id',
        default=0.0,
        tracking=True,
        help='Maintenance cost included in the vehicle operational cost.',
    )
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id,
        required=True,
    )
    date_start = fields.Datetime(
        string='Start Date',
        required=True,
        default=fields.Datetime.now,
        tracking=True,
    )
    date_closed = fields.Datetime(string='Close Date', readonly=True, copy=False)
    state = fields.Selection(
        selection=[
            ('open', 'Open'),
            ('closed', 'Closed'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        required=True,
        default='open',
        tracking=True,
        index=True,
    )
    notes = fields.Text(string='Notes')

    _unique_maintenance_reference = models.Constraint(
        'UNIQUE(name)',
        'The maintenance reference must be unique.',
    )

    @api.constrains('cost')
    def _check_cost_positive(self):
        for rec in self:
            if rec.cost < 0:
                raise ValidationError(_('Maintenance cost cannot be negative.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('transitops.maintenance') or _('New')
            # Every newly added maintenance log is active (Open) per specification.
            vals['state'] = 'open'
            vehicle = self.env['transitops.vehicle'].browse(vals.get('vehicle_id'))
            if vehicle.status == 'on_trip':
                raise ValidationError(_(
                    'Cannot start maintenance for vehicle %s: it is currently On Trip.'
                ) % vehicle.registration_number)
            if vehicle.status == 'retired':
                raise ValidationError(_(
                    'Cannot start maintenance for vehicle %s: it is Retired.'
                ) % vehicle.registration_number)
            if vehicle.status == 'in_shop' or self.env['transitops.maintenance'].search_count([
                ('vehicle_id', '=', vehicle.id),
                ('state', '=', 'open'),
            ]):
                raise ValidationError(_(
                    'Vehicle %s already has an open maintenance record.'
                ) % vehicle.registration_number)

        records = super().create(vals_list)
        for rec in records:
            vehicle = rec.vehicle_id.sudo()
            vehicle.status = 'in_shop'
            rec.message_post(body=_(
                'Maintenance %(name)s opened for %(vehicle)s. Vehicle status set to In Shop.',
                name=rec.name,
                vehicle=vehicle.registration_number,
            ))
        return records

    def write(self, vals):
        allowed_transitions = {
            'open': {'open', 'closed', 'cancelled'},
            'closed': {'closed'},
            'cancelled': {'cancelled'},
        }
        for rec in self:
            if 'vehicle_id' in vals and vals['vehicle_id'] != rec.vehicle_id.id:
                raise ValidationError(_('The vehicle on a maintenance log cannot be changed.'))
            if 'state' in vals and vals['state'] not in allowed_transitions.get(rec.state, set()):
                raise ValidationError(_('Invalid maintenance status transition from %s to %s.') % (rec.state, vals['state']))
        return super().write(vals)

    def unlink(self):
        self.check_access('unlink')
        for rec in self:
            if rec.state == 'open':
                raise ValidationError(_(
                    'Cannot delete open maintenance %s. Close or cancel it first so the vehicle is released from In Shop.'
                ) % rec.name)
        return super().unlink()

    def action_close(self):
        self.check_access('write')
        for rec in self:
            if rec.state != 'open':
                raise ValidationError(_('Only an open maintenance record can be closed.'))
            vehicle = rec.vehicle_id.sudo()
            if vehicle.status == 'in_shop':
                vehicle.status = 'available'
            rec.write({
                'state': 'closed',
                'date_closed': fields.Datetime.now(),
            })
            status_label = dict(vehicle._fields['status'].selection).get(vehicle.status)
            rec.message_post(body=_(
                'Maintenance %(name)s closed. Vehicle %(vehicle)s status: %(status)s.',
                name=rec.name,
                vehicle=vehicle.registration_number,
                status=status_label,
            ))
        return True

    def action_cancel(self):
        self.check_access('write')
        for rec in self:
            if rec.state != 'open':
                raise ValidationError(_('Only an open maintenance record can be cancelled.'))
            vehicle = rec.vehicle_id.sudo()
            if vehicle.status == 'in_shop':
                vehicle.status = 'available'
            rec.write({'state': 'cancelled'})
            rec.message_post(body=_(
                'Maintenance %(name)s cancelled. Vehicle %(vehicle)s released from In Shop.',
                name=rec.name,
                vehicle=vehicle.registration_number,
            ))
        return True
