# Copyright 2025 Vertel Sverige AB
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import logging

import requests

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class ResourceCalendarPublicHoliday(models.Model):
    _inherit = "calendar.public.holiday"

    def _nager_holidays(self):
        """Return ``{date: localName}`` from Nager.Date for this holiday year."""
        self.ensure_one()
        url = (
            "https://date.nager.at/api/v3/PublicHolidays/"
            f"{self.year}/{self.country_id.code}"
        )
        try:
            response = requests.get(url, timeout=30)
        except requests.RequestException as exc:
            raise UserError(self.env._(
                "Could not reach Nager.Date at %(url)s: %(error)s",
                url=url, error=exc)) from exc
        if response.status_code == 404:
            raise UserError(self.env._(
                "Nager.Date does not know the country code %(code)s (%(url)s)",
                code=self.country_id.code, url=url))
        try:
            response.raise_for_status()
        except requests.RequestException as exc:
            raise UserError(self.env._(
                "Nager.Date returned an error for %(url)s: %(error)s",
                url=url, error=exc)) from exc
        return {
            fields.Date.to_date(day["date"]): day["localName"]
            for day in response.json()
        }

    def fetch_public_holidays(self):
        """Diff the Nager.Date list against the existing lines.

        An unchanged line keeps its meeting (and therefore its id): only
        missing dates are created, renamed dates updated and dates dropped
        from the API removed.
        """
        for cal in self:
            holidays = cal._nager_holidays()
            existing = {line.date: line for line in cal.line_ids}
            created = updated = removed = 0
            for date, name in holidays.items():
                line = existing.pop(date, None)
                if line is None:
                    self.env["calendar.public.holiday.line"].create({
                        "name": name,
                        "date": date,
                        "public_holiday_id": cal.id,
                    })
                    created += 1
                elif line.name != name:
                    line.name = name
                    updated += 1
            for line in existing.values():
                line.unlink()
                removed += 1
            _logger.info(
                "Public holidays %s %s: %s created, %s renamed, %s removed",
                cal.country_id.code, cal.year, created, updated, removed)

    def fetch_public_holidays_next(self):
        self.ensure_one()
        cal = self.env['calendar.public.holiday'].search([
            ('year', '=', self.year + 1),
            ('country_id', '=', self.country_id.id),
        ], limit=1)
        if not cal:
            cal = self.env['calendar.public.holiday'].create({
                'year': self.year + 1,
                'country_id': self.country_id.id,
            })
        cal.fetch_public_holidays()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Public Holiday',
            'res_model': 'calendar.public.holiday',
            'view_mode': 'form',
            'view_id': self.env.ref('calendar_public_holiday.view_calendar_public_holiday_form').id,
            'res_id': cal.id,
            'target': 'current',
        }

    @api.model
    def _cron_sync_holidays(self):
        """Create the missing years (current and next) and sync each one."""
        current_year = fields.Date.context_today(self).year
        countries = self.env['res.company'].sudo().search([]).mapped('country_id')
        countries = countries.filtered('code')
        for country in countries:
            for year in (current_year, current_year + 1):
                holiday = self.search([
                    ('year', '=', year),
                    ('country_id', '=', country.id),
                ], limit=1)
                if not holiday:
                    holiday = self.create({
                        'year': year,
                        'country_id': country.id,
                    })
                holiday.fetch_public_holidays()
