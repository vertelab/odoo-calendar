# -*- coding: utf-8 -*-
# Copyright 2026 Vertel Sverige AB (<https://vertel.se>)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
"""Tests for the Nager.Date public holiday sync.

Covers specs/public-holiday-sync and specs/holiday-event-marking:
diff-based sync (idempotent, keeps meeting_id), HTTP hardening (404 and
network errors), the is_public_holiday marker on event + upgrade
migration, the cron.task declaration and the year method, and the
next-year button without duplicates.

All HTTP is mocked — no test touches Nager.Date.
"""

import importlib.util
import os
from unittest.mock import patch

import requests

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import common, tagged


class FakeResponse:
    """Minimal requests.Response stand-in."""

    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.reason = "error" if status_code >= 400 else "OK"
        self.text = ""

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} {self.reason}")


SWEDISH_DAYS = [
    ("01-01", "Nyårsdagen"),
    ("01-06", "Trettondedag jul"),
    ("04-03", "Långfredagen"),
    ("04-05", "Påskdagen"),
    ("05-01", "Första maj"),
    ("05-14", "Kristi himmelsfärdsdag"),
    ("06-06", "Sveriges nationaldag"),
    ("06-20", "Midsommardagen"),
    ("06-26", "Midsommarafton"),
    ("12-24", "Julafton"),
    ("12-25", "Juldagen"),
    ("12-26", "Annandag jul"),
    ("12-31", "Nyårsafton"),
]


def nager_payload(year, days=SWEDISH_DAYS):
    return [
        {
            "date": f"{year}-{month_day}",
            "localName": name,
            "types": ["Public"],
            "global": True,
            "counties": None,
            "fixed": False,
        }
        for month_day, name in days
    ]


def year_aware_get(url, timeout=None):
    """Return a payload matching the year and country in the Nager URL."""
    year, code = url.rsplit("/", 2)[-2:]
    if code == "ZZ":
        return FakeResponse({"title": "Unknown country code"}, status_code=404)
    return FakeResponse(nager_payload(year))


def load_post_migrate():
    path = os.path.join(
        os.path.dirname(__file__), "..", "migrations", "18.0.1.1.0",
        "post-migrate.py",
    )
    spec = importlib.util.spec_from_file_location(
        "calendar_public_holiday_nager_post_migrate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.migrate


@tagged("post_install", "-at_install")
class TestPublicHolidaySync(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.se = cls.env.ref("base.se")
        cls.Holiday = cls.env["calendar.public.holiday"]
        cls.Line = cls.env["calendar.public.holiday.line"]
        cls.Event = cls.env["calendar.event"]
        cls.Holiday.search([]).unlink()
        cls.year = fields.Date.context_today(cls.Holiday).year

    def _holiday(self, year=None, country=None):
        return self.Holiday.create({
            "year": year or self.year,
            "country_id": (country or self.se).id,
        })

    def _fetch(self, holiday, url=None):
        with patch("requests.get", side_effect=year_aware_get) as get:
            holiday.fetch_public_holidays()
        return get

    # ── Hämtning ──────────────────────────────────────────────────────

    def test_fetch_creates_lines_with_events(self):
        """Hämtning fyller årets lines, var och en med ett meeting."""
        holiday = self._holiday()
        get = self._fetch(holiday)
        self.assertEqual(get.call_count, 1)
        self.assertEqual(get.call_args.kwargs.get("timeout"), 30)
        self.assertEqual(len(holiday.line_ids), len(SWEDISH_DAYS))
        for line in holiday.line_ids:
            self.assertTrue(line.meeting_id)
            self.assertEqual(line.date.year, self.year)
        christmas = holiday.line_ids.filtered(
            lambda line: (line.date.month, line.date.day) == (12, 24))
        self.assertEqual(christmas.name, "Julafton")
        self.assertEqual(christmas.date, fields.Date.to_date(f"{self.year}-12-24"))

    # ── Idempotens ────────────────────────────────────────────────────

    def test_unchanged_list_is_not_rewritten(self):
        """Oförändrad lista: samma antal lines, samma meeting_id, ingen write."""
        holiday = self._holiday()
        self._fetch(holiday)
        lines = holiday.line_ids
        meeting_ids = {line.id: line.meeting_id.id for line in lines}
        events_before = self.Event.search_count([])
        # Stamp an old write_date: a write() in the sync would move it.
        # Flush the ORM first: a pending write would otherwise be flushed
        # AFTER this raw UPDATE and overwrite the stamp.
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE calendar_public_holiday_line SET write_date = %s "
            "WHERE id IN %s",
            ("2020-01-01 00:00:00", tuple(lines.ids)))
        self.env.invalidate_all()

        self._fetch(holiday)

        self.assertEqual(len(holiday.line_ids), len(lines))
        self.assertEqual(self.Event.search_count([]), events_before)
        for line in holiday.line_ids:
            self.assertEqual(line.meeting_id.id, meeting_ids[line.id])
            self.assertEqual(
                line.write_date, fields.Datetime.to_datetime("2020-01-01 00:00:00"),
                "an unchanged line must not be written")

    def test_missing_day_is_added_without_touching_the_rest(self):
        """Ny dag i API-svaret skapar exakt en line och en händelse."""
        days = SWEDISH_DAYS[:-1]
        with patch("requests.get",
                   side_effect=lambda url, timeout=None: FakeResponse(
                       nager_payload(self.year, days))):
            holiday = self._holiday()
            holiday.fetch_public_holidays()
        self.assertEqual(len(holiday.line_ids), len(days))
        meeting_ids = {line.id: line.meeting_id.id for line in holiday.line_ids}
        events_before = self.Event.search_count([])

        self._fetch(holiday)

        self.assertEqual(len(holiday.line_ids), len(SWEDISH_DAYS))
        self.assertEqual(self.Event.search_count([]), events_before + 1)
        for line in holiday.line_ids.filtered(lambda line: line.id in meeting_ids):
            self.assertEqual(line.meeting_id.id, meeting_ids[line.id])
        self.assertTrue(holiday.line_ids.filtered(
            lambda line: line.name == SWEDISH_DAYS[-1][1]).meeting_id)

    def test_dropped_date_is_removed(self):
        """Ett datum som saknas i svaret tas bort med sin händelse."""
        holiday = self._holiday()
        self._fetch(holiday)
        dropped = holiday.line_ids.filtered(
            lambda line: (line.date.month, line.date.day) == (12, 24))
        self.assertTrue(dropped.meeting_id)
        dropped_event = dropped.meeting_id
        kept_ids = {line.id: line.meeting_id.id
                    for line in holiday.line_ids - dropped}

        with patch("requests.get",
                   side_effect=lambda url, timeout=None: FakeResponse(
                       nager_payload(self.year, [
                           day for day in SWEDISH_DAYS
                           if day != ("12-24", "Julafton")]))):
            holiday.fetch_public_holidays()

        self.assertEqual(len(holiday.line_ids), len(SWEDISH_DAYS) - 1)
        self.assertFalse(self.Event.browse(dropped_event.id).exists())
        for line in holiday.line_ids:
            self.assertEqual(line.meeting_id.id, kept_ids[line.id])

    def test_renamed_day_is_updated_and_keeps_meeting(self):
        """Ett ändrat localName uppdaterar line.name och behåller meeting_id."""
        holiday = self._holiday()
        self._fetch(holiday)
        line = holiday.line_ids.filtered(
            lambda line: (line.date.month, line.date.day) == (12, 24))
        meeting_id = line.meeting_id.id
        renamed_days = [
            (month_day, "Svensk julafton" if month_day == "12-24" else name)
            for month_day, name in SWEDISH_DAYS
        ]

        with patch("requests.get",
                   side_effect=lambda url, timeout=None: FakeResponse(
                       nager_payload(self.year, renamed_days))):
            holiday.fetch_public_holidays()

        self.assertEqual(line.name, "Svensk julafton")
        self.assertEqual(line.meeting_id.id, meeting_id)
        self.assertTrue(line.meeting_id.is_public_holiday)

    # ── HTTP-härdning ─────────────────────────────────────────────────

    def test_network_error_raises_and_leaves_data_alone(self):
        """Nätverksfel: UserError, inga lines eller meeting_id ändras."""
        holiday = self._holiday()
        self._fetch(holiday)
        snapshot = {line.id: (line.name, line.meeting_id.id)
                    for line in holiday.line_ids}
        events_before = self.Event.search_count([])

        with patch("requests.get",
                   side_effect=requests.exceptions.ConnectionError("down")):
            with self.assertRaises(UserError):
                holiday.fetch_public_holidays()

        self.assertEqual(self.Event.search_count([]), events_before)
        for line in holiday.line_ids:
            self.assertEqual(
                (line.name, line.meeting_id.id), snapshot[line.id])

    def test_unknown_country_code_raises_and_changes_nothing(self):
        """404 (okänd landskod) ger UserError som namnger landskoden."""
        country = self.env["res.country"].create({
            "name": "Nowhere", "code": "ZZ"})
        holiday = self._holiday(country=country)

        with patch("requests.get", side_effect=year_aware_get):
            with self.assertRaises(UserError) as error:
                holiday.fetch_public_holidays()

        self.assertIn("ZZ", str(error.exception))
        self.assertFalse(holiday.line_ids)

    def test_http_error_raises_user_error(self):
        """Övrig icke-200-status ger UserError och rör inga lines."""
        holiday = self._holiday()
        self._fetch(holiday)
        lines_before = len(holiday.line_ids)

        with patch("requests.get",
                   return_value=FakeResponse({"error": "boom"},
                                             status_code=500)):
            with self.assertRaises(UserError):
                holiday.fetch_public_holidays()

        self.assertEqual(len(holiday.line_ids), lines_before)

    # ── Markören ──────────────────────────────────────────────────────

    def test_created_holiday_event_is_marked(self):
        """En line skapar en calendar.event med markören och är sökbar."""
        holiday = self._holiday()
        self._fetch(holiday)
        event = holiday.line_ids[0].meeting_id
        self.assertTrue(event.is_public_holiday)
        found = self.Event.search([("is_public_holiday", "=", True)])
        self.assertIn(event, found)

    def test_ordinary_event_is_not_marked(self):
        """En vanlig användarskapad händelse får inte markören."""
        event = self.Event.create({"name": "Vanligt möte"})
        self.assertFalse(event.is_public_holiday)

    def test_migration_marks_existing_lines_and_is_idempotent(self):
        """Migreringen sätter markören på meeting_id; andra körningen rör inget."""
        holiday = self._holiday()
        self._fetch(holiday)
        event = holiday.line_ids[0].meeting_id
        self.env.cr.execute(
            "UPDATE calendar_event SET is_public_holiday = false "
            "WHERE id = %s", (event.id,))
        self.env.invalidate_all()
        self.assertFalse(event.is_public_holiday)

        migrate = load_post_migrate()
        migrate(self.cr, "18.0.1.0.0")
        self.env.invalidate_all()

        self.assertTrue(event.is_public_holiday)

        self.env.cr.execute(
            "UPDATE calendar_event SET write_date = %s WHERE id = %s",
            ("2020-01-01 00:00:00", event.id))
        self.env.invalidate_all()
        migrate(self.cr, "18.0.1.0.0")
        self.env.invalidate_all()
        self.assertEqual(
            event.write_date,
            fields.Datetime.to_datetime("2020-01-01 00:00:00"),
            "a re-run must not write an event that already is marked")

    # ── Schemaläggning ────────────────────────────────────────────────

    def test_cron_task_is_declared(self):
        """Modulen deklarerar en månatlig cron.task för synken."""
        task = self.env.ref(
            "calendar_public_holiday_nager.cron_task_holiday_nager_sync")
        self.assertEqual(task.model_name, "calendar.public.holiday")
        self.assertEqual(task.method_name, "_cron_sync_holidays")
        self.assertEqual(task.cadence, "month")
        self.assertEqual(task.module, "calendar_public_holiday_nager")

    def test_cron_sync_creates_current_and_next_year(self):
        """Cronen skapar innevarande + nästa år och fyller dem."""
        self.env.company.write({"country_id": self.se.id})
        with patch("requests.get", side_effect=year_aware_get):
            self.Holiday._cron_sync_holidays()

        for year in (self.year, self.year + 1):
            records = self.Holiday.search([
                ("year", "=", year), ("country_id", "=", self.se.id)])
            self.assertEqual(len(records), 1)
            self.assertEqual(len(records.line_ids), len(SWEDISH_DAYS))
            self.assertTrue(records.line_ids[0].meeting_id.is_public_holiday)

    def test_cron_sync_is_idempotent(self):
        """Andra körningen skapar inga år, inga händelser— meeting_id kvar."""
        self.env.company.write({"country_id": self.se.id})
        with patch("requests.get", side_effect=year_aware_get):
            self.Holiday._cron_sync_holidays()
        holidays = self.Holiday.search([("country_id", "=", self.se.id)])
        snapshot = {
            line.id: line.meeting_id.id
            for line in holidays.mapped("line_ids")
        }
        events_before = self.Event.search_count([])
        holidays_before = self.Holiday.search_count([])

        with patch("requests.get", side_effect=year_aware_get):
            self.Holiday._cron_sync_holidays()

        self.assertEqual(self.Holiday.search_count([]), holidays_before)
        self.assertEqual(self.Event.search_count([]), events_before)
        for line in self.Holiday.search([]).mapped("line_ids"):
            self.assertEqual(line.meeting_id.id, snapshot[line.id])

    def test_cron_sync_creates_no_mail(self):
        """Synken skickar inga mail trots att den skapar händelser."""
        self.env.company.write({"country_id": self.se.id})
        mails_before = self.env["mail.mail"].search_count([])
        with patch("requests.get", side_effect=year_aware_get):
            self.Holiday._cron_sync_holidays()
        self.assertEqual(self.env["mail.mail"].search_count([]), mails_before)

    # ── Nästa år utan dubblett ────────────────────────────────────────

    def test_next_year_reuses_existing_record(self):
        """Andra tryckningen skapar ingen dubblett och öppnar samma post."""
        holiday = self._holiday()
        with patch("requests.get", side_effect=year_aware_get):
            first = holiday.fetch_public_holidays_next()
            second = holiday.fetch_public_holidays_next()

        records = self.Holiday.search([
            ("year", "=", self.year + 1), ("country_id", "=", self.se.id)])
        self.assertEqual(len(records), 1)
        self.assertEqual(first["res_id"], records.id)
        self.assertEqual(second["res_id"], records.id)
        self.assertEqual(len(records.line_ids), len(SWEDISH_DAYS))
