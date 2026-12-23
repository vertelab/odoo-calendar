# Copyright 2026 Vertel Sverige AB
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import fields, models


class CalendarEvent(models.Model):
    _inherit = "calendar.event"

    # Marker owned by this module: lets a consumer (e.g. a DAV collection)
    # find the events created for public holiday lines with a plain domain.
    is_public_holiday = fields.Boolean(index=True, copy=False)
