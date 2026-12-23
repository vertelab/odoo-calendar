# Copyright 2026 Vertel Sverige AB
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

"""Mark the events of the public holiday lines that already exist.

The marker (`is_public_holiday`) was introduced in 18.0.1.1.0. Events
created from a holiday line before that are unmarked; only the unmarked
ones are written, so a re-run touches nothing.
"""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    lines = env["calendar.public.holiday.line"].search([
        ("meeting_id", "!=", False),
    ])
    events = lines.mapped("meeting_id").filtered(
        lambda event: not event.is_public_holiday
    )
    events.write({"is_public_holiday": True})
