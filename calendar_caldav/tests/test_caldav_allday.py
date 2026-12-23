# -*- coding: utf-8 -*-
# Copyright 2026 Vertel Sverige AB (<https://vertel.se>)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
"""All-day (VALUE=DATE) serialisation for CalDAV events.

An Odoo all-day event used to be written as ``DTSTART:20261224T000000Z``
plus a private ``X-ODOO-ALLDAY:TRUE`` flag no client reads, so every heldag
rendered as a timed event at midnight UTC. The reverse direction never set
``allday`` at all. The scenarios below are the contract: RFC 5545 §3.6.1
VALUE=DATE out and in, no private flag, and a timed event left untouched.
"""
import os
import time
from datetime import datetime

from odoo.tests import common, tagged

from ..models.caldav_collection import _is_ical_date


@tagged('post_install', '-at_install')
class TestCaldavAllday(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.collection = cls.env['caldav.collection'].search([
            ('slug', '=', 'calendar'),
        ], limit=1)

    def _create_event(self, **overrides):
        """Create an event without triggering invitation mail.

        An all-day event on 2026-12-24 is in the future while the suite
        runs, so Odoo would try to send invitation emails; the test
        framework blocks HTTP and the send would only add noise.
        """
        values = {
            'name': 'All-day test event',
            'start': datetime(2026, 12, 24, 0, 0),
            'stop': datetime(2026, 12, 25, 0, 0),
            'allday': True,
            'partner_ids': [(6, 0, [self.env.user.partner_id.id])],
        }
        values.update(overrides)
        return self.env['calendar.event'].with_context(
            no_mail_to_attendees=True, dont_notify=True).create(values)

    # ── Out: event -> iCalendar ─────────────────────────────────────────

    def test_allday_is_serialised_as_value_date(self):
        """A heldag becomes DTSTART/DTEND VALUE=DATE, no X-ODOO-ALLDAY."""
        event = self._create_event()
        payload = self.collection.to_vobject(event).serialize()
        self.assertIn('DTSTART;VALUE=DATE:20261224', payload)
        self.assertIn('DTEND;VALUE=DATE:20261225', payload)
        self.assertNotIn('X-ODOO-ALLDAY', payload)

    def test_allday_start_has_no_clock_time(self):
        """The heldag must not carry a time or a trailing Z."""
        event = self._create_event()
        payload = self.collection.to_vobject(event).serialize()
        self.assertNotIn('DTSTART:20261224T000000Z', payload)
        self.assertNotIn('DTSTART:20261224T000000', payload)

    def test_allday_without_stop_gets_the_day_after(self):
        """stop == start (same day) must still send an exclusive DTEND.

        RFC 5545 §3.6.1: DTEND is exclusive, so a one-day event ends the day
        after it starts. A DTEND on the same day reads as zero days and
        clients hide or misdraw it.
        """
        event = self._create_event(
            stop=datetime(2026, 12, 24, 0, 0))
        payload = self.collection.to_vobject(event).serialize()
        self.assertIn('DTSTART;VALUE=DATE:20261224', payload)
        self.assertIn('DTEND;VALUE=DATE:20261225', payload)

    def test_a_timed_event_is_serialised_as_before(self):
        """allday=False must keep the UTC datetime serialisation."""
        event = self._create_event(
            allday=False,
            start=datetime(2026, 12, 24, 9, 0),
            stop=datetime(2026, 12, 24, 10, 0),
        )
        payload = self.collection.to_vobject(event).serialize()
        self.assertIn('DTSTART:20261224T090000Z', payload)
        self.assertIn('DTEND:20261224T100000Z', payload)
        self.assertNotIn('VALUE=DATE', payload)
        self.assertNotIn('X-ODOO-ALLDAY', payload)

    def test_allday_date_is_stable_in_another_timezone(self):
        """The heldag date must not shift with the process timezone.

        Odoo stores the all-day date at midnight naive. Converting it to
        local time (or UTC from a local tz) moves the date for a whole
        region; the serialiser must read start.date() as stored.
        """
        event = self._create_event()
        previous = os.environ.get('TZ')
        try:
            for zone in ('Europe/Stockholm', 'Pacific/Kiritimati',
                         'Pacific/Midway'):
                os.environ['TZ'] = zone
                time.tzset()
                with self.subTest(zone=zone):
                    payload = self.collection.to_vobject(event).serialize()
                    self.assertIn('DTSTART;VALUE=DATE:20261224', payload)
                    self.assertIn('DTEND;VALUE=DATE:20261225', payload)
        finally:
            if previous is None:
                os.environ.pop('TZ', None)
            else:
                os.environ['TZ'] = previous
            time.tzset()

    # ── In: iCalendar -> event ──────────────────────────────────────────

    def _ical(self, dtstart_line, dtend_line=None):
        lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'BEGIN:VEVENT',
                 'UID:allday-in-test', 'SUMMARY:All-day from client',
                 dtstart_line]
        if dtend_line:
            lines.append(dtend_line)
        lines += ['END:VEVENT', 'END:VCALENDAR']
        return '\r\n'.join(lines) + '\r\n'

    def test_a_value_date_put_sets_allday(self):
        """PUT with DTSTART;VALUE=DATE must set allday and both dates."""
        values = self.collection.from_vobject(self._ical(
            'DTSTART;VALUE=DATE:20261224',
            'DTEND;VALUE=DATE:20261225',
        ))
        self.assertTrue(values.get('allday'))
        self.assertEqual(values['start'], datetime(2026, 12, 24, 0, 0))
        self.assertEqual(values['stop'], datetime(2026, 12, 25, 0, 0))
        # The values must be writable on the model as-is.
        event = self.env['calendar.event'].with_context(
            no_mail_to_attendees=True, dont_notify=True).create(values)
        self.assertTrue(event.allday)
        self.assertEqual(event.start, datetime(2026, 12, 24, 0, 0))
        self.assertEqual(event.stop, datetime(2026, 12, 25, 0, 0))

    def test_a_value_date_without_dtend_gets_one_day(self):
        """A VALUE=DATE VEVENT without DTEND spans one day."""
        values = self.collection.from_vobject(self._ical(
            'DTSTART;VALUE=DATE:20261224'))
        self.assertTrue(values.get('allday'))
        self.assertEqual(values['start'], datetime(2026, 12, 24, 0, 0))
        self.assertEqual(values['stop'], datetime(2026, 12, 25, 0, 0))

    def test_a_timed_put_does_not_set_allday(self):
        """A UTC datetime VEVENT must leave allday unset."""
        values = self.collection.from_vobject(self._ical(
            'DTSTART:20261224T090000Z',
            'DTEND:20261224T100000Z',
        ))
        self.assertFalse(values.get('allday'))
        self.assertEqual(values['start'], datetime(2026, 12, 24, 9, 0))
        self.assertEqual(values['stop'], datetime(2026, 12, 24, 10, 0))

    def test_an_allday_event_round_trips(self):
        """Serialise then parse back: allday and both dates survive."""
        event = self._create_event()
        payload = self.collection.to_vobject(event).serialize()
        values = self.collection.from_vobject(payload)
        self.assertTrue(values.get('allday'))
        self.assertEqual(values['start'], datetime(2026, 12, 24, 0, 0))
        self.assertEqual(values['stop'], datetime(2026, 12, 25, 0, 0))

    # ── Helper ──────────────────────────────────────────────────────────

    def test_is_ical_date_rejects_a_datetime(self):
        """datetime is a subclass of date; only a pure date counts."""
        import datetime as dt
        self.assertTrue(_is_ical_date(dt.date(2026, 12, 24)))
        self.assertFalse(_is_ical_date(dt.datetime(2026, 12, 24, 0, 0)))
        self.assertFalse(_is_ical_date('20261224'))
        self.assertFalse(_is_ical_date(None))
