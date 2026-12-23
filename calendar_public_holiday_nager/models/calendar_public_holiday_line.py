# Copyright 2026 Vertel Sverige AB
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import models


class CalendarPublicHolidayLine(models.Model):
    _inherit = "calendar.public.holiday.line"

    def _prepare_holidays_meeting_values(self):
        values = super()._prepare_holidays_meeting_values()
        values["is_public_holiday"] = True
        return values
